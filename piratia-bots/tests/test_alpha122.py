"""Actors keep native I/O moving while an entire shared reader is suspended."""
import concurrent.futures
import socket
import struct
import threading
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock,patch

from classic_crypto import PacketCipher
from headless import Client,Report
from network_io import IOPool,IOGroup,DeliveryReceipt
from network_pump import NetworkPump
from hunter import normal_attack
import test_alpha119 as native
import test_alpha42 as magic
import test_coordination
from test_hunt import world_fixture
from classic_wire import sequence


class Independent122Tests(unittest.TestCase):
 def clients(self,count):
  io=IOPool();rows=[]
  for _ in range(count):
   a,b=socket.socketpair();b.settimeout(4);c=Client(a,Report());c.wire.header_size=2
   c.wire.background_reader_active=True;p=NetworkPump(c)
   rows.append((c,b,p))
  def cleanup():
   with concurrent.futures.ThreadPoolExecutor(16) as workers:list(workers.map(lambda r:r[2].close(),rows))
   for c,b,p in rows:c.wire.sock.close();b.close()
  self.addCleanup(cleanup)
  with concurrent.futures.ThreadPoolExecutor(16) as workers:list(workers.map(lambda r:io.attach(r[2]),rows))
  return io,rows
 @contextmanager
 def suspended(self,io):
  release=threading.Event();arrived=set();lock=threading.Lock();all_entered=threading.Event()
  original=IOGroup.commands
  def blocked(group):
   if group.pool is io:
    with lock:
     arrived.add(id(group))
     if len(arrived)==len(io.groups):all_entered.set()
    release.wait(30)
   return original(group)
  with patch.object(IOGroup,'commands',blocked):
   try:
    self.assertTrue(all_entered.wait(2));yield
   finally:release.set()
 def test_attack_is_written_without_waiting_for_shared_reader(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   started=time.monotonic();receipt=c.wire.send(6,b'owned-attack')
   self.assertEqual(native.read_exact(s,16),native.frame(6,b'owned-attack'))
   self.assertLess(time.monotonic()-started,.5)
   self.assertIsNotNone(receipt.delivered_at);self.assertFalse(p.delivery_pending())
 def test_world_and_pings_are_received_during_shared_reader_suspension(self):
  io,[(c,s,p)]=self.clients(1);c.world_handler=Mock()
  with self.suspended(io):
   s.sendall(native.frame(509,b'world')+native.frame(537)+native.frame(515,bytes(range(20))))
   self.assertEqual(p.receive(time.monotonic()+2),(509,b'world'))
   # A second poll services pings that follow the world frame, if necessary.
   try:p.receive(time.monotonic()+.2)
   except TimeoutError:pass
   self.assertEqual(native.read_exact(s,4),native.frame(17))
   self.assertEqual(native.read_exact(s,24),native.frame(15,bytes(range(20))))
   self.assertGreater(p.transport.fallback_reads,0);c.world_handler.assert_not_called()
 def test_600_actors_continue_while_all_five_shared_readers_are_suspended(self):
  io,rows=self.clients(600);self.assertEqual(len(io.groups),5)
  with self.suspended(io):
   for i,(c,s,p) in enumerate(rows):
    seed=bytes((1,2,4,8));key=struct.pack('>I',i+1)
    c.wire.in_cipher=PacketCipher(seed,key);c.wire.out_cipher=PacketCipher(seed,key)
    incoming=PacketCipher(seed,key)
    s.sendall(native.frame(509,struct.pack('>I',i),incoming)+native.frame(504,b'mob',incoming))
    c.wire.send(6,struct.pack('>I',i))
   def consume(row):
    i,(c,s,p)=row
    self.assertEqual(p.receive(time.monotonic()+3),(509,struct.pack('>I',i)))
    self.assertEqual(p.receive(time.monotonic()+3),(504,b'mob'))
    size=int.from_bytes(native.read_exact(s,2),'big')
    while size==2:size=int.from_bytes(native.read_exact(s,2),'big')
    data=native.read_exact(s,size-2)
    cipher=PacketCipher(bytes((1,2,4,8)),struct.pack('>I',i+1))
    self.assertEqual(cipher.decrypt(data),b'\0\6'+struct.pack('>I',i))
   with concurrent.futures.ThreadPoolExecutor(16) as workers:list(workers.map(consume,enumerate(rows)))
   self.assertTrue(all(p.transport.fallback_reads for c,s,p in rows))
   self.assertEqual(len({p.thread for c,s,p in rows}),5)
 def test_partial_encrypted_frames_do_not_advance_cipher_twice(self):
  io,[(c,s,p)]=self.clients(1);seed=b'1234';key=b'abcdef'
  c.wire.in_cipher=PacketCipher(seed,key);sender=PacketCipher(seed,key)
  packet=native.frame(509,b'first',sender)+native.frame(504,b'second',sender)
  with self.suspended(io):
   s.sendall(packet[:5])
   with self.assertRaises(TimeoutError):p.receive(time.monotonic()+.15)
   s.sendall(packet[5:]);self.assertEqual(p.receive(time.monotonic()+2),(509,b'first'))
   self.assertEqual(p.receive(time.monotonic()+2),(504,b'second'))
 def test_fallback_does_not_wait_on_another_read_owner(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   p.transport.read_lock.acquire()
   try:
    s.sendall(native.frame(509,b'kept'))
    with self.assertRaises(TimeoutError):p.receive(time.monotonic()+.2)
   finally:p.transport.read_lock.release()
   self.assertEqual(p.receive(time.monotonic()+2),(509,b'kept'))
 def test_queued_order_survives_partial_socket_backpressure_and_direct_flush(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io),patch.object(p.transport,'flush'):
   c.wire.send(6,b'first');c.wire.send(6,b'second')
   self.assertTrue(p.delivery_pending());self.assertEqual(p.transport.queued_bytes,19)
   IOGroup.write(None,p.transport)
   self.assertEqual(native.read_exact(s,19),native.frame(6,b'first')+native.frame(6,b'second'))
 def test_receiver_full_limit_remains_fatal_instead_of_dropping_packets(self):
  io,[(c,s,p)]=self.clients(1);p.queue.maxsize=1
  with self.suspended(io):
   s.sendall(native.frame(509,b'a')+native.frame(509,b'b'))
   with self.assertRaises(ConnectionError):p.receive(time.monotonic()+2)
   self.assertIsNotNone(p.error)
 def test_native_world_changes_only_when_actor_applies_received_packet(self):
  io,[(c,s,p)]=self.clients(1);w=world_fixture();before=w.own.position
  points=sequence(struct.pack('<iiii',223500,278500,223900,278500))
  payload=struct.pack('>IIBHH',123,1,1,1,1)+points
  with self.suspended(io):
   s.sendall(native.frame(508,payload));command,data=p.receive(time.monotonic()+2)
   self.assertEqual(w.own.position,before);w.observe(command,data)
   self.assertEqual(w.own.position,(223900,278500))
 def test_nonblocking_mode_loss_does_not_block_actor(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.sock.settimeout(10)
   with self.assertRaises(ConnectionError):c.wire.send(6,b'unsafe-blocking')
   c.wire.sock.setblocking(False)
 def test_group_and_actor_readers_do_not_reorder_or_double_decrypt(self):
  io,[(c,s,p)]=self.clients(1);seed=b'1234';key=b'abcdef'
  c.wire.in_cipher=PacketCipher(seed,key);sender=PacketCipher(seed,key)
  data=b''.join(native.frame(509,struct.pack('>I',i),sender) for i in range(300))
  with patch('network_io.READER_FALLBACK_AFTER',0):
   s.sendall(data)
   for i in range(300):self.assertEqual(p.receive(time.monotonic()+3),(509,struct.pack('>I',i)))
  self.assertIsNone(p.error);self.assertEqual(p.queue.qsize(),0)
 def test_detach_never_changes_socket_mode_during_actor_read_ownership(self):
  io,[(c,s,p)]=self.clients(1);t=p.transport
  with self.suspended(io):
   t.read_lock.acquire()
   try:
    t.group.finish(t);self.assertFalse(t.closed.is_set());self.assertEqual(c.wire.sock.gettimeout(),0)
   finally:t.read_lock.release()
   t.group.finish(t);self.assertTrue(t.closed.is_set());self.assertIsNone(c.wire.frame_sink)


class DeliveryClocks122Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def policy(self):
  w,p=test_coordination.CohortCombatTests().policy(monsters=0);p.clock=100
  return w,p
 def receipt(self,p,when):
  r=DeliveryReceipt();r.delivered_at=when;p.last_delivery_receipt=r;p.action_queued_at=100
  return r
 def test_late_move_starts_travel_window_at_write_without_changing_position_or_xp(self):
  w,p=self.policy();position=w.own.position;xp=w.own.values.get(15)
  p.last_sent_kind=1;p.move_sent=100;p.move_until=105;p.motion_progress_at=100
  p.learning.last_progress_at=10;self.receipt(p,140);p.observe_action_delivery(140)
  self.assertEqual((p.move_sent,p.move_until,p.motion_progress_at),(140,145,140))
  self.assertEqual(w.own.position,position);self.assertEqual(w.own.values.get(15),xp)
  self.assertEqual(p.learning.last_progress_at,10)
 def test_delivery_is_accounted_once_and_cannot_extend_a_stuck_move_forever(self):
  w,p=self.policy();p.last_sent_kind=1;p.move_sent=100;p.move_until=105
  self.receipt(p,140);p.observe_action_delivery(140);p.observe_action_delivery(200)
  self.assertEqual(p.move_until,145);self.assertEqual(p.delivery_timer_rebases,1)
 def test_unwritten_action_does_not_create_a_new_progress_or_deadline(self):
  w,p=self.policy();p.last_sent_kind=1;p.move_sent=100;p.move_until=105
  self.receipt(p,None);p.observe_action_delivery(200)
  self.assertEqual(p.move_until,105);self.assertEqual(p.delivery_timer_rebases,0)
 def test_spell_cooldown_and_windup_use_real_write_time(self):
  w,p=magic.MagicTests().make(13);p.clock=100
  p.send.return_value=DeliveryReceipt()
  p.send_action(normal_attack(w.own_id,1,1,99,1000,2000,p.position(100)))
  p.last_delivery_receipt.delivered_at=140;p.target_since=p.last_damage_at=p.combat_since=100
  p.observe_action_delivery(141)
  self.assertEqual(p.combat_skills.ready_at[99],146)
  self.assertTrue(p.fight_running(w.entities[1000],141));self.assertEqual(p.last_damage_at,140)
 def test_new_native_damage_timestamp_is_not_rewritten(self):
  w,p=self.policy();p.last_sent_kind=2;p.last_damage_at=149;p.combat_since=100;p.target_since=100
  self.receipt(p,140);p.observe_action_delivery(150)
  self.assertEqual(p.last_damage_at,149)

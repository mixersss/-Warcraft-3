"""A queued packet is not a failed socket; regression for the119 reconnect storm."""
import socket
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from classic_crypto import PacketCipher
from headless import Client,Report
from network_io import IOGroup,WRITE_DEADLINE
from network_pump import NetworkPump,start_pump
import test_alpha119
import test_travel58
import test_alpha76


class Write120Tests(unittest.TestCase):
 def transport(self,sender):
  t=test_alpha119.PartialWrite119Tests().transport(sender);t.clock=lambda:0
  t.wire.last_send=1000000
  return t
 def test_five_second_scheduler_delay_does_not_close_writable_socket(self):
  send=Mock(return_value=4);t=self.transport(send);t.enqueue(test_alpha119.frame(17));t.clock=lambda:5
  IOGroup.write(None,t)
  self.assertEqual(t.writes,1);self.assertEqual(t.maximum_write_delay,5);self.assertEqual(t.scheduled_late_writes,1)
  self.assertIsNone(t.pump.error);self.assertIsNone(t.write_blocked_since)
 def test_old_queued_packet_does_not_fail_maintenance_without_socket_backpressure(self):
  t=self.transport(Mock(return_value=4));t.enqueue(test_alpha119.frame(17))
  g=SimpleNamespace(selector=Mock());self.assertTrue(IOGroup.maintain(g,t,40))
  self.assertIsNone(t.pump.error);self.assertEqual(t.write_would_block,0)
 def test_actual_would_block_starts_a_separate_progress_clock(self):
  t=self.transport(Mock(side_effect=BlockingIOError));t.enqueue(test_alpha119.frame(17));t.clock=lambda:20
  IOGroup.write(None,t);self.assertEqual(t.write_blocked_since,20)
  t.clock=lambda:20+WRITE_DEADLINE-.01;IOGroup.write(None,t)
  t.clock=lambda:20+WRITE_DEADLINE+.01
  with self.assertRaisesRegex(ConnectionError,'socket write made no progress'):IOGroup.write(None,t)
 def test_partial_write_progress_resets_blocked_clock_without_reordering_bytes(self):
  out=bytearray();state={'mode':'block'}
  def send(data):
   if state['mode']=='block':raise BlockingIOError
   out.extend(data[:1]);return 1
  t=self.transport(send);packet=test_alpha119.frame(6,b'owned');t.enqueue(packet);IOGroup.write(None,t)
  state['mode']='write';t.clock=lambda:9;IOGroup.write(None,t)
  self.assertIsNone(t.write_blocked_since);self.assertEqual(bytes(out),packet[:1])
  state['mode']='block';t.clock=lambda:10;IOGroup.write(None,t)
  g=SimpleNamespace(selector=Mock());self.assertTrue(IOGroup.maintain(g,t,19.9))
  state['mode']='write';t.clock=lambda:19.9
  for _ in range(len(packet)):IOGroup.write(None,t)
  self.assertEqual(bytes(out),packet);self.assertEqual(t.writes,1);self.assertEqual(t.queued_bytes,0)
 def test_maintenance_detects_continuous_real_write_stall(self):
  t=self.transport(Mock(side_effect=BlockingIOError));t.enqueue(test_alpha119.frame(17));IOGroup.write(None,t)
  with self.assertRaisesRegex(ConnectionError,'socket write made no progress'):
   IOGroup.maintain(SimpleNamespace(selector=Mock()),t,WRITE_DEADLINE+.01)
 def test_interrupted_syscall_is_not_socket_backpressure(self):
  t=self.transport(Mock(side_effect=InterruptedError));t.enqueue(test_alpha119.frame(17));t.clock=lambda:90
  IOGroup.write(None,t);self.assertIsNone(t.write_blocked_since);self.assertEqual(t.write_would_block,0)
 def test_delivery_barrier_uses_charged_bytes_during_queue_to_current_handoff(self):
  p=NetworkPump(SimpleNamespace());p.transport=SimpleNamespace(closed=threading.Event(),queued_bytes=4,out=(),current=None)
  self.assertTrue(p.delivery_pending());p.transport.queued_bytes=0;self.assertFalse(p.delivery_pending())
 def test_closed_transport_does_not_keep_ai_waiting(self):
  p=NetworkPump(SimpleNamespace());closed=threading.Event();closed.set()
  p.transport=SimpleNamespace(closed=closed,queued_bytes=4)
  self.assertFalse(p.delivery_pending())


class TCP120Tests(unittest.TestCase):
 def client(self):
  listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen()
  try:
   a=socket.create_connection(listener.getsockname(),timeout=3);b,_=listener.accept()
  finally:listener.close()
  r=Report();c=Client(a,r);c.wire.header_size=2;b.settimeout(4)
  self.addCleanup(a.close);self.addCleanup(b.close);return c,b
 def pump(self,c):
  p=start_pump(c);self.addCleanup(p.close)
  self.wait(lambda:p.transport.ready.is_set())
  return p
 def wait(self,condition):
  deadline=time.monotonic()+4
  while not condition():
   if time.monotonic()>deadline:self.fail('condition not reached')
   time.sleep(.005)
 def test_native_tcp_disables_nagle_for_small_action_frames(self):
  c,s=self.client();self.assertEqual(c.wire.sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY),1)
 def test_real_tcp_queue_older_than_two_seconds_keeps_same_connection_and_cipher(self):
  c,s=self.client();seed=bytes([1,2,4,8]);key=b'abcdef'
  c.wire.out_cipher=PacketCipher(seed,key);server_cipher=PacketCipher(seed,key);p=self.pump(c)
  with c.wire.send_lock,patch.object(p.transport,'flush'):
   c.wire.send(6,b'first-owned-command');self.assertTrue(p.delivery_pending())
   time.sleep(2.4)
   self.assertIsNone(p.error);self.assertFalse(p.transport.closed.is_set())
   self.assertTrue(p.delivery_pending())
  size=int.from_bytes(test_alpha119.read_exact(s,2),'big')
  self.assertEqual(server_cipher.decrypt(test_alpha119.read_exact(s,size-2)),b'\0\6first-owned-command')
  self.wait(lambda:not p.delivery_pending());c.wire.send(6,b'second-owned-command')
  size=int.from_bytes(test_alpha119.read_exact(s,2),'big')
  while size==2:size=int.from_bytes(test_alpha119.read_exact(s,2),'big')
  self.assertEqual(server_cipher.decrypt(test_alpha119.read_exact(s,size-2)),b'\0\6second-owned-command')
  self.assertIs(start_pump(c),p);self.assertIsNone(p.error)
 def test_incoming_world_data_still_arrives_while_own_action_waits_for_delivery(self):
  c,s=self.client();p=self.pump(c);c.world_handler=Mock()
  with c.wire.send_lock,patch.object(p.transport,'flush'):
   c.wire.send(6,b'queued');s.sendall(test_alpha119.frame(509,b'world-update'))
   self.assertEqual(p.receive(time.monotonic()+3),(509,b'world-update'))
   self.assertTrue(p.delivery_pending());c.world_handler.assert_not_called()
  self.assertEqual(test_alpha119.read_exact(s,10),test_alpha119.frame(6,b'queued'))
 def test_registration_survives_a_busy_reader_longer_than_old_three_seconds(self):
  import concurrent.futures
  from unittest.mock import patch
  from network_io import IOPool
  c,s=self.client();p=NetworkPump(c);c.wire.background_reader_active=True
  pool=IOPool();entered=threading.Event();release=threading.Event();original=IOGroup.commands
  def busy(group):
   if group.pool is pool:
    entered.set();release.wait(8)
   return original(group)
  workers=concurrent.futures.ThreadPoolExecutor(1)
  try:
   with patch.object(IOGroup,'commands',busy):
    result=workers.submit(pool.attach,p);self.assertTrue(entered.wait(2))
    t=result.result(timeout=1);self.assertFalse(t.ready.is_set());self.assertTrue(t.local_ready)
    c.wire.send(6,b'before-selector');self.assertEqual(test_alpha119.read_exact(s,19),test_alpha119.frame(6,b'before-selector'))
    time.sleep(3.2);release.set();self.wait(lambda:t.ready.is_set());self.assertIsNone(p.error)
    self.assertGreater(t.registration_wait,3)
   c.wire.send(6,b'owned');size=int.from_bytes(test_alpha119.read_exact(s,2),'big')
   while size==2:size=int.from_bytes(test_alpha119.read_exact(s,2),'big')
   self.assertEqual(size,9);self.assertEqual(test_alpha119.read_exact(s,size-2),b'\0\6owned')
  finally:
   release.set();p.close();workers.shutdown(wait=True)
 def test_peer_eof_is_still_a_real_disconnect(self):
  c,s=self.client();p=self.pump(c);s.close();self.wait(lambda:p.error is not None)
  with self.assertRaises(ConnectionError):p.receive(time.monotonic()+1)
  self.assertEqual(p.transport.failure_reason,'peer_closed')


class Ticket120Tests(unittest.TestCase):
 def make(self):return test_travel58.Travel58Tests().make()
 def test_multileg_ticket_does_not_claim_physical_mine_approach(self):
  w,t,p=self.make();t.plan={'kind':'ticket','item_id':4602,'onward_hunt':True,'to_map':'garner','arrival_cm':[100,100]}
  self.assertFalse(t.mine_approach())
 def test_real_event_entrance_still_uses_physical_approach(self):
  w,t,p=self.make();t.plan={'kind':'event','map':'garner','to_map':'eastgoaf','position':[100,100],
   'name':'Silver Mine 1 to Silver Mine 2','arrival_cm':[200,200]}
  self.assertTrue(t.mine_approach())
 def test_multileg_portal_with_coordinates_still_uses_approach(self):
  w,t,p=self.make();t.plan={'kind':'portal','position':[100,100],'onward_hunt':True,'to_map':'garner'}
  self.assertTrue(t.mine_approach())
 def test_missing_position_does_not_crash_progress_monitor(self):
  w,p=test_alpha76.Combat76Tests().policy();p.fast_progression=True
  p.hunt_travel=SimpleNamespace(busy=False,confirmed=0,ticket_recovery=None,plan={'kind':'ticket','onward_hunt':True},
   mine_approach=lambda:True,approach_clock=(100,200),target_started=100)
  p.progress_monitor.tick(100,p);self.assertIsNone(p.search_goal)
 def test_owned_ticket_still_requires_native_consumption_and_arrival(self):
  # Existing native-flow regression is exercised with onward_hunt metadata.
  w,t,p=self.make();t.plan=dict(test_travel58.Travel58Tests().plan(w,'ticket'),item_id=4602,onward_hunt=True)
  t.regions.hunt_itinerary=SimpleNamespace(component=lambda *args:1)
  t.target_started=100;t.clock=100
  self.assertTrue(t.tick(100,p,True));self.assertEqual(t.confirmed,0)
  w.own.x,w.own.y=326000,328000;t.tick(101,p,True);self.assertEqual(t.confirmed,0)
  w.bag={};t.tick(102,p,True);self.assertEqual(t.confirmed,1)

class DeliveryLoop120Tests(unittest.TestCase):
 def test_pending_delivery_keeps_processing_world_without_repeating_decisions_or_spinning(self):
  import collections,queue,struct
  from pathlib import Path
  from unittest.mock import patch
  import hunter
  from navigation import Navigation
  from test_hunt import enter_packet
  stop=threading.Event();state={'pending':False,'receives':0,'ticks':0};polls=[];seen=[]
  wire=SimpleNamespace(send=Mock(),last_send=time.monotonic(),last_receive_at=time.monotonic(),heartbeat=Mock())
  client=SimpleNamespace(wire=wire,enter_payload=enter_packet(),pending_world=collections.deque(),report=Report(),world_handler=None)
  client.service=lambda cmd,payload:Client.service(client,cmd,payload)
  def receive(deadline):
   state['receives']+=1;n=state['receives']
   if n in (2,3):
    polls.append(deadline-time.monotonic())
    return 509,struct.pack('>IBHBI',123,0,1,1,252-n)
   if n>=4:state['pending']=False
   if n>8:raise AssertionError('AI did not resume after delivery')
   raise TimeoutError()
  pump=SimpleNamespace(receive=receive,queue=queue.Queue(),backlogged=lambda *a:False,
   delivery_pending=lambda:state['pending'],summary=lambda:{'enabled':True},close=Mock(),error=None)
  def tick(policy):
   state['ticks']+=1;seen.append(policy.world.own.values[1])
   if state['ticks']==1:state['pending']=True
   else:stop.set()
  nav=Navigation(Path(__file__).resolve().parents[1]/'assets/garner-navigation.json')
  with patch('network_pump.start_pump',return_value=pump),patch.object(hunter.Hunter,'tick',autospec=True,side_effect=tick),patch.object(hunter.Hunter,'decision_interval',return_value=0),patch.object(Report,'write',return_value=True):
   hunter.hunt(client,1,stop,client.report,nav,tell=lambda *a:None)
  self.assertEqual(state['ticks'],2);self.assertEqual(seen[-1],249)
  self.assertEqual(len(polls),2);self.assertTrue(all(.01<gap<=.05 for gap in polls))
  self.assertGreaterEqual(client.report.result['decision_loop']['outbound_decisions_deferred'],2)

if __name__=='__main__':unittest.main()

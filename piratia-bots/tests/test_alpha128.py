"""Ready native bytes are input backlog even with an empty published queue."""
import concurrent.futures,struct,time,unittest
from unittest.mock import patch
from classic_crypto import PacketCipher
from test_hunt import world_fixture
from test_alpha122 import Independent122Tests
import test_alpha119 as native

class Buffered128(unittest.TestCase):
 clients=Independent122Tests.clients
 suspended=Independent122Tests.suspended
 def test_fresh_maintenance_cannot_hide_complete_buffered_packets(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.buffer.extend(native.frame(509,b'owned'))
   p.transport.last_service=time.monotonic()
   self.assertTrue(p.queue.empty());self.assertTrue(p.backlogged())
   self.assertEqual(p.receive(time.monotonic()),(509,b'owned'))
   self.assertGreater(p.transport.actor_buffer_drains,0);self.assertFalse(p.backlogged())
 def test_native_own_move_ack_behind_foreign_broadcasts_is_applied_in_order(self):
  io,[(c,s,p)]=self.clients(1);w=world_fixture()
  def movement(actor,packet,point):
   data=struct.pack('<iiii',*point,*point)
   return struct.pack('>IIBHHH',actor,packet,1,1,1,len(data))+data
  with self.suspended(io):
   frames=[native.frame(508,movement(100000+i,1,(223150,278650))) for i in range(512)]
   frames.append(native.frame(508,movement(w.own_id,77,(223750,278650))))
   c.wire.buffer.extend(b''.join(frames));p.transport.last_service=time.monotonic()
   applied=0
   while p.backlogged() or not p.queue.empty():
    p.transport.last_service=time.monotonic()
    command,body=p.receive(time.monotonic());w.observe(command,body);applied+=1
   self.assertEqual(applied,513);self.assertEqual(w.move_packet_number,77)
   self.assertEqual(w.own.position,(223750,278650));self.assertFalse(c.wire.buffer)
 def test_600_ciphered_streams_drain_bursts_without_dropping_or_reordering(self):
  io,rows=self.clients(600)
  with self.suspended(io):
   for i,(c,s,p) in enumerate(rows):
    seed=b'1234';key=struct.pack('>I',i+1);c.wire.in_cipher=PacketCipher(seed,key);enc=PacketCipher(seed,key)
    c.wire.buffer.extend(b''.join(native.frame(509,struct.pack('>II',i,n),enc) for n in range(64)))
    p.transport.last_service=time.monotonic()
   def consume(row):
    i,(c,s,p)=row
    for n in range(64):
     p.transport.last_service=time.monotonic()
     self.assertEqual(p.receive(time.monotonic()),(509,struct.pack('>II',i,n)))
    self.assertFalse(p.backlogged());self.assertFalse(c.wire.buffer)
   with concurrent.futures.ThreadPoolExecutor(8) as workers:list(workers.map(consume,enumerate(rows)))
   self.assertEqual(len(io.groups),5)
 def test_partial_frame_is_not_backlog_and_does_not_advance_cipher(self):
  io,[(c,s,p)]=self.clients(1);seed=b'1234';key=b'abcdef';c.wire.in_cipher=PacketCipher(seed,key)
  enc=PacketCipher(seed,key);packet=native.frame(509,b'complete',enc)
  with self.suspended(io):
   c.wire.buffer.extend(packet[:3]);p.transport.last_service=time.monotonic()
   self.assertFalse(p.backlogged())
   with self.assertRaises(TimeoutError):p.receive(time.monotonic())
   c.wire.buffer.extend(packet[3:]);self.assertEqual(p.receive(time.monotonic()),(509,b'complete'))
 def test_actor_buffer_drain_yields_if_reader_owns_cipher_lock(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.buffer.extend(native.frame(509,b'kept'));p.transport.last_service=time.monotonic()
   p.transport.read_lock.acquire()
   try:
    with self.assertRaises(TimeoutError):p.receive(time.monotonic())
    self.assertTrue(p.backlogged())
   finally:p.transport.read_lock.release()
   self.assertEqual(p.receive(time.monotonic()),(509,b'kept'))

# Parent socket checks already run in test_alpha122; avoid registering copies.
del Independent122Tests
if __name__=='__main__':unittest.main()

"""Entered native streams use bounded shared I/O without changing protocol or rewards."""
import concurrent.futures
from collections import deque
import socket
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from classic_crypto import PacketCipher
from classic_wire import ProtocolError
from headless import Client,Report
from network_pump import NetworkPump,start_pump
from network_io import POOL,Transport,IOGroup,WRITE_DEADLINE,MAX_OUT_BYTES


def frame(command,payload=b'',cipher=None):
 body=struct.pack('>H',command)+payload
 if cipher:body=cipher.encrypt(body)
 return struct.pack('>H',len(body)+2)+body


def read_exact(sock,count):
 result=b''
 while len(result)<count:
  part=sock.recv(count-len(result))
  if not part:raise ConnectionError('peer closed')
  result+=part
 return result


class SharedIO119Tests(unittest.TestCase):
 def client(self):
  a,b=socket.socketpair();r=Report();c=Client(a,r);c.wire.header_size=2
  self.addCleanup(a.close);self.addCleanup(b.close);b.settimeout(3)
  return c,b
 def pump(self,client,**limits):
  p=NetworkPump(client,**limits).start();self.addCleanup(p.close);return p
 def wait(self,condition,seconds=3):
  deadline=time.monotonic()+seconds
  while not condition():
   if time.monotonic()>=deadline:self.fail('condition not reached')
   time.sleep(.005)
 def test_partial_native_frames_preserve_order_and_do_not_apply_ai_world(self):
  c,s=self.client();c.world_handler=Mock();p=self.pump(c)
  packet=frame(504,b'one')+frame(509,b'two')
  for part in (packet[:1],packet[1:4],packet[4:9],packet[9:]):s.sendall(part)
  self.assertEqual(p.receive(time.monotonic()+3),(504,b'one'))
  self.assertEqual(p.receive(time.monotonic()+3),(509,b'two'));c.world_handler.assert_not_called()
 def test_ping_replies_continue_while_ai_does_not_read_world_queue(self):
  c,s=self.client();p=self.pump(c)
  s.sendall(frame(504,b'world')+frame(537)+frame(515,bytes(range(20))))
  self.assertEqual(read_exact(s,4),frame(17));self.assertEqual(read_exact(s,24),frame(15,bytes(range(20))))
  self.assertEqual(p.receive(time.monotonic()+3),(504,b'world'))
  until=time.monotonic()+1
  while p.pings<2 and time.monotonic()<until:time.sleep(.001)
  self.assertEqual(p.pings,2) # Send completion and its diagnostic counter are asynchronous.
 def test_600_native_connections_use_five_readers_and_keep_individual_packets(self):
  pairs=[self.client() for _ in range(600)]
  with concurrent.futures.ThreadPoolExecutor(16) as pool:pumps=list(pool.map(lambda row:self.pump(row[0]),pairs))
  self.assertEqual(len({p.thread for p in pumps}),5)
  for i,(c,s) in enumerate(pairs):s.sendall(frame(509,struct.pack('>I',i))+frame(504,struct.pack('>I',600-i)))
  for i,p in enumerate(pumps):
   self.assertEqual(p.receive(time.monotonic()+5),(509,struct.pack('>I',i)))
   self.assertEqual(p.receive(time.monotonic()+5),(504,struct.pack('>I',600-i)))
  for c,s in pairs:c.wire.send(6,b'own')
  for c,s in pairs:
   size=read_exact(s,2)
   while size==b'\0\2':size=read_exact(s,2) # Legal keepalive during a long600-client setup.
   self.assertEqual(size+read_exact(s,int.from_bytes(size,'big')-2),frame(6,b'own'))
  with concurrent.futures.ThreadPoolExecutor(16) as pool:list(pool.map(lambda p:p.close(),pumps))
  self.assertTrue(all(p.transport.closed.is_set() for p in pumps))
 def test_stateful_ciphers_are_isolated_and_ordered_in_both_directions(self):
  streams=[]
  for i in range(8):
   c,s=self.client();seed=bytes([1,2,4,8]);key=bytes([11+i,29+i,47+i,61+i,83+i,101+i])
   c.wire.in_cipher=PacketCipher(seed,key);c.wire.out_cipher=PacketCipher(seed,key)
   incoming=PacketCipher(seed,key);outgoing=PacketCipher(seed,key);p=self.pump(c)
   streams.append((c,s,p,incoming,outgoing))
  for n in range(30):
   for i,(c,s,p,enc,dec) in enumerate(streams):
    body=bytes([i,n])*40;s.sendall(frame(504,body,enc));c.wire.send(6,body)
   for i,(c,s,p,enc,dec) in enumerate(streams):
    body=bytes([i,n])*40
    self.assertEqual(p.receive(time.monotonic()+3),(504,body))
    size=struct.unpack('>H',read_exact(s,2))[0];self.assertEqual(dec.decrypt(read_exact(s,size-2)),b'\0\6'+body)
 def test_close_drains_queued_frame_then_restores_normal_logout_transport(self):
  c,s=self.client();p=self.pump(c);c.wire.send(6,b'last-command');p.close()
  self.assertEqual(read_exact(s,16),frame(6,b'last-command'))
  self.assertIsNone(c.wire.frame_sink);self.assertFalse(c.wire.background_reader_active)
  c.wire.send(432);self.assertEqual(read_exact(s,4),frame(432))
 def test_keepalive_does_not_consume_a_cipher_packet(self):
  c,s=self.client();p=self.pump(c);s.sendall(b'\0\2'+frame(504,b'ok'))
  self.assertEqual(p.receive(time.monotonic()+3),(504,b'ok'))
 def test_one_malformed_stream_does_not_disconnect_other_clients(self):
  c1,s1=self.client();p1=self.pump(c1);c2,s2=self.client();p2=self.pump(c2)
  s1.sendall(b'\0\1');self.wait(lambda:p1.error is not None)
  self.assertIsInstance(p1.error,ProtocolError);s2.sendall(frame(504,b'alive'))
  self.assertEqual(p2.receive(time.monotonic()+3),(504,b'alive'));self.assertIsNone(p2.error)
 def test_one_server_disconnect_does_not_disconnect_other_clients(self):
  c1,s1=self.client();p1=self.pump(c1);c2,s2=self.client();p2=self.pump(c2)
  s1.close();self.wait(lambda:p1.error is not None);s2.sendall(frame(504,b'alive'))
  self.assertEqual(p2.receive(time.monotonic()+3),(504,b'alive'))
 def test_closed_owner_fd_does_not_kill_shared_reader(self):
  c1,s1=self.client();p1=self.pump(c1);c2,s2=self.client();p2=self.pump(c2)
  c1.wire.sock.close();s2.sendall(frame(504,b'alive'))
  self.assertEqual(p2.receive(time.monotonic()+3),(504,b'alive'))
 def test_incoming_packet_overflow_reconnects_without_silent_drop(self):
  c,s=self.client();p=self.pump(c,max_packets=1)
  s.sendall(frame(504,b'a')+frame(509,b'b'));self.wait(lambda:p.error is not None)
  with self.assertRaises(ConnectionError):p.receive(time.monotonic()+1)
 def test_outgoing_overflow_fails_entire_stream_instead_of_skipping_cipher_frame(self):
  c,s=self.client();p=self.pump(c)
  with c.wire.send_lock,patch.object(p.transport,'flush'):
   with self.assertRaises(ConnectionError):
    for _ in range(6):c.wire.send(6,b'x'*65000)
  self.wait(lambda:p.transport.closed.is_set());self.assertIsNotNone(p.error)
 def test_no_old_thread_survives_as_an_individual_reader_after_close(self):
  c,s=self.client();p=self.pump(c);reader=p.thread;p.close()
  self.assertTrue(p.transport.closed.is_set());self.assertTrue(reader.is_alive())
  self.assertEqual(p.summary()['transport']['mode'],'shared_selector')
 def test_report_metadata_lock_does_not_block_real_frames_or_peers(self):
  c,s=self.client();p=self.pump(c);other,peer=self.client();q=self.pump(other)
  c.report.lock.acquire()
  try:
   s.sendall(frame(509,b'own')+frame(537));peer.sendall(frame(504,b'peer'))
   self.assertEqual(p.receive(time.monotonic()+2),(509,b'own'))
   self.assertEqual(q.receive(time.monotonic()+2),(504,b'peer'))
   self.assertEqual(read_exact(s,4),frame(17))
  finally:c.report.lock.release()
  c.report.event('send',999,0);self.assertEqual(len(c.report.deferred_events),0)
 def test_busy_consumer_queue_keeps_native_order_without_blocking_peers(self):
  c,s=self.client();p=self.pump(c);other,peer=self.client();q=self.pump(other)
  p.queue.mutex.acquire()
  try:
   s.sendall(frame(509,b'first')+frame(504,b'second'));peer.sendall(frame(504,b'peer'))
   self.assertEqual(q.receive(time.monotonic()+2),(504,b'peer'))
   self.wait(lambda:p.transport.unpublished is not None)
   self.wait(lambda:p.transport.mask==0)
   self.assertLessEqual(len(c.wire.buffer),131072)
   stamp=p.transport.unpublished[2]
  finally:p.queue.mutex.release()
  self.wait(lambda:p.queue.qsize()>0)
  with p.queue.mutex:self.assertEqual(p.queue.queue[0][2],stamp)
  self.assertEqual(p.receive(time.monotonic()+2),(509,b'first'));self.assertEqual(p.receive(time.monotonic()+2),(504,b'second'))
 def test_busy_consumer_byte_counter_does_not_block_peers_or_duplicate_packets(self):
  c,s=self.client();p=self.pump(c);other,peer=self.client();q=self.pump(other)
  p.lock.acquire()
  try:
   s.sendall(frame(509,b'abc'));peer.sendall(frame(504,b'peer'))
   self.assertEqual(q.receive(time.monotonic()+2),(504,b'peer'));self.wait(lambda:p.transport.unpublished is not None)
  finally:p.lock.release()
  self.assertEqual(p.receive(time.monotonic()+2),(509,b'abc'));self.assertEqual(p.bytes,0)
 def test_busy_own_send_lock_defers_ping_without_blocking_other_sockets(self):
  c,s=self.client();p=self.pump(c);other,peer=self.client();q=self.pump(other)
  c.wire.send_lock.acquire()
  try:
   s.sendall(frame(537)+frame(509,b'after-ping'));peer.sendall(frame(504,b'peer'))
   self.assertEqual(q.receive(time.monotonic()+2),(504,b'peer'));self.wait(lambda:p.transport.unpublished is not None)
  finally:c.wire.send_lock.release()
  self.assertEqual(read_exact(s,4),frame(17));self.assertEqual(p.receive(time.monotonic()+2),(509,b'after-ping'))
 def test_rpc_header_format_stays_identical(self):
  c,s=self.client();c.wire.header_size=6;p=self.pump(c)
  body=b'\x80\0\0\0'+struct.pack('>H',504)+b'native'
  s.sendall(struct.pack('>H',len(body)+2)+body)
  self.assertEqual(p.receive(time.monotonic()+2),(504,b'native'))
  c.wire.send(6,b'action');out=b'\x80\0\0\0'+struct.pack('>H',6)+b'action'
  self.assertEqual(read_exact(s,len(out)+2),struct.pack('>H',len(out)+2)+out)
 def test_native_inbound_byte_overflow_requires_reconnect(self):
  c,s=self.client();p=self.pump(c,max_bytes=2);s.sendall(frame(509,b'abc'))
  self.wait(lambda:p.error is not None)
  with self.assertRaises(ConnectionError):p.receive(time.monotonic()+1)
 def test_read_queue_still_exposes_age_and_byte_accounting(self):
  c,s=self.client();p=self.pump(c);s.sendall(frame(509,b'abc'));self.wait(lambda:p.queue.qsize()==1)
  self.assertEqual(p.summary()['queued_bytes'],3);self.assertEqual(p.receive(time.monotonic()+1),(509,b'abc'))
  self.assertEqual(p.summary()['queued_bytes'],0)


class PartialWrite119Tests(unittest.TestCase):
 def transport(self,sender):
  sock=SimpleNamespace(gettimeout=lambda:10,send=sender)
  wire=SimpleNamespace(sock=sock,send_lock=threading.RLock())
  pump=SimpleNamespace(client=SimpleNamespace(wire=wire),error=None)
  group=SimpleNamespace(pool=SimpleNamespace(groups=[]));t=Transport(pump,group)
  return t
 def test_partial_writes_keep_complete_frame_order(self):
  result=bytearray()
  def send(data):result.extend(data[:3]);return min(3,len(data))
  t=self.transport(send);a=frame(6,b'12345');b=frame(15,b'67890');t.enqueue(a);t.enqueue(b)
  for _ in range(20):IOGroup.write(None,t)
  self.assertEqual(bytes(result),a+b);self.assertEqual(t.queued_bytes,0);self.assertEqual(t.writes,2)
 def test_would_block_preserves_pending_encrypted_bytes(self):
  t=self.transport(Mock(side_effect=BlockingIOError));packet=frame(6,b'123');t.enqueue(packet)
  IOGroup.write(None,t);self.assertEqual(t.current[1],packet);self.assertEqual(t.offset,0);self.assertEqual(t.queued_bytes,len(packet))
 def test_busy_own_send_lock_does_not_park_other_sockets(self):
  t=self.transport(Mock(return_value=4));t.enqueue(frame(17));pool=concurrent.futures.ThreadPoolExecutor(1)
  t.wire.send_lock.acquire()
  try:pool.submit(IOGroup.write,None,t).result(timeout=1);self.assertEqual(len(t.out),1)
  finally:t.wire.send_lock.release();pool.shutdown(wait=True)
 def test_old_queued_frame_is_written_if_socket_is_writable(self):
  send=Mock(return_value=4);t=self.transport(send);packet=frame(17)
  t.out.append((time.monotonic()-WRITE_DEADLINE-1,packet));t.queued_bytes=len(packet)
  IOGroup.write(None,t);send.assert_called_once();self.assertEqual(t.writes,1)
  self.assertEqual(t.queued_bytes,0)
 def test_zero_byte_write_is_a_broken_stream(self):
  t=self.transport(lambda packet:0);t.enqueue(frame(17))
  with self.assertRaises(ConnectionError):IOGroup.write(None,t)

if __name__=='__main__':unittest.main()

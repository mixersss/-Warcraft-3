"""Whole-population scheduling, actor-owned navigation and delayed registration."""
import concurrent.futures
import contextvars
import copy
import queue
import selectors
import socket
import struct
import threading
import time
import unittest
from collections import deque
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from actor_scheduler import ActorLocal,ActorScheduler
from headless import Client,Report
from hunter import _hunt_steps
from navigation import Navigation
from network_io import IOPool,IOGroup
from network_pump import NetworkPump
from test_hunt import enter_packet,FIXTURES
import test_alpha119 as native


class Source:
 def __init__(self):self.queue=queue.Queue();self.actor_wake=None
 def publish(self,value):
  self.queue.put(value)
  if self.actor_wake:self.actor_wake()
 def receive(self,deadline):
  try:return self.queue.get_nowait()
  except queue.Empty:raise TimeoutError()


class Actors123Tests(unittest.TestCase):
 def scheduler(self,count=8):
  s=ActorScheduler(count);self.addCleanup(s.close);return s
 def test_600_independent_actors_finish_without_600_active_ai_threads(self):
  scheduler=self.scheduler();local=ActorLocal();rows=[]
  def actor(index):
   local.owner=index;local.searches={index:'pending'}
   packet=yield time.monotonic()+10
   self.assertEqual(local.owner,index);self.assertEqual(local.searches,{index:'pending'})
   return packet
  for i in range(600):
   source=Source();future=scheduler.submit(actor(i),source,threading.Event());rows.append((source,future))
  for i,(source,future) in enumerate(rows):source.publish(i)
  self.assertEqual([f.result(timeout=4) for s,f in rows],list(range(600)))
  self.assertLessEqual(scheduler.peak_active,8);self.assertEqual(len(scheduler.threads),8)
 def test_navigation_context_survives_moving_between_worker_threads(self):
  local=ActorLocal();a=contextvars.Context();b=contextvars.Context()
  a.run(setattr,local,'blocked_cells',{(1,2)});b.run(setattr,local,'blocked_cells',{(9,8)})
  with concurrent.futures.ThreadPoolExecutor(2) as workers:
   self.assertEqual(workers.submit(a.run,getattr,local,'blocked_cells').result(),{(1,2)})
   self.assertEqual(workers.submit(b.run,getattr,local,'blocked_cells').result(),{(9,8)})
 def test_actual_navigation_pending_searches_are_actor_owned(self):
  nav=Navigation(Path(__file__).resolve().parents[1]/'assets/argent-navigation.json');nav.enable_incremental()
  contexts=[contextvars.Context(),contextvars.Context()]
  def begin(index):
   nav.begin_turn();nav.local.searches[index]='own';nav.local.obstacles={index:10};nav.end_turn()
  for i,c in enumerate(contexts):c.run(begin,i)
  for i,c in enumerate(contexts):self.assertEqual(c.run(lambda:dict(nav.local.searches)),{i:'own'})
 def test_slow_actor_does_not_stop_other_actors(self):
  s=self.scheduler(2);gate=threading.Event();entered=threading.Event()
  def slow():
   entered.set();gate.wait(2)
   try:yield time.monotonic()+.01
   except TimeoutError:return 'slow'
  def fast():
   try:yield time.monotonic()
   except TimeoutError:return 'fast'
  a=s.submit(slow(),Source(),threading.Event());self.assertTrue(entered.wait(1))
  try:self.assertEqual(s.submit(fast(),Source(),threading.Event()).result(timeout=1),'fast')
  finally:gate.set()
  self.assertEqual(a.result(timeout=1),'slow')
 def test_repeated_wakes_never_run_a_generator_concurrently(self):
  s=self.scheduler();source=Source();entered=threading.Event();release=threading.Event()
  def actor():
   yield time.monotonic()+3
   entered.set();release.wait(2)
   try:yield time.monotonic()+.01
   except TimeoutError:pass
   return 'done'
  future=s.submit(actor(),source,threading.Event());source.publish(1);self.assertTrue(entered.wait(1))
  try:
   with concurrent.futures.ThreadPoolExecutor(8) as w:list(w.map(lambda _:source.actor_wake(),range(1000)))
  finally:release.set()
  self.assertEqual(future.result(timeout=2),'done')
 def test_receive_deadline_is_delivered_as_timeout(self):
  s=self.scheduler();source=Source()
  def actor():
   try:yield time.monotonic()+.03
   except TimeoutError:return 'timed-out'
  self.assertEqual(s.submit(actor(),source,threading.Event()).result(timeout=1),'timed-out')
 def test_stop_runs_cleanup_and_removes_network_wake(self):
  s=self.scheduler();source=Source();stop=threading.Event();cleaned=[]
  def actor():
   try:
    while not stop.is_set():
     try:yield time.monotonic()+10
     except TimeoutError:pass
   finally:cleaned.append(True)
  future=s.submit(actor(),source,stop);stop.set();future.result(timeout=1)
  self.assertEqual(cleaned,[True]);self.assertIsNone(source.actor_wake)
 def test_one_actor_exception_does_not_stop_the_scheduler(self):
  s=self.scheduler()
  def bad():
   try:yield time.monotonic()
   except TimeoutError:raise ValueError('isolated')
  def good():
   try:yield time.monotonic()
   except TimeoutError:return 5
  with self.assertRaises(ValueError):s.submit(bad(),Source(),threading.Event()).result(timeout=1)
  self.assertEqual(s.submit(good(),Source(),threading.Event()).result(timeout=1),5)
 def test_notification_under_held_scheduler_lock_is_not_blocking(self):
  s=self.scheduler();source=Source()
  def actor():return (yield time.monotonic()+10)
  future=s.submit(actor(),source,threading.Event())
  with s.cv:
   with concurrent.futures.ThreadPoolExecutor(1) as w:w.submit(source.publish,7).result(timeout=1)
  self.assertEqual(future.result(timeout=1),7)
 def test_wake_deadlines_do_not_accumulate_unbounded_heap_entries(self):
  s=self.scheduler(1);source=Source();stop=threading.Event()
  def actor():
   while not stop.is_set():
    try:yield time.monotonic()+10
    except TimeoutError:pass
  future=s.submit(actor(),source,stop)
  for _ in range(20000):source.actor_wake()
  time.sleep(.05)
  with s.cv:self.assertLessEqual(len(s.heap),128)
  stop.set();future.result(timeout=1)
 def test_native_receive_failure_is_delivered_to_only_its_actor(self):
  s=self.scheduler();source=Source();source.receive=lambda _:(_ for _ in ()).throw(ConnectionError('native peer'))
  def actor():
   try:yield time.monotonic()+.01
   except ConnectionError:return 'handled'
  self.assertEqual(s.submit(actor(),source,threading.Event()).result(timeout=1),'handled')


class Registration123Tests(unittest.TestCase):
 def pair(self):
  a,b=socket.socketpair();b.settimeout(3);client=Client(a,Report());client.wire.header_size=2
  client.wire.background_reader_active=True;pump=NetworkPump(client)
  self.addCleanup(a.close);self.addCleanup(b.close);self.addCleanup(pump.close)
  return client,b,pump
 def test_delayed_selector_does_not_block_already_entered_native_client(self):
  pool=IOPool();c,s,p=self.pair();entered=threading.Event();release=threading.Event();original=IOGroup.commands
  def pause(group):
   if group.pool is pool:entered.set();release.wait(3)
   return original(group)
  try:
   with patch.object(IOGroup,'commands',pause):
    started=time.monotonic();t=pool.attach(p)
    self.assertLess(time.monotonic()-started,.5);self.assertTrue(entered.wait(1));self.assertFalse(t.ready.is_set())
    c.wire.send(6,b'owned');self.assertEqual(native.read_exact(s,9),native.frame(6,b'owned'))
    s.sendall(native.frame(509,b'world'));self.assertEqual(p.receive(time.monotonic()+1),(509,b'world'))
  finally:release.set()
 def test_reader_cleanup_never_waits_on_pool_allocation_lock(self):
  pool=IOPool();c,s,p=self.pair();t=pool.attach(p)
  pool.lock.acquire();workers=concurrent.futures.ThreadPoolExecutor(1)
  try:workers.submit(p.close).result(timeout=1);self.assertTrue(t.closed.is_set())
  finally:pool.lock.release();workers.shutdown()
 def test_repeated_detach_reuses_reader_capacity(self):
  pool=IOPool()
  for _ in range(140):
   c,s,p=self.pair();pool.attach(p);p.close();c.wire.sock.close();s.close()
  self.assertEqual(len(pool.groups),1)
 def test_reused_descriptor_removes_only_the_stale_closed_socket(self):
  self.check_stale_descriptor(False)
 def test_completed_transport_left_in_selector_is_not_a_live_duplicate(self):
  self.check_stale_descriptor(True)
 def check_stale_descriptor(self,completed):
  from network_io import Transport
  class Descriptor:
   def __init__(self):self.fd=99
   def fileno(self):return self.fd
   def gettimeout(self):return 0
   def settimeout(self,_):pass
   def setblocking(self,_):pass
  group=object.__new__(IOGroup);group.pool=SimpleNamespace(releases=queue.SimpleQueue())
  group.selector=selectors.SelectSelector();group.control=queue.SimpleQueue();group.channels={}
  def transport():
   wire=SimpleNamespace(sock=Descriptor(),send_lock=threading.RLock())
   return Transport(SimpleNamespace(client=SimpleNamespace(wire=wire),error=None,stopping=threading.Event()),group)
  old=transport();new=transport();group.selector.register(old.wire.sock,selectors.EVENT_READ,old)
  group.channels[id(old)]=old;old.wire.sock.fd=-1
  if completed:old.closed.set()
  group.control.put(('add',new));group.commands()
  self.assertIsNone(new.pump.error);self.assertTrue(new.ready.is_set());self.assertFalse(new.closed.is_set())
  self.assertIs(group.selector.get_key(new.wire.sock).data,new)
  self.assertNotIn(id(old),group.channels)


class NativeHunt123Tests(unittest.TestCase):
 def test_actual_hunt_generator_consumes_native_mob_and_submits_attack(self):
  a,b=socket.socketpair();b.settimeout(3);c=Client(a,Report());c.wire.header_size=2
  c.enter_payload=enter_packet();c.pending_world=deque();c.wire.background_reader_active=True
  p=NetworkPump(c);IOPool().attach(p);scheduler=ActorScheduler(2);stop=threading.Event();report=Report()
  nav=Navigation(Path(__file__).resolve().parents[1]/'assets/argent-navigation.json');nav.combat_bits=None
  steps=_hunt_steps(c,3.35,stop,report,nav,lambda *a:None,'actor123',None,False,None,None,0,'farm',p,lambda _:None)
  try:
   with patch.object(Report,'write',return_value=True):
    future=scheduler.submit(steps,p,stop)
    mob=b'\0'+bytes.fromhex(FIXTURES['monster_base'])+bytes(4)+bytes.fromhex(FIXTURES['monster_attrs'])+b'\0'
    b.sendall(native.frame(504,mob))
    # Native server confirms the requested approach before an in-range attack.
    until=time.monotonic()+3
    while time.monotonic()<until:
     size=int.from_bytes(native.read_exact(b,2),'big')
     if size==2:continue
     packet=native.read_exact(b,size-2)
     if int.from_bytes(packet[:2],'big')!=6:continue
     body=packet[2:]
     if body[8]==2:break
     if body[8]==1:
      actor,number=struct.unpack('>II',body[:8])
      ack=struct.pack('>IIBHH',actor,number,1,1,1)+body[9:]
      b.sendall(native.frame(508,ack))
    future.result(timeout=5)
   self.assertGreater(report.result['hunt']['attack_requests'],0,report.result['hunt']['state'])
   self.assertGreater(report.result['decision_loop']['count'],0)
   self.assertLessEqual(scheduler.peak_active,2)
  finally:stop.set();scheduler.close();p.close();a.close();b.close()

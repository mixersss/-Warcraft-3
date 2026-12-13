"""Fresh native traffic cannot indefinitely veto decisions; armour includes evasion."""
import collections,copy,json,socket,struct,threading,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from network_pump import NetworkPump
from network_io import IOPool
from headless import Client,Report
from actor_scheduler import ActorScheduler
from hunter import _hunt_steps
from navigation import Navigation
from equipment import ItemCatalog,Equipment
from town import Town
from life import LifeItems
from inventory import BagItem
from test_alpha122 import Independent122Tests
from test_hunt import enter_packet,FIXTURES
import test_alpha119 as native
import test_development
import test_alpha118
ROOT=Path(__file__).resolve().parents[1]

class Input130Tests(unittest.TestCase):
 clients=Independent122Tests.clients
 suspended=Independent122Tests.suspended
 def test_fresh_complete_input_requests_drain_without_vetoing_a_decision(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.buffer.extend(native.frame(509,b'young'));p.transport.track_input(100)
   self.assertTrue(p.backlogged(100.5));self.assertFalse(p.decision_backlogged(100.5))
   self.assertTrue(p.decision_backlogged(103))
 def test_young_large_queue_does_not_mean_old_world(self):
  p=NetworkPump(SimpleNamespace())
  for i in range(300):p.publish(509,bytes(4),received_at=100)
  self.assertTrue(p.backlogged(100.5));self.assertFalse(p.decision_backlogged(100.5))
  self.assertTrue(p.decision_backlogged(102.1))
 def test_decode_preserves_old_receive_time_in_published_queue(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.buffer.extend(native.frame(509,b'old'));p.transport.track_input(100)
   p.transport.group.decode(p.transport)
   self.assertEqual(p.queue.queue[0][2],100);self.assertTrue(p.decision_backlogged(103))
   self.assertEqual(p.receive(time.monotonic()),(509,b'old'))
   self.assertFalse(p.decision_backlogged(103));self.assertEqual(p.transport.inbound_tracked,0)
 def test_consumed_old_chunk_does_not_age_newer_wire_bytes(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   a=native.frame(509,b'old');b=native.frame(509,b'new')
   c.wire.buffer.extend(a);p.transport.track_input(100)
   c.wire.buffer.extend(b);p.transport.track_input(103)
   with patch('network_io.DECODE_FRAME_LIMIT',1):p.transport.group.decode(p.transport)
   self.assertEqual(p.receive(time.monotonic()),(509,b'old'))
   self.assertTrue(p.backlogged(103.5));self.assertFalse(p.decision_backlogged(103.5))
   self.assertEqual(p.transport.inbound_tracked,len(b));self.assertEqual(p.receive(time.monotonic()),(509,b'new'))
 def test_keepalive_consumed_before_partial_frame_keeps_byte_accounting(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   c.wire.buffer.extend(b'\0\2'+native.frame(509,b'partial')[:3]);p.transport.track_input(100)
   p.transport.group.decode(p.transport)
   self.assertEqual(p.transport.inbound_tracked,3);self.assertEqual(sum(n for n,t in p.transport.inbound_segments),3)
   self.assertFalse(p.decision_backlogged(200))
 def test_stalled_unpublished_event_remains_a_decision_barrier(self):
  io,[(c,s,p)]=self.clients(1)
  with self.suspended(io):
   p.transport.unpublished=(509,b'kept',100)
   self.assertFalse(p.decision_backlogged(100.5));self.assertTrue(p.decision_backlogged(103))

class Native130Tests(unittest.TestCase):
 def test_actual_hunt_attacks_under_persistent_fresh_backlog_signal(self):
  a,b=socket.socketpair();b.settimeout(.1);c=Client(a,Report());c.wire.header_size=2
  c.enter_payload=enter_packet();c.pending_world=collections.deque();c.wire.background_reader_active=True
  p=NetworkPump(c);IOPool().attach(p);scheduler=ActorScheduler(2);stop=threading.Event();report=Report()
  nav=Navigation(ROOT/'assets/argent-navigation.json');nav.combat_bits=None
  steps=_hunt_steps(c,3.35,stop,report,nav,lambda *a:None,'native130',None,False,None,None,0,'farm',p,lambda _:None)
  attacked=False
  try:
   # Continuous *young* input readiness used to veto every policy decision.
   # Use real native mob/ack/attack frames, without fabricating world attributes.
   with patch.object(Report,'write',return_value=True),patch.object(NetworkPump,'backlogged',return_value=True):
    future=scheduler.submit(steps,p,stop)
    mob=b'\0'+bytes.fromhex(FIXTURES['monster_base'])+bytes(4)+bytes.fromhex(FIXTURES['monster_attrs'])+b'\0'
    b.sendall(native.frame(504,mob));until=time.monotonic()+3
    while time.monotonic()<until:
     try:size=int.from_bytes(native.read_exact(b,2),'big')
     except socket.timeout:continue
     if size==2:continue
     packet=native.read_exact(b,size-2)
     if int.from_bytes(packet[:2],'big')!=6:continue
     body=packet[2:]
     if body[8]==2:attacked=True;break
     if body[8]==1:
      actor,number=struct.unpack('>II',body[:8])
      b.sendall(native.frame(508,struct.pack('>IIBHH',actor,number,1,1,1)+body[9:]))
    stop.set();future.result(timeout=3)
   self.assertTrue(attacked);self.assertGreater(report.result['decision_loop']['count'],0)
  finally:stop.set();scheduler.close();p.close();a.close();b.close()

class Boots130Tests(unittest.TestCase):
 def make(self,job=13,body=4):
  w=test_development.scene();w.own.model=body;w.own.values.update({0:50,4:job,8:1000000,1:1000,31:1000,2:200,32:200})
  w.own.equipment={4:641,9:97 if job in (13,14) else 140}
  w.own.equipment_details={4:{'identity':641,'valid':True,'instance_attributes':[[36,2]]}}
  w.bag_capacity=48;w.bag_ready=True;w.bag={}
  gear=ItemCatalog(ROOT/'assets/items.json');life=LifeItems(ROOT/'assets')
  life.owner_shops={'catalog_revision':60};life.equipment_goals={'items':{}}
  t=Town(w,life,gear,{'first_job':5 if job in (13,14) else 2,'target_job':job},__import__('random').Random(1),w.own.position)
  return w,t,gear
 def test_ami_cleric_boots_have_real_non_defence_value(self):
  w,t,c=self.make();self.assertEqual(c.gear[734]['defence'],0);self.assertEqual(c.gear[734]['dodge'],20)
  self.assertGreater(c.upgrade(w.own,734,10)[0],0)
 def test_ami_boots_enter_paid_goal_before_expensive_accessory(self):
  w,t,c=self.make();t.life.equipment_goals['items']['4611']={'level':50};t.life.prices[4611]=900000
  # Isolate the weak feet slot; ordinary gloves are already suitable.
  w.own.equipment[3]=558
  self.assertEqual(t.equipment_goal(),734)
 def test_sharpshooter_boot_goal_matches_known_hannah_stock(self):
  w,t,c=self.make(12,3);w.own.equipment[3]=488
  goal=t.equipment_goal();self.assertIsNotNone(goal);self.assertEqual(c.gear[goal]['links'],[4])
  self.assertTrue(any(goal in shop['offers'] and shop['name']=='Tailor - Hannah' for shop in t.life.services['shops']['darkblue']))
 def test_native_instance_dodge_replaces_catalog_minimum_without_double_count(self):
  w,t,c=self.make();plain=c.loadout_score(w.own,{4:734})
  item=BagItem(734,1,100,100,0,0,0,True,instance_attributes=((39,25),))
  actual=c.loadout_score(w.own,{4:734},{4:item})
  self.assertEqual(actual-plain,10)
 def test_purchase_does_not_equip_until_real_inventory_and_native_look(self):
  w,t,c=self.make();e=Equipment(w,c,Mock());p=SimpleNamespace(sequence=1,emit=Mock())
  self.assertFalse(e.tick(100,p,True));self.assertEqual(w.own.equipment[4],641)
  w.bag[5]=BagItem(734,1,100,100,0,0,0,True,instance_attributes=((39,20),))
  self.assertTrue(e.tick(101,p,True));self.assertEqual(w.own.equipment[4],641);self.assertEqual(e.confirmed,0)
  w.own.equipment[4]=734;w.bag.clear();e.tick(102,p,True);self.assertEqual(e.confirmed,1)
 def test_wrong_body_level_and_job_still_rejected(self):
  w,t,c=self.make();w.own.model=3;self.assertIsNone(c.upgrade(w.own,734,10))
  w.own.model=4;w.own.values[0]=40;self.assertIsNone(c.upgrade(w.own,734,10))
  w.own.values.update({0:50,4:12});self.assertIsNone(c.upgrade(w.own,734,10))

# Helpers are exercised by their original module as well.
del Independent122Tests
if __name__=='__main__':unittest.main()

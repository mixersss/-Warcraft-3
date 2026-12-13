"""Ready actor fairness and native empty-offhand equipment protocol."""
import dataclasses,threading,time,unittest,copy
from unittest.mock import Mock
from pathlib import Path
from actor_scheduler import ActorScheduler
from equipment import Equipment,ItemCatalog
from test_alpha123 import Source
import test_mechanics as fixtures
import test_alpha43

class Fairness125(unittest.TestCase):
 def test_broadcast_wake_never_moves_overdue_actor_to_back_of_queue(self):
  scheduler=ActorScheduler(1);source=Source();ready=threading.Event()
  def steps():
   ready.set();value=yield time.monotonic()+100
   return value
  try:
   future=scheduler.submit(steps(),source,threading.Event());self.assertTrue(ready.wait(1));job=future.actor_job
   until=time.monotonic()+1
   while job.running and time.monotonic()<until:time.sleep(.001)
   with scheduler.cv:
    self.assertFalse(job.running);scheduler.schedule(job,time.monotonic()-20)
    source.queue.put('packet');scheduler.pending[job]=True;scheduler.cv.notify()
   self.assertEqual(future.result(timeout=2),'packet');self.assertGreaterEqual(job.maximum_ready_wait,20)
  finally:scheduler.close()

class Offhand125(unittest.TestCase):
 def make(self):
  w=fixtures.actor();w.own.model=1;w.own.values.update({0:55,4:9});w.bag_capacity=48;w.bag_ready=True
  w.own.equipment={9:774,6:1};w.own.equipment_details={6:dataclasses.asdict(fixtures.item(1))}
  w.bag={2:fixtures.item(774)};c=ItemCatalog(Path(__file__).resolve().parents[1]/'assets/items.json')
  e=Equipment(w,c,Mock());p=Mock();p.sequence=1;p.pending_action=None
  return w,c,e,p
 def test_native_auto_empty_left_hand_preserves_right_hand(self):
  w,c,e,p=self.make();w.own.equipment.pop(6)
  change=c.transition(w.own,774,10);self.assertEqual(change[1],6)
  self.assertEqual(change[0],{9:774,6:774});self.assertEqual(change[2],[])
 def test_second_sword_is_upgrade_even_when_same_as_primary(self):
  w,c,e,p=self.make();self.assertIsNone(c.upgrade(w.own,774,10));self.assertGreater(c.offhand_upgrade(w.own,774,10)[0],0)
 def test_unequip_only_weak_hand_then_wait_for_actual_bag_confirmation(self):
  w,c,e,p=self.make();self.assertTrue(e.offhand_tick(100,p,True))
  first=p.emit.call_args.args[0];self.assertEqual(first[8:10],bytes([10,6]));self.assertEqual(w.own.equipment,{9:774,6:1})
  p.emit.reset_mock();self.assertTrue(e.offhand_tick(101,p,True));p.emit.assert_not_called()
  w.own.equipment.pop(6);w.bag[0]=fixtures.item(1)
  self.assertTrue(e.offhand_tick(102,p,True));self.assertEqual(p.emit.call_args.args[0][8],11);self.assertEqual(e.pending[1],[6])
  w.bag.pop(2);w.own.equipment[6]=774;e.tick(103,p,True)
  self.assertEqual(e.confirmed,1);self.assertEqual(w.own.equipment[9],774)
 def test_timeout_keeps_items_and_defers_retry(self):
  w,c,e,p=self.make();e.offhand_tick(100,p,True);before=(dict(w.bag),dict(w.own.equipment))
  self.assertFalse(e.offhand_tick(121,p,True));self.assertEqual((w.bag,w.own.equipment),before);self.assertIsNone(e.offhand_op)
 def test_full_bag_never_unfixes_or_drops_a_sword(self):
  w,c,e,p=self.make();w.bag_capacity=len(w.bag);self.assertFalse(e.offhand_tick(100,p,True));p.emit.assert_not_called()
 def test_other_classes_and_two_handed_weapon_not_changed(self):
  w,c,e,p=self.make();w.own.values[4]=8;self.assertIsNone(c.offhand_upgrade(w.own,774,10))
  w.own.values[4]=9;self.assertIsNone(c.offhand_upgrade(w.own,770,10))
 def test_changed_primary_aborts_before_using_second_sword(self):
  w,c,e,p=self.make();e.offhand_tick(100,p,True);w.own.equipment.pop(6);w.bag[0]=fixtures.item(1);w.own.equipment[9]=2;p.emit.reset_mock()
  self.assertFalse(e.offhand_tick(101,p,True));p.emit.assert_not_called()

class Armour125(unittest.TestCase):
 def test_verified_glove_offer_enters_goals_even_when_old_goal_list_omitted_it(self):
  from test_alpha118 import Gear118Tests
  w,t=Gear118Tests().make();t.life.services={'shops':{'garner':[{'offers':[30]}]}}
  t.gear.gear={30:{'links':[3],'level':55}};t.life.prices[30]=200000
  self.assertEqual(t.equipment_goal(),30)

if __name__=='__main__':unittest.main()

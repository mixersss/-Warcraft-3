"""A sword already in the right hand does not complete the left-hand goal."""
import copy,dataclasses,random,struct,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from equipment import Equipment,ItemCatalog
from life import LifeItems
from town import Town
from inventory import BagItem
from progression_funding import ProgressionFunding
import test_development
import test_alpha125
import test_travel58
import test_mechanics
ROOT=Path(__file__).resolve().parents[1]
def item(i):return BagItem(i,1,10000,10000,0,0,0,True)

class Swords132Tests(unittest.TestCase):
 def make(self,twohand=False):
  w=test_development.scene();w.own.model=1;w.own.build_id='crusader_speed'
  w.own.values.update({0:49,4:9,8:1000000});w.bag_ready=True;w.bag_capacity=48;w.bag={}
  w.own.equipment={9:14,6:9999} if twohand else {9:774,6:22}
  w.own.equipment_details={k:dataclasses.asdict(item(i)) for k,i in w.own.equipment.items() if i!=9999}
  c=ItemCatalog(ROOT/'assets/items.json');life=LifeItems(ROOT/'assets')
  life.owner_shops={'catalog_revision':60};life.equipment_goals={'items':{'774':{'level':45}}};life.prices=dict(life.prices,**{'774':200000})
  life.prices[774]=200000
  shop={'key':'test-sword','name':'sword seller','position':w.own.position,'offers':[774]}
  life.services=copy.deepcopy(life.services);life.services['shops']={'garner':[shop]}
  t=Town(w,life,c,None,random.Random(1),w.own.position);t.development.goal={'item':774,'kind':'gear'}
  return w,c,t
 def test_primary_copy_does_not_finish_the_second_sword_goal(self):
  w,c,t=self.make();t.development.tick(200,SimpleNamespace(last_progress_at=0))
  self.assertEqual(t.development.item(),774);self.assertEqual(t.development.completed,0)
 def test_two_native_good_hands_finish_the_goal(self):
  w,c,t=self.make();w.own.equipment[6]=774;w.own.equipment_details[6]=dataclasses.asdict(item(774))
  t.development.tick(200,SimpleNamespace(last_progress_at=0))
  self.assertIsNone(t.development.goal);self.assertEqual(t.development.completed,1)
 def test_local_purchase_can_buy_identical_primary_for_the_left_hand(self):
  w,c,t=self.make();t.critical_items=lambda map_name=None:[774];t.combat_items=set();t.healing_supply_goal=lambda:None
  t.development.goal=None;t.hunting_debt=False;t.progression_visit=False;t.emergency_ticket=None
  w.bag[0]=BagItem(1847,10,0,0,0,0,0,True)
  self.assertEqual(t.choose_want(),(774,1))
 def test_twohand_pair_is_priced_and_purchased_as_two_copies(self):
  w,c,t=self.make(True);self.assertIsNone(c.upgrade(w.own,774,10))
  self.assertGreater(c.pair_purchase_gain(w.own,774),0)
  self.assertEqual(t.equipment_goal(),774);self.assertEqual(t.gear_stock_target(774),2)
  self.assertEqual(t.development.funding_target(),405000)
 def test_pair_purchase_requests_two_and_waits_for_native_bag_and_gold(self):
  from test_life import shop_packet
  w,c,t=self.make(True);w.bag={0:BagItem(1847,10,0,0,0,0,0,True),1:item(4602)}
  shop=t.life.services['shops']['garner'][0]
  t.combat_items=set();t.emergency_ticket=None;t.critical_items=lambda map_name=None:[774]
  t.combat_supply_required=lambda:False;t.healing_supply_goal=lambda:None
  t.npcs=SimpleNamespace(shops=lambda mp:[shop] if mp=='garner' else [])
  plan=t.plan_supplies(100,SimpleNamespace());self.assertEqual(plan['quantity'],2)
  t.wanted=(774,2);t.target_shop=shop;t.context=(77,'shop',110);send=Mock()
  t.observe(805,shop_packet(77,774),101,send)
  self.assertEqual(send.call_args.args[0],308);self.assertEqual(send.call_args.args[1][-1],2)
  self.assertEqual(w.own.values[8],1000000);self.assertEqual(t.confirmed,0)
  w.bag[5]=item(774);w.bag[6]=item(774);w.own.values[8]=600000
  t.tick(102,SimpleNamespace(),True);self.assertEqual(t.confirmed,1)
  self.assertEqual(w.own.equipment[9],14);self.assertTrue(t.development.owned())
 def test_one_owned_copy_does_not_end_saving_for_the_pair(self):
  w,c,t=self.make(True);w.bag[0]=item(774)
  self.assertFalse(t.development.owned());self.assertEqual(t.development.item(),774)
  self.assertEqual(t.development.funding_target(),205000);self.assertEqual(t.equipment_goal(),774)
 def test_two_owned_copies_stop_further_purchases_but_require_native_equip(self):
  w,c,t=self.make(True);w.bag={0:item(774),1:item(774)}
  self.assertTrue(t.development.owned());self.assertIsNone(t.development.item())
  t.development.tick(200,SimpleNamespace(last_progress_at=0));self.assertEqual(t.development.completed,0)
 def test_no_half_pair_equipped_before_both_items_exist(self):
  w,c,t=self.make(True);w.bag={0:item(774)};e=Equipment(w,c,Mock());e.progression_first=True
  p=SimpleNamespace(sequence=1,emit=Mock(),local_combat_ready=lambda now:True,pending_action=None)
  self.assertFalse(e.tick(100,p,True));p.emit.assert_not_called();self.assertEqual(w.own.equipment[9],14)
 def test_two_native_equip_confirmations_complete_pair_after_city_purchase(self):
  w,c,t=self.make(True);w.bag={0:item(774),1:item(774)};e=Equipment(w,c,Mock());e.progression_first=True
  p=SimpleNamespace(sequence=1,emit=Mock(),local_combat_ready=lambda now:False,pending_action=None)
  self.assertTrue(e.tick(100,p,True));self.assertEqual(w.own.equipment[9],14)
  slot=e.pending_bag[0];w.bag[slot]=item(14);w.own.equipment={9:774};w.own.equipment_details={9:dataclasses.asdict(item(774))}
  e.tick(101,p,True);self.assertEqual(e.confirmed,1);p.local_combat_ready=lambda now:True
  self.assertTrue(e.tick(102.1,p,True));self.assertEqual(e.pending[1],[6])
  slot=e.pending_bag[0];w.bag.pop(slot);w.own.equipment[6]=774;w.own.equipment_details[6]=dataclasses.asdict(item(774))
  e.tick(103,p,True);self.assertEqual(e.confirmed,2)
  t.development.tick(104,SimpleNamespace(last_progress_at=0));self.assertEqual(t.development.completed,1)
 def test_active_fight_does_not_start_a_pair_change(self):
  w,c,t=self.make(True);w.bag={0:item(774),1:item(774)};e=Equipment(w,c,Mock())
  p=SimpleNamespace(sequence=1,emit=Mock());self.assertFalse(e.tick(100,p,False));p.emit.assert_not_called()
 def test_other_classes_and_unaffordable_pairs_are_not_forced(self):
  w,c,t=self.make(True);w.own.values[8]=250000;self.assertIsNone(t.crusader_sword_goal())
  for job in (1,8,12,13,16):w.own.values[4]=job;self.assertIsNone(c.pair_purchase_gain(w.own,774))
 def test_late_native_unfix_ack_is_checked_before_discarding_the_operation(self):
  w,c,e,p=test_alpha125.Offhand125().make();e.offhand_tick(100,p,True)
  w.own.equipment.pop(6);w.bag[0]=test_mechanics.item(1)
  self.assertTrue(e.offhand_tick(121,p,True));self.assertEqual(e.pending[1],[6])
 def test_unacknowledged_offhand_operation_still_times_out(self):
  w,c,e,p=test_alpha125.Offhand125().make();e.offhand_tick(100,p,True)
  self.assertFalse(e.offhand_tick(121,p,True));self.assertIsNone(e.offhand_op)

class Ticket132Tests(unittest.TestCase):
 def make(self,owned=False):
  w,t,p=test_travel58.Travel58Tests().make();w.own.values[8]=1000000
  t.plan=dict(test_travel58.Travel58Tests().plan(w,'ticket'),item_id=3057);t.target_started=100
  if owned:w.bag[4]=test_mechanics.item(3057)
  return w,t,p
 def test_long_real_ticket_purchase_does_not_consume_the_use_window(self):
  w,t,p=self.make();self.assertFalse(t.tick(100,p,True));self.assertIsNotNone(t.purchase_clock)
  w.bag[4]=test_mechanics.item(3057);self.assertTrue(t.tick(230,p,True))
  self.assertIsNotNone(t.pending);self.assertEqual(t.target_started,230);self.assertEqual(p.emit.call_count,1)
 def test_new_prepare_window_is_not_reset_every_turn(self):
  w,t,p=self.make();t.tick(100,p,True);w.bag[4]=test_mechanics.item(3057);t.tick(230,p,True)
  self.assertTrue(t.tick(240,p,True));self.assertEqual(t.target_started,230)
  self.assertFalse(t.tick(251,p,True));self.assertEqual(t.timeouts,1);self.assertEqual(p.emit.call_count,1)
 def test_missing_ticket_purchase_still_has_a_finite_deadline(self):
  w,t,p=self.make();t.tick(100,p,True);self.assertFalse(t.tick(401,p,True));self.assertIsNone(t.plan)
 def test_no_purchase_transition_does_not_refresh_an_old_owned_ticket_plan(self):
  w,t,p=self.make(True);self.assertFalse(t.tick(230,p,True));self.assertIsNone(t.plan);p.emit.assert_not_called()

if __name__=='__main__':unittest.main()

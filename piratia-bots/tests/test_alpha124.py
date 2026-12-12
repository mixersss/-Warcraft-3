"""Keep committed hunting productive without blocking native essential supplies."""
import copy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from hunter import NORMAL_ATTACKS
from route_search import RoutePending
from navigation import Navigation
import test_alpha43
import test_coordination
import test_travel58


class Camp124Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def make(self):
  w,t,_=test_alpha43.ShoppingTests().make(job=1,body=1)
  _,p=test_coordination.CohortCombatTests().policy(monsters=0)
  w.own.values.update({0:48,1:1000,31:1000,8:4500000})
  w.default_skill=next(iter(NORMAL_ATTACKS))
  t.life=copy.copy(t.life);t.life.prices=dict(t.life.prices)
  t.life.prices[767]=50000;t.development.goal={'item':767,'kind':'gear'}
  for name in ('nearby_fairy_fruit','nearby_xp_boost','nearby_maintenance'):
   setattr(t,name,lambda *args:None)
  t.nearby_supplier=lambda *args:False
  p.world=w;p.fast_progression=True;p.clock=200
  p.activity=SimpleNamespace(hunting=lambda now:True)
  p.local_combat_ready=lambda now:False
  p.search_goal=(190000,280000);p.search_deadline=600
  return w,t,p
 def test_distant_funded_gear_does_not_interrupt_committed_camp_walk(self):
  w,t,p=self.make();before=(p.search_goal,w.own.position,w.own.values[8],dict(w.bag))
  callback=Mock(return_value=True)
  self.assertFalse(p.task('town',t,callback,200));callback.assert_not_called()
  self.assertEqual(p.camp_errands_deferred,1)
  self.assertEqual((p.search_goal,w.own.position,w.own.values[8],w.bag),before)
  self.assertEqual(t.development.item(),767)
 def test_recent_earned_xp_protects_real_camp_without_a_walk_goal(self):
  w,t,p=self.make();p.search_goal=None
  p.learning.session_gain=100;p.learning.last_progress_at=199
  callback=Mock(return_value=True)
  self.assertFalse(p.task('town',t,callback,200));callback.assert_not_called()
 def test_expired_unproductive_route_releases_paid_development(self):
  w,t,p=self.make();p.search_deadline=199;p.learning.last_progress_at=0
  callback=Mock(return_value=True)
  self.assertTrue(p.task('town',t,callback,200));callback.assert_called_once()
  self.assertFalse(t.hunt_local_only)
 def test_nearby_funded_gear_allowed_without_opening_distant_shop_selection(self):
  w,t,p=self.make();t.nearby_supplier=lambda policy,item,now:item==767
  seen=[]
  self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
  self.assertEqual(seen,[True]);self.assertFalse(t.hunt_local_only)
 def test_native_payment_or_dialogue_is_finished_even_during_committed_walk(self):
  for field in ('context','pending'):
   with self.subTest(field=field):
    w,t,p=self.make();setattr(t,field,('native-in-flight',))
    seen=[]
    self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
    self.assertEqual(seen,[False]);self.assertIsNotNone(getattr(t,field))
 def test_broken_attack_allows_essential_supplier_trip(self):
  w,t,p=self.make();t.combat_supply_required=lambda:True
  seen=[]
  self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
  self.assertEqual(seen,[False])
 def test_without_usable_attack_the_camp_does_not_hold_gear_purchase(self):
  w,t,p=self.make();w.default_skill=0;p.combat_skills=None
  callback=Mock(return_value=True)
  self.assertTrue(p.task('town',t,callback,200));callback.assert_called_once()
 def test_known_damage_spell_can_protect_camp_without_normal_attack(self):
  w,t,p=self.make();w.default_skill=0;p.combat_skills=SimpleNamespace(select=lambda *a,**kw:214)
  callback=Mock(return_value=True)
  self.assertFalse(p.task('town',t,callback,200));callback.assert_not_called()
 def test_full_bags_still_release_town_work(self):
  w,t,p=self.make();w.bag_capacity=len(w.bag)+4
  callback=Mock(return_value=True)
  self.assertTrue(p.task('town',t,callback,200));callback.assert_called_once()
 def test_local_fairy_food_refill_retains_local_only_selection(self):
  w,t,p=self.make();t.nearby_maintenance=lambda *args:(2312,6)
  seen=[]
  self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
  self.assertEqual(seen,[True])
 def test_required_nearby_trip_ticket_stays_available(self):
  w,t,p=self.make();trip=SimpleNamespace(purchase_goals=lambda:[(3057,1,'real paid trip')],plan={'returning':False})
  t.hunt_travel=p.hunt_travel=trip;t.nearby_supplier=lambda policy,item,now:item==3057
  seen=[]
  self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
  self.assertEqual(seen,[True])
 def test_required_distant_journey_ticket_can_replace_old_walking_itinerary(self):
  w,t,p=self.make();trip=SimpleNamespace(purchase_goals=lambda:[(3057,1,'real paid trip')],plan={'returning':False})
  t.hunt_travel=p.hunt_travel=trip
  seen=[]
  self.assertTrue(p.task('town',t,lambda:seen.append(t.hunt_local_only) or True,200))
  self.assertEqual(seen,[False])
 def test_local_only_scope_is_restored_after_cooperative_route_yield(self):
  w,t,p=self.make();t.nearby_supplier=lambda *args:True
  def callback():
   self.assertTrue(t.hunt_local_only);raise RoutePending()
  self.assertFalse(p.task('town',t,callback,200));self.assertFalse(t.hunt_local_only)
  self.assertEqual(p.background_task,'town')


class Supply124Tests(unittest.TestCase):
 def nav(self):
  nav=Navigation.__new__(Navigation);nav.origin=(0,0);nav.width=30;nav.height=10
  # A full water column separates two land components on the same map.
  nav.cells=bytes(0 if x==15 else 1 for y in range(10) for x in range(30))
  nav.land_labels=bytes(0 if x==15 else 1 if x<15 else 2 for y in range(10) for x in range(30))
  nav.land_label_width=1;nav.land_source_cells=nav.cells
  return nav
 def make(self):
  w,t,p=test_alpha43.ShoppingTests().make(job=1,body=1)
  w.own.values.update({0:48,1:1000,31:1000,8:500000});w.own.x=w.own.y=550
  t.life=copy.copy(t.life);t.life.prices=dict(t.life.prices);t.life.services=copy.deepcopy(t.life.services)
  t.life.prices.update({767:50000,4602:500})
  t.development.goal={'item':767,'kind':'gear'}
  t.emergency_ticket=4602;t.combat_items=set();t.critical_items=lambda map_name=None:[767,4602]
  t.combat_supply_required=lambda:False;t.healing_supply_goal=lambda:None
  t.gear=SimpleNamespace(upgrade=lambda *args:(1,None),types={},transition=lambda *args:None)
  shops=[{'key':'gear','name':'Gear','position':(650,550),'offers':[767]},
         {'key':'ticket','name':'Ticket','position':(650,550),'offers':[4602]}]
  t.npcs=SimpleNamespace(shops=lambda name:shops if name=='garner' else [])
  t.life.services['shops']={'garner':shops}
  p.position=lambda now:w.own.position;p.nav=self.nav();p.travel.portals=None
  return w,t,p,shops
 def test_funded_goal_beats_cheap_generic_return_ticket(self):
  w,t,p,shops=self.make();plan=t.plan_supplies(100,p)
  self.assertEqual(plan['item'],767)
 def test_explicit_journey_ticket_is_not_demoted_as_generic_spare(self):
  w,t,p,shops=self.make()
  t.hunt_travel=SimpleNamespace(plan={'kind':'ticket'},purchase_goals=lambda:[(4602,1,'required return')])
  self.assertEqual(t.plan_supplies(100,p)['item'],4602)
 def test_source_shop_on_other_land_is_excluded_before_path_search(self):
  w,t,p,shops=self.make();shops[0]['position']=(2450,550)
  plan=t.plan_supplies(100,p);self.assertEqual(plan['item'],4602)
  self.assertFalse(t.supplier_on_current_land(p,shops[0]['position'],100))
 def test_blocked_npc_center_accepts_verified_approach_on_our_land(self):
  w,t,p,shops=self.make();nav=p.nav;cells=bytearray(nav.cells);cells[5*30+6]=0;nav.cells=bytes(cells);nav.land_source_cells=nav.cells
  labels=bytearray(nav.land_labels);labels[5*30+6]=0;nav.land_labels=bytes(labels)
  self.assertTrue(t.supplier_on_current_land(p,(650,550),100))
  self.assertEqual(t.plan_supplies(100,p)['item'],767)
 def test_unknown_own_land_does_not_authorize_an_overwater_shop_walk(self):
  w,t,p,shops=self.make();w.own.x=1550
  self.assertFalse(t.supplier_on_current_land(p,(650,550),100))
  self.assertIsNone(t.plan_supplies(100,p))
 def test_remote_city_portal_on_other_land_is_not_a_usable_approach(self):
  w,t,p,shops=self.make();t.npcs.shops=lambda name:shops if name=='magicsea' else []
  p.travel.portals={'nodes':[{'map':'garner','position':(2450,550),'routes':[{'map':'magicsea','fare':500,'free_through_level':9,'arrival_cm':(550,550)}]}]}
  self.assertIsNone(t.plan_supplies(100,p))
 def test_local_errand_cannot_select_a_different_distant_development_shop(self):
  w,t,p,shops=self.make();p.nav=SimpleNamespace() # this check is distance, not land
  shops[0]['position']=(10000,550);t.hunt_local_only=True
  self.assertEqual(t.plan_supplies(100,p)['item'],4602)
 def test_urgent_healing_is_above_funded_gear(self):
  w,t,p,shops=self.make();w.own.values[1]=100;t.healing_supply_goal=lambda:(1847,6)
  t.critical_items=lambda map_name=None:[767,4602,1847];shops[1]['offers']=[1847]
  self.assertEqual(t.plan_supplies(100,p)['item'],1847)
 def test_unpaid_distant_plan_is_released_without_erasing_funded_goal(self):
  w,t,p,shops=self.make();t.hunt_local_only=True
  shops[0]['position']=(10000,550)
  t.supply_plan={'shop':shops[0],'map':'garner','item':767,'started':100}
  t.wanted=(767,1);t.next_shop=0
  t.nearby_maintenance=lambda *args:None;t.nearby_fairy_fruit=lambda *args:None;t.nearby_xp_boost=lambda *args:None
  self.assertFalse(t.tick(101,p,True))
  self.assertIsNone(t.supply_plan);self.assertEqual(t.development.item(),767)
  self.assertFalse(t.failed_suppliers)
 def test_fallback_supplier_scan_obeys_same_land(self):
  w,t,p,shops=self.make();t.npcs=None;t.choose_want=lambda:(767,1)
  t.nearby_maintenance=lambda *args:None;t.nearby_fairy_fruit=lambda *args:None;t.nearby_xp_boost=lambda *args:None
  shops[0]['position']=(2450,550);p.move_to=Mock(return_value=True)
  self.assertFalse(t.tick(100,p,True));p.move_to.assert_not_called()


class Return124Tests(unittest.TestCase):
 def make(self):
  w,c,p=test_travel58.Travel58Tests().make();del c.needs_town
  w.bag_capacity=48;p.hunt_before_errands=lambda now:True
  shop={'position':(10000,10000),'offers':[2312,1847]}
  c.life=SimpleNamespace(services={'shops':{'garner':[shop]}},prices={})
  p.town=SimpleNamespace(supply_plan=None,healing_supply_goal=lambda:None,
                        supplier_on_current_land=lambda *args:False)
  return w,c,p
 def test_starving_fairy_without_land_supplier_requests_real_town_return(self):
  w,c,p=self.make();p.petcare=SimpleNamespace(needs_food_visit=lambda:True)
  self.assertTrue(c.needs_town(p,100))
 def test_nearby_reachable_fairy_food_does_not_interrupt_island_camp(self):
  w,c,p=self.make();p.petcare=SimpleNamespace(needs_food_visit=lambda:True)
  p.town.supplier_on_current_land=lambda *args:True
  self.assertFalse(c.needs_town(p,100))
 def test_low_hp_without_reachable_food_requests_return_even_while_settling(self):
  w,c,p=self.make();w.own.values[1]=100;p.town.healing_supply_goal=lambda:(1847,6)
  self.assertTrue(c.needs_town(p,100))
 def test_healthy_supply_stock_desire_does_not_force_an_island_return(self):
  w,c,p=self.make();p.town.healing_supply_goal=lambda:(1847,6)
  self.assertFalse(c.needs_town(p,100))
 def test_mana_recovery_without_local_food_requests_native_return_plan(self):
  w,c,p=self.make();p.mana_resting=True;p.town.healing_supply_goal=lambda:(1847,6)
  self.assertTrue(c.needs_town(p,100))


if __name__=='__main__':unittest.main()

"""Fleet hot-path work and truthful recovery; native rewards remain authoritative."""
import concurrent.futures
import copy
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from decision_timing import DecisionTiming
from equipment import loadout_signature
from hunt_observations import HuntObservations
from market_prices import MarketPrices
from navigation import Navigation
from regions import Regions
import test_alpha43
import test_alpha97
import test_coordination
from test_mechanics import item

ROOT=Path(__file__).resolve().parents[1]

class Gear118Tests(unittest.TestCase):
 def make(self):
  w,t,p=test_alpha43.ShoppingTests().make(job=1,body=1)
  w.own.values.update({0:55,8:900000});w.own.equipment={};w.own.equipment_details={}
  t.life=copy.copy(t.life);t.life.owner_shops={'catalog_revision':60}
  t.life.equipment_goals={'items':{'10':{'level':35},'20':{'level':55}}};t.life.prices={10:50000,20:450000}
  t.gear=SimpleNamespace(compatible=Mock(return_value=True),upgrade=Mock(return_value=(1,)))
  return w,t
 def test_six_hundred_unchanged_queries_score_catalog_once(self):
  w,t=self.make()
  self.assertEqual({t.equipment_goal() for _ in range(600)},{20})
  self.assertEqual(t.gear.upgrade.call_count,2);self.assertEqual(t.equipment_goal_scans,1)
  self.assertEqual(t.equipment_goal_cache_hits,599)
 def test_native_gold_changes_re_rank_without_rescoring_loadout(self):
  w,t=self.make();self.assertEqual(t.equipment_goal(),20)
  w.own.values[8]=60000;self.assertEqual(t.equipment_goal(),10)
  w.own.values[8]=1000;self.assertEqual(t.equipment_goal(),20)
  self.assertEqual(t.gear.upgrade.call_count,2)
 def test_real_bag_owned_goal_is_never_repurchased(self):
  w,t=self.make();t.equipment_goal();w.bag[5]=item(20)
  self.assertEqual(t.equipment_goal(),10);self.assertEqual(t.equipment_goal_scans,2)
 def test_level_profession_and_equipment_changes_invalidate(self):
  for change in (lambda w:w.own.values.update({0:56}),lambda w:w.own.values.update({4:9}),
                 lambda w:w.own.equipment.update({9:1}),lambda w:setattr(w.own,'build_id','crusader_speed')):
   w,t=self.make();t.equipment_goal();change(w);t.equipment_goal();self.assertEqual(t.equipment_goal_scans,2)
 def test_instance_forge_and_durability_changes_invalidate(self):
  for key,val in [('parameters',(3120000000,0)),('valid',False),('endurance',0),('instance_attributes',((26,50),))]:
   w,t=self.make();w.own.equipment_details={9:{'identity':1,'parameters':(0,0),'valid':True,'endurance':100}}
   t.equipment_goal();w.own.equipment_details[9][key]=val;t.equipment_goal()
   self.assertEqual(t.equipment_goal_scans,2)
 def test_hp_sp_or_xp_ticks_do_not_rescore_static_gear(self):
  w,t=self.make();t.equipment_goal();w.own.values.update({1:23,2:7,15:100000})
  t.equipment_goal();self.assertEqual(t.equipment_goal_scans,1)
 def test_catalog_replacement_invalidates(self):
  w,t=self.make();t.equipment_goal();t.life.prices=dict(t.life.prices);t.life.prices[20]=950000
  self.assertEqual(t.equipment_goal(),10);self.assertEqual(t.equipment_goal_scans,2)
 def test_full_bag_rechecks_native_unequip_space(self):
  w,t=self.make();t.equipment_goal();w.bag_capacity=len(w.bag)
  t.equipment_goal();self.assertEqual(t.equipment_goal_scans,2)

class City118Tests(unittest.TestCase):
 def make(self):return test_alpha43.ShoppingTests().make(job=1,body=1)
 def test_failed_fallback_supplier_and_source_supplier_share_backoff(self):
  w,t,p=self.make();shop=t.life.services['shops'][w.map][0]
  self.assertNotIn('key',shop);t.target_shop=shop;t.finish(100,180)
  source=dict(shop,key='source:other',map=w.map)
  self.assertEqual(t.supplier_key(source),t.supplier_key(shop))
  self.assertEqual(t.failed_suppliers[t.supplier_key(source)],400)
 def test_next_fallback_does_not_walk_back_to_failed_seller(self):
  w,t,p=self.make();shop={'name':'test','position':w.own.position,'offers':[1847]}
  t.life=copy.copy(t.life);t.life.services=copy.deepcopy(t.life.services);t.life.services['shops'][w.map]=[shop]
  t.target_shop=shop;t.finish(100,180);t.next_shop=0;t.next_supply_check=10000
  t.local_fruit_item=t.local_boost_item=None;t.critical_items()
  t.choose_want=lambda:(1847,1);t.optional_allowed=lambda now:True
  p.move_to=Mock(return_value=True)
  self.assertFalse(t.tick(300,p,True));p.move_to.assert_not_called();self.assertIsNone(t.wanted)
 def test_active_progression_needs_one_return_ticket(self):
  w,t,p=self.make();w.own.values[0]=45;w.bag[3]=item(4602);t.progression_visit=True
  t.critical_items();self.assertIsNone(t.emergency_ticket);self.assertEqual(t.emergency_ticket_quantity,0)
 def test_missing_first_return_ticket_is_still_required(self):
  w,t,p=self.make();w.own.values[0]=45;t.progression_visit=True;t.critical_items()
  self.assertEqual(t.emergency_ticket,4602);self.assertEqual(t.emergency_ticket_quantity,1)

class Shared118Tests(unittest.TestCase):
 def test_guide_and_periodic_save_do_not_wait_for_busy_price_writer(self):
  with tempfile.TemporaryDirectory() as d:
   p=MarketPrices(Path(d)/'prices.json');p.rows={'860':{'guide':80000,'observations':1}};p.dirty=True
   p.lock.acquire();pool=concurrent.futures.ThreadPoolExecutor(1)
   try:
    def work():
     result=[p.guide(860,70000) for _ in range(600)];p.save();return result
    self.assertEqual(set(pool.submit(work).result(timeout=2)),{80000});self.assertTrue(p.dirty)
   finally:p.lock.release();pool.shutdown(wait=True)
 def test_deferred_price_save_keeps_confirmed_values_and_retries(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'p.json';p=MarketPrices(path);p.confirmed(860,100000,100000);p.save(force=True)
   self.assertEqual(MarketPrices(path).guide(860,100000),100000)
 def test_busy_observation_save_retains_dirty_evidence(self):
  with tempfile.TemporaryDirectory() as d:
   o=HuntObservations(Path(d)/'hunt.json');o.record('garner',103,(1000,1000),1)
   o.lock.acquire();pool=concurrent.futures.ThreadPoolExecutor(1)
   try:pool.submit(o.save,100).result(timeout=2);self.assertTrue(o.dirty)
   finally:o.lock.release();pool.shutdown(wait=True)
   o.save(101);self.assertFalse(o.dirty);self.assertTrue(o.path.exists())

class Transit118Tests(unittest.TestCase):
 def nav(self):
  n=Navigation.__new__(Navigation);n.origin=(0,0);n.width=250;n.height=20;n.cells=bytes([1])*5000
  return n
 def policy(self):
  test_coordination.CohortCombatTests.setUpClass();w,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.nav=self.nav();p.target=None;p.fast_progression=True;p.resting=False
  return w,p
 def test_strategic_prefix_continues_longer_but_stays_checked(self):
  w,p=self.policy();p.search_goal=(20050,50);route=p.walk_segment((50,50),p.search_goal)
  length=sum(math.dist(a,b) for a,b in zip(route,route[1:]));self.assertGreater(length,2400);self.assertLessEqual(length,9601)
  self.assertTrue(all(p.nav.line_clear(a,b) for a,b in zip(route,route[1:])))
 def test_city_approach_combat_and_recovery_keep_short_prefixes(self):
  w,p=self.policy()
  for target,resting,goal in [(1,False,(20050,50)),(None,True,(20050,50)),(None,False,(19050,50))]:
   p.search_goal=(20050,50);p.target=target;p.resting=resting;route=p.walk_segment((50,50),goal)
   self.assertLessEqual(sum(math.dist(a,b) for a,b in zip(route,route[1:])),2401)
 def test_long_strategic_route_never_cuts_a_wall(self):
  w,p=self.policy();cells=bytearray(p.nav.cells)
  for y in range(15):cells[y*250+40]=0
  p.nav.cells=bytes(cells);p.search_goal=(20050,50)
  route=p.walk_segment((50,50),p.search_goal)
  self.assertGreaterEqual(len(route),2);self.assertTrue(all(p.nav.line_clear(a,b) for a,b in zip(route,route[1:])))
 def test_timeout_alone_does_not_mark_a_passable_cell_as_obstacle(self):
  w,p=self.policy();w.own.x=w.own.y=50;p.move_to=Mock(return_value=True);p.avoid_rejected_step=Mock()
  p.recover_path(100);p.avoid_rejected_step.assert_not_called();self.assertTrue(p.nav.free((0,0)))
 def test_decision_phase_records_actual_wall_and_cpu_separately(self):
  t=DecisionTiming()
  with patch('decision_timing.time.monotonic',side_effect=[100,130,131]),patch('decision_timing.time.thread_time',side_effect=[1,1.1,1.2]):
   t.mark('gear');t.mark('walk');t.mark(None)
  self.assertEqual(t.summary()['gear']['wall_seconds'],30);self.assertAlmostEqual(t.summary()['gear']['cpu_seconds'],.1)
  self.assertIsNone(t.current)
 def test_verified_arrivals_precomputed_without_sending_or_changing_geometry(self):
  r=Regions(ROOT/'assets',600);r.full_regions=True
  result=r.warm_navigation();self.assertGreater(result['strategic_arrivals_prepared'],50)
  before=r._source_arrival_camps.cache_info();ticket=r.hunting_travel_data['tickets'][0]
  r.hunting_extended_arrival_camps(ticket['map'],tuple(ticket['points'][0]))
  after=r._source_arrival_camps.cache_info();self.assertEqual(before.misses,after.misses)
  self.assertGreater(after.hits,before.hits);self.assertFalse(result['world_position_changed'])

if __name__=='__main__':unittest.main()

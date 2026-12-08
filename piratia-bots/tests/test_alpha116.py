"""Nonblocking help, real positive-XP budgets, qualified islands and paid development."""
import concurrent.futures
import copy
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from cooperation import HelpDirectory,Cooperation
from service_budget import ServiceBudget
from progression_funding import ProgressionFunding
from spawn_sources import map_initializer_spawns,compile_spawns
from mob_knowledge import MobKnowledge
from regions import Regions
from life import LifeItems
from farm_plan import HuntLearning
import test_coordination
import test_mechanics
import test_alpha43
import test_pet_economy
import test_alpha21

ROOT=Path(__file__).resolve().parents[1]

class Help116Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def test_entire_tick_never_waits_on_held_directory_lock(self):
  directory=HelpDirectory();w,p=test_coordination.CohortCombatTests().policy(monsters=0)
  social=SimpleNamespace(name='test-help116');c=Cooperation(w,p,social,None,directory)
  directory.lock.acquire()
  pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
  try:
   pool.submit(c.tick,100).result(timeout=1)
   self.assertEqual(len(directory.pending),1)
  finally:directory.lock.release();pool.shutdown(wait=True)
  self.assertIn(social.name,directory.peers(101))
 def test_600_latest_rows_are_retained_under_contention(self):
  d=HelpDirectory();d.lock.acquire()
  try:
   for _ in range(3):
    for i in range(600):d.register(str(i),{'identity':i,'until':200})
   self.assertEqual(len(d.pending),600)
  finally:d.lock.release()
  self.assertEqual(len(d.peers(100)),600);self.assertFalse(d.pending)
 def test_expired_cached_presence_is_not_a_valid_helper(self):
  d=HelpDirectory();d.register('a',{'identity':1,'until':101});d.peers(100)
  d.lock.acquire()
  try:self.assertEqual(d.peers(102),{})
  finally:d.lock.release()
 def test_pending_remove_or_identity_change_hides_stale_cached_row(self):
  for replacement in (None,{'identity':2,'until':200}):
   d=HelpDirectory();d.register('a',{'identity':1,'until':200});d.peers(100);d.lock.acquire()
   try:
    if replacement is None:d.remove('a')
    else:d.register('a',replacement)
    self.assertNotIn('a',d.peers(101))
   finally:d.lock.release()
   rows=d.peers(102)
   self.assertEqual(rows.get('a'),replacement)
 def test_callers_cannot_mutate_directory_rows(self):
  d=HelpDirectory();d.register('a',{'identity':1,'until':200})
  d.peers(100)['a']['identity']=999
  self.assertEqual(d.peers(100)['a']['identity'],1)

class Budget116Tests(unittest.TestCase):
 def test_positive_xp_after_death_unlocks_without_repaying_old_xp(self):
  a=SimpleNamespace(values={0:50,15:10000});b=ServiceBudget();b.defer(0,a)
  a.values[15]=1000;b.observe(a);self.assertFalse(b.allowed(121,a))
  a.values[15]=1100;self.assertTrue(b.allowed(122,a))
 def test_new_positive_xp_still_respects_minimum_visit_backoff(self):
  a=SimpleNamespace(values={0:50,15:10000});b=ServiceBudget();b.defer(0,a)
  a.values[15]+=1;self.assertFalse(b.allowed(119,a));self.assertTrue(b.allowed(120,a))
 def test_native_gain_counter_detects_loss_and_gain_inside_one_drained_burst(self):
  a=SimpleNamespace(values={0:50,15:10000});b=ServiceBudget();b.observe(a,0);b.defer(0,a)
  a.values[15]=1100;b.observe(a,100)
  self.assertTrue(b.allowed(121,a))
 def test_time_and_spending_are_not_progress(self):
  a=SimpleNamespace(values={0:50,15:10000,8:1000});b=ServiceBudget();b.defer(0,a)
  a.values[8]=0;self.assertFalse(b.allowed(9999,a))

class Initializer116Tests(unittest.TestCase):
 def write(self,root,text):
  p=root/'garner';p.mkdir();(p/'garnermonster_conf.lua').write_text(text)
 def test_literal_weather_map_and_boss_assignment_are_read_without_execution(self):
  with tempfile.TemporaryDirectory() as temp:
   r=Path(temp);self.write(r,'SetCurMap("garner")\nAddWeatherRegion(9,8,40,1,2,80,80)\nAZRAEL[5] = CreateCha(505,326000,328000,145,30)\n')
   self.assertEqual(map_initializer_spawns(r,{'garner':{}}),{('garner',505,326000,328000,326000,328000,1,30)})
 def test_whole_file_rejected_on_condition_function_include_or_wrong_map(self):
  for extra in ('if open then\nend','function spawn()\nend','dofile("unexpected.lua")','SetCurMap("darkblue")'):
   with self.subTest(extra=extra),tempfile.TemporaryDirectory() as temp:
    r=Path(temp);self.write(r,'CreateCha(505,326000,328000,145,30)\n'+extra+'\n')
    self.assertFalse(map_initializer_spawns(r,{'garner':{}}))
 def test_comments_are_not_spawns_and_coordinates_are_validated(self):
  with tempfile.TemporaryDirectory() as temp:
   r=Path(temp);self.write(r,'-- CreateCha(505,1,2,0,30)\nCreateCha(505,500000,2,0,30)\n')
   self.assertFalse(map_initializer_spawns(r,{'garner':{}}))
 def test_local_scan_can_revoke_bundled_initializer_qualification(self):
  with tempfile.TemporaryDirectory() as temp:
   r=Path(temp);mob={'territory':0,'level':51,'locations':[{'map':'garner','rectangle_cm':[[10,20],[10,20]],'conditions_not_evaluated':True}]}
   (r/'world-mobs.json').write_text(json.dumps({'monsters':{'505':mob}}))
   (r/'startup-spawns.json').write_text(json.dumps({'version':1,'maps':{'garner':[[505,10,20,10,20,1,30,'initializer']]}}))
   local=r/'current.json';local.write_text(json.dumps({'version':1,'initializer_scan_version':1,'maps':{}}))
   self.assertFalse(MobKnowledge(r/'world-mobs.json').get(505)['locations'][0].get('conditions_not_evaluated'))
   self.assertTrue(MobKnowledge(r/'world-mobs.json',local).get(505)['locations'][0]['conditions_not_evaluated'])
 def test_import_contains_qualification_revision_and_source_kind(self):
  with tempfile.TemporaryDirectory() as temp:
   r=Path(temp);self.write(r,'CreateCha(505,326000,328000,145,30)\n')
   d=compile_spawns(r,ROOT/'assets');self.assertEqual(d['initializer_scan_version'],1)
   self.assertEqual(d['maps']['garner'][0][-1],'initializer')

class Islands116Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  original=LifeItems
  def life(assets):
   obj=original(assets);obj.owner_shops=dict(obj.owner_shops or {},catalog_revision=60);return obj
  with patch('life.LifeItems',side_effect=life):cls.regions=Regions(ROOT/'assets',600)
 def test_four_real_island_landings_have_source_backed_ground_camps(self):
  for name,arrival,model in [('garner',(326000,328000),505),('garner',(227300,112200),537),('garner',(359000,75500),504),('magicsea',(237600,72500),562)]:
   with self.subTest(model=model):
    sites=self.regions.hunting_extended_arrival_camps(name,arrival);self.assertIn(model,sites)
    for _,point in sites[model]:
     nav=self.regions.nav(name);self.assertTrue(nav.combat_allowed(point))
     self.assertEqual(nav.land_component(arrival),nav.land_component(point))
 def test_only_ground_species_are_candidates(self):
  r=self.regions;sites=r.hunting_extended_arrival_camps('garner',(326000,328000))
  self.assertTrue(sites);self.assertTrue(all(r.mob_knowledge.get(m)['territory']==0 for m in sites))
 def test_known_high_level_mirage_source_no_longer_hidden_by_unknown_condition(self):
  r=self.regions;r.get('shalan2');f=r.get('shalan2')['farms']['968']
  self.assertFalse(f['conditional_only']);self.assertTrue(f['points'])

class Funding116Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def make(self):
  w=test_mechanics.actor();w.own.values.update({0:55,7:0,8:200})
  town=SimpleNamespace(count=lambda i:sum(item.count for item in w.bag.values() if item.identity==i),
       gear=SimpleNamespace(upgrade=lambda *args:True),life=SimpleNamespace(prices={780:450000},books={}),role=None,equipment_goal=lambda:780)
  return w,town,ProgressionFunding(w,town),SimpleNamespace(last_progress_at=0)
 def test_stalled_actor_sets_real_income_goal_without_money_or_item_grants(self):
  w,t,d,l=self.make();before=(w.own.values[8],dict(w.bag));d.tick(181,l)
  self.assertEqual(d.goal,{'item':780,'kind':'gear'});self.assertEqual(d.funding_target(),455000)
  self.assertEqual((w.own.values[8],w.bag),before)
 def test_income_xp_does_not_forget_latched_purchase(self):
  w,t,d,l=self.make();d.tick(181,l);l.last_progress_at=200;t.equipment_goal=lambda:999
  d.tick(201,l);self.assertEqual(d.item(),780)
 def test_goal_survives_reload_without_private_account_data(self):
  with tempfile.TemporaryDirectory() as temp:
   w,t,d,l=self.make();path=Path(temp)/'goal.json';d.load(path);d.tick(181,l)
   from diagnostic_io import diagnostic_writer
   diagnostic_writer().flush()
   other=ProgressionFunding(w,t);other.load(path);self.assertEqual(other.goal,d.goal)
   self.assertEqual(set(json.loads(path.read_text())),{'version','item','kind'})
 def test_owned_gear_is_not_rebought_and_native_equip_completes_goal(self):
  w,t,d,l=self.make();d.tick(181,l);w.bag[5]=test_mechanics.item(780)
  self.assertIsNone(d.item());self.assertEqual(d.funding_target(),0);d.tick(182,l)
  self.assertIsNotNone(d.goal);w.own.equipment[2]=780;d.tick(183,l)
  self.assertIsNone(d.goal);self.assertEqual(d.completed,1)
 def test_productive_actor_does_not_start_new_city_detour(self):
  w,t,d,l=self.make();l.last_progress_at=100;d.tick(181,l);self.assertIsNone(d.goal)
 def test_development_goal_uses_full_affordable_price_with_paid_reserve(self):
  w,t,p=test_alpha43.ShoppingTests().make(job=1,body=1)
  w.own.values.update({0:55,8:505000});t.life=copy.copy(t.life);t.life.prices=dict(t.life.prices);t.life.prices[780]=450000
  t.development.goal={'item':780,'kind':'gear'};t.equipment_goal=lambda:None
  self.assertIn(780,t.required_purchases());self.assertIn(780,t.critical_items())
  self.assertGreaterEqual(t.spend_limit(780),450000)
 def test_full_growth_fruit_is_required_despite_optional_visit_debt(self):
  w,t,p=test_alpha43.ShoppingTests().make(job=1,body=1)
  t.petcare=SimpleNamespace(ripe_fruit=lambda:276,any_fairy=lambda:True,needs_food_visit=lambda:False,count=lambda i:10,food_stock_target=lambda:6,purchase_goals=lambda:[],savings=lambda:0)
  t.service_budget.defer(100,w.own);self.assertIn(276,t.required_purchases())
 def test_affordable_development_can_leave_hunting_debt_for_a_real_purchase(self):
  w,t,_=test_alpha43.ShoppingTests().make(job=9,body=1)
  w.own.values.update({0:55,8:505000});t.role={'first_job':1,'target_job':9}
  t.life=copy.copy(t.life);t.life.prices=dict(t.life.prices);t.life.prices[767]=450000
  t.development.goal={'item':767,'kind':'gear'};t.equipment_goal=lambda:None
  t.healing_supply_goal=lambda:None;w.bag[1]=test_mechanics.item(4602,2)
  t.service_budget.defer(100,w.own);t.hunting_debt=True
  self.assertEqual(t.choose_want(),(767,1));self.assertTrue(t.development_ready())
  _,p=test_coordination.CohortCombatTests().policy(monsters=0);p.world=w
  p.fast_progression=True;p.supply_funding_goal=455000;p.clock=200
  callback=Mock(return_value=True)
  self.assertTrue(p.task('town',t,callback,200));callback.assert_called_once()
 def test_development_purchase_requires_both_native_item_and_gold_change(self):
  w,t,_=test_alpha43.ShoppingTests().make(job=9,body=1)
  w.own.values.update({0:55,8:505000});t.development.goal={'item':767,'kind':'gear'}
  t.pending=(767,0,505000,220);w.bag[2]=test_mechanics.item(767)
  self.assertTrue(t.tick(200,SimpleNamespace(),False));self.assertEqual(t.confirmed,0)
  self.assertIsNotNone(t.pending);w.own.values[8]-=450000
  self.assertTrue(t.tick(201,SimpleNamespace(),False));self.assertEqual(t.confirmed,1)
  self.assertIsNone(t.pending);self.assertIsNotNone(t.development.goal)

class Safety116Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def test_marine_and_unknown_entities_are_not_ordinary_targets(self):
  w,p=test_coordination.CohortCombatTests().policy();target=w.entities[1000]
  p.mob_knowledge=SimpleNamespace(get=lambda m:{'territory':0});self.assertTrue(p.eligible(target,100,{75}))
  p.mob_knowledge=SimpleNamespace(get=lambda m:{'territory':1});self.assertFalse(p.eligible(target,100,{75}))
  p.mob_knowledge=SimpleNamespace(get=lambda m:None);self.assertFalse(p.eligible(target,100,{75}))
 def test_marine_attack_is_rejected_at_native_send_and_queued_flush(self):
  from hunter import normal_attack
  w,p=test_coordination.CohortCombatTests().policy();target=w.entities[1000]
  p.mob_knowledge=SimpleNamespace(get=lambda m:{'territory':1})
  body=normal_attack(w.own_id,p.sequence,1,w.default_skill,target.identity,target.handle,w.own.position)
  p.send_action(body);self.assertEqual(p.attacks,0);p.send.assert_not_called()
  p.pending_action=(body,100,101,w.stop_revision);p.flush_action(102)
  self.assertEqual(p.attacks,0);p.send.assert_not_called()
 def test_help_request_cannot_redirect_actor_to_marine_monster(self):
  w,p,s,person,c=test_alpha21.CooperativeTests().make()
  p.mob_knowledge=SimpleNamespace(get=lambda m:{'territory':1})
  self.assertTrue(c.hear(77,s.name+', помоги с мобом!',101))
  self.assertIsNone(p.helper.source);self.assertEqual(c.refusals,1)
 def test_obstacle_recovery_clears_prediction_and_marks_actual_failed_step(self):
  w,p=test_coordination.CohortCombatTests().policy(monsters=0)
  actual=w.own.position;w.motion[w.own_id]=([(200000,200000)],0,0)
  p.action_open=True;p.last_sent_kind=1;p.last_sent_sequence=1
  p.avoid_rejected_step=Mock();p.move_to=Mock(return_value=True)
  p.recover_path(100)
  self.assertNotIn(w.own_id,w.motion);self.assertEqual(w.own.position,actual)
  p.avoid_rejected_step.assert_called_once_with(actual,100);self.assertGreaterEqual(p.end_action_requests,1)
 def test_repeated_danger_extends_retry_but_does_not_forge_xp(self):
  w,p=test_coordination.CohortCombatTests().policy();target=w.entities[1000]
  l=HuntLearning('danger116');xp=w.own.values.get(15)
  l.begin(w,target,100);l.finish(w,101,'danger');self.assertEqual(l.danger_until[target.model],341)
  l.begin(w,target,400);l.finish(w,401,'danger');self.assertEqual(l.danger_until[target.model],1301)
  self.assertEqual(w.own.values.get(15),xp)

if __name__=='__main__':unittest.main()

"""Saved-registry fast paths and immediate native confirmations, without extra accounts."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

import roles,builds,registry_cache
from roles import RoleStore
from builds import BuildStore
from classic_wire import ProtocolError
from decision_wake import DecisionWake
from async_console import AsyncConsole
import test_alpha43
import test_coordination
import test_mechanics
import test_alpha102

class Registries117Tests(unittest.TestCase):
 def stores(self,root,count=1):
  names=['pilot'+str(i) for i in range(count)]
  role=root/'roles.json';build=root/'builds.json'
  role.write_text(json.dumps({n:{'body':1,'target_job':9} for n in names}))
  build.write_text(json.dumps({'version':1,'profiles':{hashlib.sha256(n.encode()).hexdigest():{'job':9,'build':'crusader_speed'} for n in names}}))
  return names,RoleStore(role),BuildStore(build)
 def test_all_600_saved_lookups_work_with_writer_and_generic_cache_locks_held(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp),600);r.snapshot();b.snapshot()
   before=(r.path.read_bytes(),b.path.read_bytes());locks=(roles.LOCK,builds.LOCK,registry_cache._lock)
   for lock in locks:lock.acquire()
   pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
   try:
    def lookup():return [(r.resolve(n,1,9)['target_job'],b.resolve(n,9)) for n in names]
    result=pool.submit(lookup).result(timeout=5)
   finally:
    for lock in reversed(locks):lock.release()
    pool.shutdown(wait=True)
   self.assertEqual(len(result),600);self.assertEqual(set(result),{(9,'crusader_speed')})
   self.assertEqual((r.path.read_bytes(),b.path.read_bytes()),before)
 def test_cached_rows_are_immutable_but_role_result_is_independent(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));snapshot=r.snapshot()
   with self.assertRaises(TypeError):snapshot[names[0]]['target_job']=8
   result=r.resolve(names[0],1,9);result['target_job']=8
   self.assertEqual(r.resolve(names[0],1,9)['target_job'],9)
 def test_wrong_native_body_or_job_still_refused_after_warmup(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));r.snapshot();b.snapshot()
   for body,job in [(2,9),(1,12)]:
    with self.assertRaises(ProtocolError):r.resolve(names[0],body,job)
   with self.assertRaises(ProtocolError):b.resolve(names[0],12)
 def test_external_replacement_with_same_size_mtime_invalidates_saved_role(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);names,r,b=self.stores(root);r.snapshot();stat=r.path.stat()
   replacement=root/'replacement';replacement.write_text(r.path.read_text().replace('"body": 1','"body": 2'))
   os.utime(replacement,ns=(stat.st_atime_ns,stat.st_mtime_ns));os.replace(replacement,r.path)
   with self.assertRaises(ProtocolError):r.resolve(names[0],1,9)
 def test_corrupt_registry_does_not_return_stale_cached_class_or_build(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));r.snapshot();b.snapshot()
   for store in (r,b):
    store.path.write_text('{broken')
    with self.assertRaises(ValueError):
     if store is r:r.resolve(names[0],1,9)
     else:b.resolve(names[0],9)
 def test_new_records_still_use_original_validated_mutation_path(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));r.snapshot();b.snapshot()
   self.assertEqual(r.resolve('new-pilot',1,9)['target_job'],9)
   self.assertEqual(b.resolve('new-pilot',9),'crusader_speed')
   self.assertEqual(len(r.snapshot()),2);self.assertEqual(len(b.snapshot()['profiles']),2)
 def test_readonly_cache_does_not_parse_or_deepcopy_each_saved_actor(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));r.snapshot();b.snapshot()
   with patch.object(Path,'read_text',side_effect=AssertionError('unexpected file read')),patch.object(registry_cache.copy,'deepcopy',side_effect=AssertionError('unexpected copy')):
    for _ in range(50):r.resolve(names[0],1,9);b.resolve(names[0],9)
 def test_missing_or_invalid_snapshot_never_returns_old_value(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));r.snapshot();r.path.unlink()
   with self.assertRaises(FileNotFoundError):r.snapshot()
 def test_invalid_build_field_fails_closed_before_mutation(self):
  with tempfile.TemporaryDirectory() as temp:
   names,r,b=self.stores(Path(temp));data=json.loads(b.path.read_text());next(iter(data['profiles'].values()))['build']=[];b.path.write_text(json.dumps(data))
   before=b.path.read_bytes()
   with self.assertRaises(ProtocolError):b.resolve(names[0],9)
   self.assertEqual(b.path.read_bytes(),before)

class Wake117Tests(unittest.TestCase):
 def world(self):return SimpleNamespace(own_action_revision=0,look_revision=0,pose_revision=0,own_states_revision=0,stop_revision=0,move_revision=0)
 def test_own_inventory_or_skill_confirmation_wakes_before_periodic_interval(self):
  w=self.world();q=DecisionWake();self.assertFalse(q.observe(w,100));w.own_action_revision+=1
  self.assertTrue(q.observe(w,100.001));self.assertEqual(q.wakes,1)
 def test_unrelated_movement_does_not_trigger_idle_fleet_spinning(self):
  w=self.world();q=DecisionWake();q.observe(w,100)
  for i in range(500):w.move_revision+=1;self.assertFalse(q.observe(w,100+i*.01))
 def test_native_arrival_and_pose_change_wake_the_next_step(self):
  for key in ('stop_revision','pose_revision','look_revision','own_states_revision'):
   w=self.world();q=DecisionWake();q.observe(w,100);setattr(w,key,1);self.assertTrue(q.observe(w,100.01))
 def test_throttle_retains_later_confirmation_instead_of_losing_it(self):
  w=self.world();q=DecisionWake();q.observe(w,100);w.own_action_revision=1;self.assertTrue(q.observe(w,101))
  w.own_action_revision=2;self.assertFalse(q.observe(w,101.05));self.assertTrue(q.pending)
  self.assertTrue(q.observe(w,101.16));self.assertFalse(q.pending)
 def test_world_revision_changes_only_for_own_meaningful_attributes(self):
  from world import Entity
  w=test_mechanics.actor();before=w.own_action_revision
  w.entities[999]=Entity(75,999,44,5,1,223000,278000,0,{1:100})
  w.apply_attributes(999,{1:50});self.assertEqual(w.own_action_revision,before)
  w.apply_attributes(w.own_id,{8:w.own.values[8]+100});self.assertGreater(w.own_action_revision,before)
  before=w.own_action_revision;w.apply_attributes(w.own_id,{8:w.own.values[8]});self.assertEqual(w.own_action_revision,before)

class City117Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def town(self):return test_alpha43.ShoppingTests().make(job=1,body=1)
 def test_expired_approach_is_released_without_waiting_for_town_tick(self):
  w,t,p=self.town();t.wanted=(4602,1);t.visit_started=100;t.visit_deadline=220
  self.assertTrue(t.expire_visit(221));self.assertIsNone(t.wanted)
  self.assertEqual(t.approach_timeouts,1);self.assertEqual(t.next_shop,401)
 def test_35_seconds_without_raw_position_progress_releases_shop_approach(self):
  w,t,p=self.town();t.wanted=(4602,1);t.visit_started=100;t.visit_deadline=220
  self.assertFalse(t.expire_visit(100));self.assertTrue(t.expire_visit(135))
  self.assertIsNone(t.wanted)
 def test_actual_native_advance_keeps_approach_until_absolute_deadline(self):
  w,t,p=self.town();t.wanted=(4602,1);t.visit_started=100;t.visit_deadline=220
  self.assertFalse(t.expire_visit(100));w.own.x+=150
  self.assertFalse(t.expire_visit(130));w.own.x+=150
  self.assertFalse(t.expire_visit(160));self.assertTrue(t.expire_visit(221))
 def test_ongoing_native_payment_or_dialogue_is_not_aborted_by_approach_deadline(self):
  for field in ('pending','context'):
   w,t,p=self.town();t.visit_started=100;t.visit_deadline=120;setattr(t,field,('native-in-flight',))
   self.assertFalse(t.expire_visit(200));self.assertIsNotNone(getattr(t,field))
 def test_remote_supply_plan_has_a_deadline_even_before_npc_approach(self):
  w,t,p=self.town();t.supply_plan={'started':100,'shop':{'key':'test-remote','position':(10000,10000)}}
  self.assertFalse(t.expire_visit(401,transition_busy=True))
  self.assertTrue(t.expire_visit(401));self.assertIsNone(t.supply_plan)
 def test_funded_development_is_not_lost_at_second_hunting_priority_gate(self):
  w,t,_=self.town();_,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.world=w;p.fast_progression=True;p.supply_funding_goal=100;p.clock=200
  p.activity=SimpleNamespace(hunting=lambda now:True);p.local_combat_ready=lambda now:False
  t.development.goal={'item':767,'kind':'gear'};t.life=__import__('copy').copy(t.life)
  t.life.prices=dict(t.life.prices);t.life.prices[767]=50000;w.own.values[8]=100000
  callback=Mock(return_value=True)
  self.assertTrue(p.task('town',t,callback,200));callback.assert_called_once()
 def test_hunter_expires_visit_before_repeated_obstacle_recovery(self):
  w,t,_=self.town();_,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.world=w;p.town=t;p.clock=200;t.visit_started=100;t.visit_deadline=150;t.wanted=(4602,1)
  p.stuck=5;p.next_recovery=0;p.recover_path=Mock();p.learning.record_progress(w.own,200)
  p.tick(201)
  self.assertIsNone(t.wanted);self.assertEqual(t.approach_timeouts,1)
 def test_old_shop_deadline_does_not_interrupt_a_confirmed_stall(self):
  w,t,_=self.town();_,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.world=w;p.town=t;t.visit_started=100;t.visit_deadline=150;t.wanted=(4602,1)
  p.market=SimpleNamespace(busy=True);p.action_open=True;p.last_sent_kind=1
  p.progress_monitor.tick=Mock(side_effect=StopIteration('after expiry gate'))
  with self.assertRaises(StopIteration):p.tick(201)
  self.assertEqual(t.wanted,(4602,1));p.send.assert_not_called()
 def test_active_progression_does_not_require_a_spare_second_return_ticket(self):
  w,t,p=self.town();w.own.values.update({0:45,8:100000});w.bag[1]=test_mechanics.item(4602)
  t.progression_visit=True;t.healing_supply_goal=lambda:None
  self.assertNotEqual(t.choose_want(),(4602,1))
 def test_started_console_does_not_wait_on_initialization_lock(self):
  console=AsyncConsole();console.thread=object();console.lock.acquire()
  pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
  try:pool.submit(console.emit,'ready').result(timeout=1)
  finally:console.lock.release();pool.shutdown(wait=True)
  self.assertEqual(console.queue.get_nowait()[0],'ready')

if __name__=='__main__':unittest.main()

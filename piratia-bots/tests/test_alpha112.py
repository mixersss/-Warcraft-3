"""Combat ownership, coherent transit timers, native damage and SP recovery."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from coordination import Coordination
from farm_plan import HuntLearning
import test_alpha76
import test_alpha108

class Combat112Tests(unittest.TestCase):
 def policy(self):return test_alpha76.Combat76Tests().policy(1)
 def test_valid_own_lease_survives_busy_mutex_and_keeps_real_target(self):
  w,p=self.policy();p.tick(100);target=p.target;c=Coordination(600);p.coordination=c
  e=w.entities[target];key=(w.map,e.identity,e.handle);c.claim(p.owner,key,100)
  with c.lock:p.tick(101)
  self.assertEqual(p.target,target);self.assertNotIn(target,p.blacklist)
 def test_expired_lease_under_contention_defers_without_new_permission(self):
  c=Coordination();key=('garner',1,1);c.claim('a',key,0)
  with c.lock:
   self.assertIsNone(c.claim('a',key,10));self.assertIsNone(c.claim('b',key,1))
  self.assertFalse(c.claim('b',key,1))
 def test_unknown_lease_waits_without_blacklisting_current_target(self):
  w,p=self.policy();p.tick(100);target=p.target;c=Coordination();p.coordination=c
  with c.lock:p.tick(101)
  self.assertEqual(p.target,target);self.assertNotIn(target,p.blacklist)
 def test_confirmed_competing_lease_still_releases_target(self):
  w,p=self.policy();p.tick(100);target=p.target;c=Coordination();p.coordination=c
  e=w.entities[target];c.claim('other',(w.map,e.identity,e.handle),101)
  p.tick(101);self.assertIn(target,p.blacklist)
 def test_foreign_hp_change_does_not_refresh_own_damage_timer(self):
  w,p=self.policy();p.tick(100);p.combat_since=100;p.last_damage_at=100
  w.entities[p.target].values[1]-=1;p.tick(102)
  self.assertEqual(p.last_damage_at,100)
 def test_native_own_hit_refreshes_timer_once(self):
  w,p=self.policy();p.tick(100);p.combat_since=100;p.last_damage_at=100
  w.own_hits[p.target]=(101,False);p.tick(102);self.assertEqual(p.last_damage_at,101)
  p.tick(103);self.assertEqual(p.last_damage_at,101)
 def test_watchdog_does_not_count_foreign_damage_as_work(self):
  w,p=self.policy();p.tick(100);m=p.progress_monitor;m.fast_tick(101,p);before=m.work_since
  w.entities[p.target].values[1]-=1;m.fast_tick(102,p)
  self.assertEqual(m.work_since,before)
 def test_watchdog_counts_own_damage_once(self):
  w,p=self.policy();p.tick(100);m=p.progress_monitor;m.fast_tick(101,p)
  w.own_hits[p.target]=(102,False);m.fast_tick(102,p);self.assertEqual(m.work_since,102)
  m.fast_tick(103,p);self.assertEqual(m.work_since,102)

class Rest112Tests(unittest.TestCase):
 def test_full_hp_and_rising_sp_keeps_resting(self):
  w,p=test_alpha76.Combat76Tests().policy();w.entities={w.own_id:w.own};w.seated=True
  w.own.values[1]=w.own.values[31];w.own.values[2]=0;p.sitting.tick(100,p,True)
  w.own.values[2]=20;p.sitting.tick(131,p,True)
  self.assertIsNone(p.sitting.pending);self.assertEqual(p.sitting.sp_observed,20)
 def test_no_hp_or_sp_progress_still_stands_after_timeout(self):
  w,p=test_alpha76.Combat76Tests().policy();w.entities={w.own_id:w.own};w.seated=True
  p.sitting.tick(100,p,True);p.sitting.tick(131,p,True)
  self.assertFalse(p.sitting.pending[1])

class Transit112Tests(unittest.TestCase):
 def make(self):
  t=test_alpha108.TransitWatchdog108Tests();w,p=t.make();p.disable_quests()
  p.region={'farms':{}};p.camp_scouting=True;p.supply_funding_models=set();p.group_hunt=None;p.hunt_travel=None
  p.learning.last_progress_at=100;p.search_goal=p.move_goal;p.search_started=100;p.search_deadline=1000
  return t,w,p
 def test_native_route_after_300_seconds_keeps_species_and_avoids_recovery(self):
  t,w,p=self.make();x,y=w.own.position
  for now in range(102,403,2):
   x+=300;t.ack(w,p,now,(x,y));p.clock=now;p.progress_monitor.fast_tick(now,p)
  self.assertTrue(p.hold_farm_models());self.assertFalse(p.farm_recovery(402))
  self.assertEqual(p.progress_monitor.earned_idle_seconds,302)
 def test_stationary_ack_series_does_not_suppress_recovery(self):
  t,w,p=self.make()
  for now in range(102,403,2):t.ack(w,p,now);p.clock=now;p.progress_monitor.native_walk_progress(now,p)
  self.assertFalse(p.hold_farm_models());self.assertTrue(p.farm_recovery(402))
 def test_expired_camp_route_not_protected(self):
  t,w,p=self.make();t.ack(w,p,402,(w.own.x+500,w.own.y));p.clock=402;p.search_deadline=401
  self.assertFalse(p.confirmed_camp_transit(402))

class Empirical112Tests(unittest.TestCase):
 def make(self):
  w,p=test_alpha76.Combat76Tests().policy(1);w.own.values.update({0:45,4:13,31:1000,1:1000,29:10,33:10,34:10,35:0})
  e=w.entities[1000];e.values.update({0:45,31:1000,1:1000})
  r={'level':45,'hp':1000,'base_xp':100,'attack_max':100,'defence':0}
  return w,p.learning,e,r
 def win(self,w,l,e,now):
  l.begin(w,e,now);l.active['low']=900;w.own.values[15]=w.own.values.get(15,0)+100
  w.own_hits[e.identity]=(now+2,True);l.finish(w,now+3,'win');l.last_clock=now+3
 def test_two_native_xp_wins_can_replace_overcautious_static_projection(self):
  w,l,e,r=self.make();self.assertFalse(l.comfortable(w.own,r,e.model))
  self.win(w,l,e,100);self.assertFalse(l.comfortable(w.own,r,e.model))
  self.win(w,l,e,110);self.assertTrue(l.comfortable(w.own,r,e.model))
 def test_gear_change_invalidates_empirical_safety(self):
  w,l,e,r=self.make();self.win(w,l,e,100);self.win(w,l,e,110)
  w.own.equipment[9]=999999;self.assertFalse(l.comfortable(w.own,r,e.model))
 def test_empirical_safety_expires_after_ten_minutes(self):
  w,l,e,r=self.make();self.win(w,l,e,100);self.win(w,l,e,110);l.last_clock=714
  self.assertFalse(l.comfortable(w.own,r,e.model))
 def test_failed_fight_invalidates_empirical_safety(self):
  w,l,e,r=self.make();self.win(w,l,e,100);self.win(w,l,e,110)
  l.begin(w,e,120);l.finish(w,125,'danger');self.assertFalse(l.comfortable(w.own,r,e.model))
 def test_other_players_help_does_not_train_solo_combat_projection(self):
  w,l,e,r=self.make()
  for now in (100,110):
   w.foreign_hits[e.identity]=now+1;self.win(w,l,e,now)
  self.assertFalse(l.combat_evidence)
 def test_no_own_hit_does_not_create_empirical_win_evidence(self):
  w,l,e,r=self.make()
  for now in (100,110):
   l.begin(w,e,now);w.own.values[15]=w.own.values.get(15,0)+100;l.finish(w,now+3,'win')
  self.assertFalse(l.combat_evidence)

if __name__=='__main__':unittest.main()

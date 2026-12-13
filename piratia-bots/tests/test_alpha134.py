"""Outcome memory and bounded walking, including sparse delayed actor pulses."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from hunt_intent import HuntIntent
import test_development
import test_alpha108
import test_coordination

class Intent134Tests(unittest.TestCase):
 def test_neighbouring_failed_coordinates_are_one_patch(self):
  m=HuntIntent();m.reject('garner',(10000,10000),100,'no progress')
  self.assertFalse(m.available('garner',(11000,10000),200))
  self.assertTrue(m.available('garner',(12000,10000),200))
  self.assertTrue(m.available('magicsea',(10000,10000),200))
 def test_retry_expiry_and_escalation_are_finite(self):
  m=HuntIntent();m.reject('garner',(10000,10000),100,'no progress')
  self.assertTrue(m.available('garner',(10000,10000),281))
  m.reject('garner',(10500,10000),281,'again')
  self.assertFalse(m.available('garner',(10000,10000),500))
  self.assertTrue(m.available('garner',(10000,10000),642))
 def test_only_real_xp_rehabilitates_nearby_patch(self):
  w=test_development.scene();w.own.x,w.own.y=10000,10000
  m=HuntIntent();m.observe(w,100);m.reject(w.map,w.own.position,101,'failure')
  w.own.x+=100;m.observe(w,110);self.assertFalse(m.available(w.map,w.own.position,110))
  w.own.values[15]=w.own.values.get(15,0)+10;m.observe(w,120)
  self.assertTrue(m.available(w.map,w.own.position,120));self.assertEqual(m.successes,1)
 def test_memory_is_bounded_and_does_not_change_world(self):
  w=test_development.scene();old=dict(w.own.values);m=HuntIntent()
  for n in range(100):m.reject('garner',(n*2000,0),n,'failure')
  self.assertEqual(len(m.failed),64);self.assertEqual(w.own.values,old)
 def test_real_camp_selection_skips_failed_neighbour_but_keeps_alternative(self):
  test_coordination.CohortCombatTests.setUpClass();w,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.fast_progression=True;p.coordination=None
  p.nav=SimpleNamespace(nearest=lambda point:point)
  p.hunt_intent.reject(w.map,(10000,10000),100,'failed')
  self.assertEqual(p.reachable_camp_goals([(10000,10000),(11000,10000),(15000,10000)],110),[(15000,10000)])

class Transit134Tests(unittest.TestCase):
 def test_sparse_movement_acks_cannot_renew_transit_forever(self):
  t=test_alpha108.TransitWatchdog108Tests();w,p=t.make(goal_distance=1000);x,y=w.own.position
  for now in range(101,1102,40):
   t.ack(w,p,now,(x+(100 if now%80 else 0),y))
   active=p.progress_monitor.native_walk_progress(now,p)
  self.assertFalse(active);self.assertTrue(p.progress_monitor.movement_window_expired)
 def test_native_xp_opens_another_transit_window(self):
  t=test_alpha108.TransitWatchdog108Tests();w,p=t.make(goal_distance=1000)
  t.ack(w,p,101);p.progress_monitor.native_walk_progress(101,p)
  t.ack(w,p,1002);self.assertTrue(p.progress_monitor.native_walk_progress(1002,p,earned_progress=True))
 def test_recovery_records_failed_camp_instead_of_only_resetting_it(self):
  t=test_alpha108.TransitWatchdog108Tests();w,p=t.make(goal_distance=1000)
  point=p.move_goal;p.search_goal=point;p.search_started=100;p.search_deadline=1000
  p.progress_monitor.fast_tick(101,p);p.progress_monitor.fast_tick(400,p)
  self.assertGreater(p.hunt_intent.failures,0)
  self.assertFalse(p.hunt_intent.available(w.map,point,401))

class Cost134Tests(unittest.TestCase):
 def test_candidate_check_does_not_scan_all_failed_patches(self):
  import math
  m=HuntIntent()
  for n in range(64):m.reject('garner',(n*4000,0),100,'failure')
  with patch('hunt_intent.math.dist',wraps=math.dist) as distance:
   self.assertTrue(m.available('garner',(100000,50000),101))
   self.assertEqual(distance.call_count,0)

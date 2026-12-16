import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from coordination import Coordination
from escape_plan import EscapePlan,RescueDirectory,RecoveryResync
import test_alpha124

class Spread135Tests(unittest.TestCase):
 def test_neighbour_samples_do_not_hide_another_real_camp(self):
  c=Coordination(600);near=[(100+i*10,100) for i in range(30)];far=(4000,100)
  for n in range(5):c.zones[str(n)]=(('garner',near[n]),200)
  self.assertEqual(c.choose_zone('new','garner',near+[far],100,(0,100)),far)
 def test_own_unexpired_real_destination_is_retained(self):
  c=Coordination(600);near=[(100+i*10,100) for i in range(30)];far=(4000,100)
  c.zones['me']=(('garner',near[-1]),200)
  self.assertEqual(c.choose_zone('me','garner',near+[far],100,(0,100)),near[-1])

class Supplier135Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_alpha124.Camp124Tests.setUpClass()
 def test_static_supplier_land_check_is_cached_and_invalidated_for_blockers(self):
  w,t,p=test_alpha124.Camp124Tests().make()
  nav=SimpleNamespace(land_component=lambda x:1,nearest=Mock(side_effect=lambda point,radius:point),local=SimpleNamespace(blocked_cells=set()))
  p.nav=nav
  self.assertTrue(t.supplier_on_current_land(p,(1000,1000),100));calls=nav.nearest.call_count
  self.assertTrue(t.supplier_on_current_land(p,(1000,1000),101));self.assertEqual(nav.nearest.call_count,calls)
  nav.local.blocked_cells.add((1,2));self.assertTrue(t.supplier_on_current_land(p,(1000,1000),102))
  self.assertGreater(nav.nearest.call_count,calls)

class Rescue135Tests(unittest.TestCase):
 def make(self):
  own=SimpleNamespace(alive=True,position=(1000,1000),values={0:50,15:100,1:1000,31:1000})
  w=SimpleNamespace(own=own,map='garner',entities={},own_hits={})
  p=SimpleNamespace(world=w,progress_monitor=SimpleNamespace(recoveries=0,protecting_native_walk=False),market=None,target=None,
   transaction_busy=lambda:False,nav=SimpleNamespace(waypoints=[],land_component=lambda p:1),
   stuck_return=SimpleNamespace(tick=Mock(return_value=False),reason='no ticket'),hunt_travel=None,
   combat_allowed=lambda point:True,move_to=Mock(return_value=True))
  e=EscapePlan('bot',RescueDirectory());e.tick_idle(100,p);p.progress_monitor.recoveries=3
  return e,p
 def test_repeated_same_area_stalls_resync_once_not_forever(self):
  e,p=self.make()
  with self.assertRaises(RecoveryResync):e.tick_idle(281,p)
  self.assertFalse(e.tick_idle(342,p));self.assertEqual(e.resyncs,1)
 def test_own_ticket_precedes_resync(self):
  e,p=self.make();p.stuck_return.tick.return_value=True
  self.assertTrue(e.tick_idle(281,p));self.assertEqual(e.resyncs,0)
 def test_verified_physical_exit_precedes_ticket(self):
  e,p=self.make();p.nav.waypoints=[(2000,1000)]
  self.assertTrue(e.tick_idle(281,p));p.move_to.assert_called_once();p.stuck_return.tick.assert_not_called()
 def test_transaction_and_active_stall_are_protected(self):
  e,p=self.make();p.transaction_busy=lambda:True
  self.assertFalse(e.tick_idle(281,p));self.assertEqual(e.resyncs,0)

class Global135Tests(unittest.TestCase):
 def test_no_coordinate_cutoff_in_camp_candidates_or_assignment(self):
  import test_alpha76
  _,p=test_alpha76.Combat76Tests().policy()
  points=[(100+i,100) for i in range(30)]+[(300000,300000)]
  self.assertEqual(p.spread_camp_goals(points,(0,0)),points)
  c=Coordination(600)
  # A live own destination stays eligible even when it is arbitrarily far away.
  c.zones['me']=(('garner',points[-1]),200)
  self.assertEqual(c.choose_zone('me','garner',points,100,(0,0)),points[-1])
 def test_arrival_options_keep_all_source_points(self):
  from regions import Regions
  points=[(i*10000,0) for i in range(30)]
  self.assertEqual(len(Regions.distinct_arrival_points((0,0),points)),30)
 def test_all_bot_positions_are_known_across_maps_and_stale_status_is_explicit(self):
  from party import BotDirectory
  d=BotDirectory()
  for n in range(600):d.update(str(n),n,'garner' if n%2 else 'magicsea',(n*500,300000),50,100)
  self.assertEqual(len(d.world_snapshot(101)),600)
  snapshot=d.world_snapshot(200);self.assertEqual(len(snapshot),600)
  self.assertTrue(all(not row['fresh'] for row in snapshot.values()))
  d.remove('1');self.assertFalse(d.world_snapshot(201)['1']['connected'])
 def test_deep_itinerary_yields_but_finishes_beyond_five_legs(self):
  import test_hunt_itinerary97
  from route_search import RoutePending
  g,w,t,p=test_hunt_itinerary97.Itinerary97Tests().make()
  names=['A','B','C','D','E','F','G','H','I','J']
  template=dict(g.edges[0]);g.edges=[dict(template,map=names[n],to_map=names[n+1],position=[1000,0],arrival_cm=[0,0]) for n in range(1,len(names)-1)]
  g.regions.map_catalog={n:{} for n in names}
  farm={'level':77,'points':[[2000,0]]}
  g.regions.get=lambda name:{'farms':{'77':farm}} if name=='J' else None
  w.own.equipment={};p.nav=SimpleNamespace(incremental=True);t.name='deep135';attempts=0
  while attempts<100:
   attempts+=1
   try:plan=g.find(t,p,100+attempts);break
   except RoutePending:pass
  self.assertIsNotNone(plan);self.assertGreater(plan['remaining_transitions'],5)
  self.assertGreater(attempts,1);self.assertEqual(w.map,'A')

class Walk135Tests(unittest.TestCase):
 def make(self):
  import test_alpha108
  t=test_alpha108.TransitWatchdog108Tests();w,p=t.make();t.ack(w,p,101,(w.own.x+300,w.own.y))
  p.progress_monitor.fast_tick(101,p);p.walk_decisions.record(p,101)
  return t,w,p
 def test_real_healthy_walk_skips_repeated_planning(self):
  t,w,p=self.make();self.assertTrue(p.walk_decisions.continue_walk(p,101.1))
 def test_new_nearby_monster_requests_full_policy(self):
  import dataclasses
  t,w,p=self.make();w.entities[999]=dataclasses.replace(w.own,identity=999,control=5)
  self.assertFalse(p.walk_decisions.continue_walk(p,101.1))
 def test_changed_own_bag_requests_full_policy(self):
  import test_crafting58
  t,w,p=self.make();w.bag[5]=test_crafting58.item(863)
  self.assertFalse(p.walk_decisions.continue_walk(p,101.1))
 def test_native_walk_expiry_and_periodic_full_check_remain(self):
  t,w,p=self.make();self.assertFalse(p.walk_decisions.continue_walk(p,105))
 def test_own_state_change_and_ground_drop_request_full_policy(self):
  t,w,p=self.make();w.items_revision+=1
  self.assertFalse(p.walk_decisions.continue_walk(p,101.1))

class Combat135Tests(unittest.TestCase):
 def test_cooling_skill_wakes_at_its_native_deadline_not_the_next_idle_pulse(self):
  import test_alpha129
  w,p=test_alpha129.Combat129Tests().make();p.tick(100)
  p.combat_skills.ready_at[81]=100.04
  self.assertAlmostEqual(p.decision_interval(0,None,100),.04)
 def test_no_sp_or_coral_cannot_create_an_early_spell_wake(self):
  import test_alpha129
  w,p=test_alpha129.Combat129Tests().make(13);p.combat_skills.ready_at[99]=100.04
  w.own.values[2]=0;self.assertIsNone(p.combat_skills.next_damage_ready(100))

"""Warm worker creation before active AI; consistent safe fallback tiers for travel."""
import concurrent.futures,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from launch_pacing import prewarm_workers
from hunt_itinerary import HuntItinerary
from regions import Regions
from farm_plan import HuntLearning
import test_travel58
import test_hunt_itinerary97

ROOT=Path(__file__).resolve().parents[1]
class Warm115Tests(unittest.TestCase):
 def test_entire_real_pool_is_created_before_native_tasks(self):
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   result=prewarm_workers(pool,8,threading.Event())
   self.assertEqual(len(pool._threads),8);self.assertEqual(result['prestarted_workers'],8)
   self.assertEqual(result['native_logins_started_by_warmup'],0)
   self.assertEqual(sum(f.result() for f in [pool.submit(lambda:1) for _ in range(8)]),8)
 def test_all_600_slots_preserved_without_network_actions(self):
  calls=[];pool=SimpleNamespace(submit=lambda callback:calls.append(callback))
  result=prewarm_workers(pool,600,threading.Event());self.assertEqual(len(calls),600)
  self.assertEqual(result['prestarted_workers'],600);self.assertTrue(all(c(timeout=0) for c in calls))
 def test_stop_before_warmup_creates_no_workers(self):
  stop=threading.Event();stop.set();pool=Mock()
  self.assertEqual(prewarm_workers(pool,600,stop)['prestarted_workers'],0);pool.submit.assert_not_called()
 def test_partial_failure_releases_already_created_workers(self):
  callbacks=[]
  def submit(callback):
   if len(callbacks)==2:raise RuntimeError('synthetic thread limit')
   callbacks.append(callback)
  with self.assertRaises(RuntimeError):prewarm_workers(SimpleNamespace(submit=submit),600,threading.Event())
  self.assertTrue(all(c(timeout=0) for c in callbacks))

class Tower115Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.regions=Regions(ROOT/'assets',600);cls.regions.full_regions=True
 def make(self):
  w,t,p=test_travel58.Travel58Tests().make();t.regions=self.regions;t.knowledge=self.regions.mob_knowledge
  w.own.values.update({0:86,4:12,31:3179,1:3179,33:2835,34:2974,35:81,29:13,44:550,42:405})
  p.learning=HuntLearning('86 replay');p.minimum_xp_mob_level=lambda now:77
  return w,t,p
 def test_reported_level86_stats_can_evaluate_verified_tower77_targets(self):
  w,t,p=self.make();self.assertGreater(t.rate(553,p,100),0)
  self.assertGreater(t.rate(559,p,100),0)
 def test_tower_floor_keeps_safe_77_and_78_mobs_for_86_fallback(self):
  w,t,p=self.make();g=self.regions.hunt_itinerary
  point=(48300,12100) # Verified native arrival of the floor-five ticket.
  component=g.component('lonetower',point)
  self.assertTrue(component)
  models={m for m,_ in g.camps('lonetower',component,86,77)}
  self.assertIn(553,models)
  self.assertNotIn(553,{m for m,_ in g.camps('lonetower',component,86)})
 def test_level86_can_plan_actual_floor_five_ticket_without_fake_arrival(self):
  w,t,p=self.make();ticket=next(t for t in self.regions.hunting_travel_data['tickets'] if t['item_id']==3071)
  t.routes=lambda *a:[{'kind':'ticket','map':'garner','to_map':'lonetower','item_id':3071,
      'arrival_cm':ticket['points'][0],'arrival_options':ticket['points'],'fare':5000,'shopping_distance':0,'name':ticket['name']}]
  plan=t.choose(100,p);self.assertIsNotNone(plan)
  self.assertEqual(plan['to_map'],'lonetower');self.assertIn(plan['model'],(553,554,559))
  self.assertEqual(t.confirmed,0);p.emit.assert_not_called()
 def test_ordinary_tier_does_not_enable_below_floor_targets(self):
  w,t,p=self.make();p.minimum_xp_mob_level=lambda now:81
  self.assertEqual(t.rate(553,p,100),0)
 def test_unknown_conditional_spawns_are_not_enabled_by_recovery_band(self):
  g,w,t,p=test_hunt_itinerary97.Itinerary97Tests().make();w.own.values[0]=86
  p.minimum_xp_mob_level=lambda now:77
  g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(10000,10000)],'conditional_only':True}}} if name=='C' else {'farms':{}}
  g.camps.cache_clear();self.assertIsNone(g.find(t,p,100))
 def test_multileg_itinerary_uses_same_fallback_floor(self):
  g,w,t,p=test_hunt_itinerary97.Itinerary97Tests().make();w.own.values[0]=86
  p.minimum_xp_mob_level=lambda now:77
  plan=g.find(t,p,100);self.assertIsNotNone(plan);self.assertEqual(plan['ultimate_model'],77)
 def test_dangerous_high_hp_boss_remains_rejected(self):
  w,t,p=self.make();self.assertEqual(t.rate(788,p,100),0)
 def test_verified_navigation_can_be_loaded_before_any_world_entry(self):
  r=self.regions;result=r.warm_navigation()
  self.assertEqual(result['verified_maps_loaded'],len(r.navigation));self.assertFalse(result['world_position_changed'])
  self.assertTrue(all(name in r.navigation for name in r.map_catalog))

if __name__=='__main__':unittest.main()

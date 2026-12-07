"""Whole-component strategic search; real visibility and native travel stay separate."""
import unittest
from pathlib import Path
from regions import Regions
from hunt_itinerary import HuntItinerary
import test_hunt_itinerary97

ROOT=Path(__file__).resolve().parents[1]
class Search114Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.regions=Regions(ROOT/'assets',600)
 def test_far_camps_are_not_cut_off_at_600_metres(self):
  camps=self.regions.hunting_extended_arrival_camps('garner',(223100,278800))
  self.assertTrue(any(d>100000 for rows in camps.values() for d,_ in rows))
 def test_strategy_retains_every_unconditional_reachable_species(self):
  r=self.regions;nav=r.nav('garner');arrival=(223100,278800);component=nav.land_component(arrival)
  camps=r.hunting_extended_arrival_camps('garner',arrival)
  for model,farm in r.get('garner')['farms'].items():
   if farm.get('conditional_only'):continue
   if any(nav.land_component(p)==component and nav.combat_allowed(p) for p in farm['points']):
    self.assertIn(int(model),camps)
 def test_far_points_keep_land_and_combat_checks(self):
  r=self.regions;nav=r.nav('garner');arrival=(223100,278800)
  for rows in r.hunting_extended_arrival_camps('garner',arrival).values():
   for _,point in rows:
    self.assertEqual(nav.land_component(point),nav.land_component(arrival));self.assertTrue(nav.combat_allowed(point))
 def test_strategy_uses_source_or_verified_observed_points_without_spawning_entities(self):
  r=self.regions;farms=r.get('garner')['farms'];before=sum(len(f['points']) for f in farms.values())
  for model,rows in r.hunting_extended_arrival_camps('garner',(223100,278800)).items():
   allowed={tuple(p) for p in farms[str(model)]['points']} | set(self.regions.hunt_observations.points('garner').get(model,()))
   self.assertTrue(all(tuple(point) in allowed for _,point in rows))
  self.assertEqual(sum(len(f['points']) for f in farms.values()),before)

class Itinerary114Tests(unittest.TestCase):
 def make(self):return test_hunt_itinerary97.Itinerary97Tests().make()
 def test_final_walking_leg_over_600_metres_can_be_planned(self):
  g,w,t,p=self.make();g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(100000,100000)]}}} if name=='C' else {'farms':{}}
  g.camps.cache_clear();plan=g.find(t,p,100)
  self.assertIsNotNone(plan);self.assertEqual(plan['ultimate_model'],77)
 def test_walk_to_next_portal_over_1200_metres_can_be_planned(self):
  g,w,t,p=self.make();g.edges[0]['position']=[130000,0];g.departures.cache_clear()
  plan=g.find(t,p,100);self.assertIsNotNone(plan);self.assertEqual(plan['remaining_transitions'],2)
 def test_distinct_arrivals_on_same_continent_are_compared_by_total_cost(self):
  g,w,t,p=self.make();g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(100000,100000)]}}} if name=='C' else {'farms':{}}
  g.camps.cache_clear()
  t.routes=lambda *a:[{'kind':'ticket','map':'A','to_map':'C','item_id':i,'arrival_cm':point,'fare':0,'name':'verified'} for i,point in ((1,[0,0]),(2,[95000,95000]))]
  plan=g.find(t,p,100);self.assertEqual(plan['item_id'],2)
 def test_slower_paid_detour_on_same_continent_is_rejected(self):
  g,w,t,p=self.make();g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(100000,100000)]}}} if name=='A' else {'farms':{}}
  g.camps.cache_clear();t.routes=lambda *a:[{'kind':'ticket','map':'A','to_map':'A','item_id':1,'arrival_cm':[0,0],'fare':100,'name':'detour'}]
  self.assertIsNone(g.find(t,p,100))
 def test_useful_paid_shortcut_on_same_continent_remains_available(self):
  g,w,t,p=self.make();g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(100000,100000)]}}} if name=='A' else {'farms':{}}
  g.camps.cache_clear();t.routes=lambda *a:[{'kind':'ticket','map':'A','to_map':'A','item_id':1,'arrival_cm':[95000,95000],'fare':100,'name':'shortcut'}]
  self.assertIsNotNone(g.find(t,p,100))
 def test_wide_search_does_not_make_disconnected_camps_reachable(self):
  g,w,t,p=self.make();g.regions.get=lambda name:{'farms':{'77':{'level':77,'points':[(-100000,0)]}}} if name=='C' else {'farms':{}}
  g.camps.cache_clear();self.assertIsNone(g.find(t,p,100))

if __name__=='__main__':unittest.main()

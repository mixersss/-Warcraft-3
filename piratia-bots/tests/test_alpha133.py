"""Waiting for travel supplies must leave local hunting and earned loot alive."""
import unittest
from unittest.mock import Mock
from pathlib import Path
from types import SimpleNamespace
import test_alpha42 as magic
import test_coordination as base
import test_travel58 as travel
from combat_skills import CombatSkills

class Voyager133Tests(unittest.TestCase):
 def make(self):
  w,p=magic.MagicTests().make(16,1)
  w.own.equipment={5:817,6:635,7:867,9:8}
  w.own.equipment_details={k:{'identity':i,'valid':True,'energy':100} for k,i in w.own.equipment.items()}
  w.skills={214:magic.spell(10,45,8),216:magic.spell(10,50,8)}
  w.skills[214]['interval_ms']=4400;w.skills[216]['interval_ms']=2000
  return w,p.combat_skills
 def test_late_decision_does_not_starve_lightning(self):
  w,c=self.make();self.assertEqual(c.select(100),216);c.sent(216,100)
  self.assertEqual(c.select(110),214);c.sent(214,110)
  self.assertEqual(c.select(120),216)
 def test_no_cooldown_or_coral_bypass(self):
  w,c=self.make();c.sent(216,100);c.sent(214,100)
  self.assertIsNone(c.select(101));self.assertEqual(c.select(102.1),216)
  c.sent(216,103);w.own.equipment_details[5]['energy']=0
  # Follow the rule's actual coral slot rather than guessing which coral is lightning.
  link=c.rules[214]['coral'][0];w.own.equipment_details[link]['energy']=0
  self.assertNotEqual(c.select(110),214)
 def test_unlearned_lightning_is_not_invented(self):
  w,c=self.make();w.skills.pop(214);c.sent(216,100)
  self.assertEqual(c.select(110),216)

class Camp133Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):base.CohortCombatTests.setUpClass()
 def make(self):
  w,p=base.CohortCombatTests().policy(monsters=0)
  _,trip,_=travel.Travel58Tests().make();trip.world=w
  trip.plan={'kind':'ticket','returning':False};trip.tick=Mock(return_value=False)
  trip.purchase_goals=lambda:[(3057,1,'real ticket')]
  trip.mine_approach=lambda:False
  p.hunt_travel=trip;p.fast_progression=True;p.search_goal=(190000,280000);p.search_deadline=600
  p.pause_camp=Mock();p.next_action=0
  return w,p,trip
 def test_waiting_ticket_does_not_pause_existing_local_camp(self):
  w,p,t=self.make();p.tick(100)
  t.tick.assert_called_once();p.pause_camp.assert_not_called()
 def test_earned_loot_runs_before_starting_a_new_trip(self):
  w,p,t=self.make();t.tick.return_value=True;p.loot=Mock();p.loot.ground_gems=set()
  p.loot.tick.return_value=True;p.tick(100)
  p.loot.tick.assert_called_once();t.tick.assert_not_called()
 def test_native_earned_pickup_precedes_trip_without_fake_bag_grant(self):
  from loot import QuestLoot
  w,p,t=self.make();t.tick.return_value=True;p.loot=QuestLoot(w)
  w.bag_ready=True;w.bag_capacity=48;p.loot.collect_all=True
  w.items[900]=(1000,901,w.own.position,0,2000,99)
  w.own_hits[2000]=(99,True);p.tick(100)
  self.assertEqual(p.loot.requests,1);self.assertEqual(p.loot.confirmed,0)
  t.tick.assert_not_called();self.assertEqual(p.loot.count(1000),0)
 def test_foreign_uncredited_loot_does_not_block_trip(self):
  from loot import QuestLoot
  w,p,t=self.make();t.tick.return_value=True;p.loot=QuestLoot(w)
  w.bag_ready=True;w.bag_capacity=48;p.loot.collect_all=True
  w.items[900]=(1000,901,w.own.position,0,2000,99);p.tick(100)
  self.assertEqual(p.loot.requests,0);t.tick.assert_called_once()

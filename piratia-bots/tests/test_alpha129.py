"""Combat follow-through uses the selected action's range and native stops."""
import struct,unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from pathlib import Path
from party import BotDirectory
from hunt_travel import HuntTravel
from regions import Regions
from life import LifeItems
from combat_skills import CombatSkills
import test_alpha42 as magic
import test_coordination as base
import test_travel58 as travel
ROOT=Path(__file__).resolve().parents[1]

class Combat129Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):base.CohortCombatTests.setUpClass()
 def make(self,job=8):
  w,p=magic.MagicTests().make(job,2 if job==8 else 3)
  w.own.values.update({0:54,1:5000,31:5500,2:200,32:200})
  w.default_skill=29 if job==8 else 36
  weapon=771 if job==8 else 97
  w.own.equipment={9:weapon};w.own.equipment_details={9:{'identity':weapon,'valid':True,'endurance':100}}
  w.skills={81:dict(magic.spell(),interval_ms=5000)} if job==8 else {99:magic.spell()}
  p.combat_skills=CombatSkills(w,magic.GEAR,ROOT/'assets');p.fast_progression=True
  p.minimum_xp_mob_level=lambda now:1
  return w,p
 def stop(self,w,p,now,state=1,number=None):
  packet=p.last_sent_sequence if number is None else number
  body=struct.pack('>IIBBHHH',w.own_id,packet,3,p.fight,0,state,0)
  with patch('world.time.monotonic',return_value=now):w.observe(508,body)
 def attack_skill(self,p):return magic.MagicTests().last_skill(p)
 def test_cooling_slash_cannot_make_sword_attack_at800cm(self):
  w,p=self.make();mob=w.entities[1000];mob.x=w.own.x+650
  p.combat_skills.ready_at[81]=105;p.approach=Mock(return_value=(w.own.x+500,w.own.y))
  p.move_to=Mock(return_value=True);p.tick(100)
  p.approach.assert_called_once()
  body=[c.args[1] for c in p.send.call_args_list if c.args[0]==6 and c.args[1][8]==2][-1]
  x,y,end_x,end_y=struct.unpack('<iiii',body[13:29]);self.assertNotEqual((x,y),(end_x,end_y))
  self.assertEqual(p.approach.call_args.args[1],p.attack_reach(mob))
 def test_weapon_classes_use_actual_normal_range_during_skill_cooldown(self):
  for job,skill,normal,point in ((1,81,28,650),(8,81,29,650),(9,86,28,225),(2,90,30,1000),(12,96,31,900)):
   with self.subTest(job=job):
    w,p=self.make(job);w.default_skill=normal;w.skills={skill:magic.spell()}
    rule=p.combat_skills.rules[skill]
    for slot,key in ((6,'left'),(9,'right'),(2,'body')):
     kind=rule[key][0][1]
     if kind!=-1:w.own.equipment[slot]=next(i for i,t in magic.GEAR.types.items() if t==kind)
    p.combat_skills.ready_at[skill]=106;w.entities[1000].x=w.own.x+point
    p.approach=Mock(return_value=None);p.tick(100)
    p.approach.assert_called_once();self.assertEqual(p.approach.call_args.args[1],p.attack_reach(w.entities[1000]))
 def test_ready_slash_keeps_its_long_range(self):
  w,p=self.make();w.entities[1000].x=w.own.x+650;p.approach=Mock(side_effect=AssertionError('unneeded approach'))
  p.tick(100);self.assertEqual(self.attack_skill(p),81);p.approach.assert_not_called()
 def test_native_cast_stop_wakes_with_live_target_without_waiting_next_action(self):
  w,p=self.make();p.tick(100);p.next_action=110;self.stop(w,p,100.1)
  self.assertTrue(p.wake_for_combat(100.1));p.tick(100.1)
  self.assertEqual(self.attack_skill(p),29);self.assertEqual(p.combat_skills.requests,1)
  self.assertAlmostEqual(p.summary()['combat_reaction']['last_cast_finish_to_next_request_seconds'],0)
 def test_stale_stop_does_not_cancel_current_cast(self):
  w,p=self.make();p.tick(100);p.next_action=110;self.stop(w,p,100.1,number=9999)
  self.assertFalse(p.wake_for_combat(100.1));self.assertTrue(p.fight_running(w.entities[p.target],100.1))
 def test_caster_uses_working_weapon_only_when_target_already_close(self):
  w,p=self.make(13);w.entities[1000].x=w.own.x+60;p.tick(100);self.stop(w,p,100.1)
  p.wake_for_combat(100.1);p.tick(100.1)
  self.assertEqual(self.attack_skill(p),36);self.assertEqual(p.combat_skills.requests,1)
 def test_caster_does_not_chase_into_melee_while_bolt_cools_down(self):
  w,p=self.make(13);w.entities[1000].x=w.own.x+650;p.combat_skills.ready_at[99]=106
  p.move_to=Mock(return_value=True);p.tick(100)
  self.assertIsNone(self.attack_skill(p));p.move_to.assert_not_called()
 def test_broken_unknown_weapon_or_dangerous_health_cannot_fill_cooldown(self):
  for mutation in ('broken','unknown','low_hp','no_default'):
   w,p=self.make(13);mob=w.entities[1000];mob.x=w.own.x+60
   if mutation=='broken':w.own.equipment_details[9]['endurance']=0
   if mutation=='unknown':w.own.equipment_details.clear()
   if mutation=='low_hp':w.own.values[1]=1000
   if mutation=='no_default':w.default_skill=None
   self.assertFalse(p.cooldown_weapon_attack(mob,100),mutation)
 def test_productive_normal_attack_is_not_restarted_during_cooldown(self):
  w,p=self.make();p.combat_skills.ready_at[81]=110;p.tick(100)
  for now in (100.3,100.6,100.9):
   w.own_hits[1000]=(now,False);p.tick(now)
  self.assertEqual(p.attacks,1);self.assertEqual(p.end_action_requests,0)
 def test_ready_spell_replaces_normal_attack_without_bypassing_cooldown(self):
  w,p=self.make();p.combat_skills.ready_at[81]=101;p.tick(100)
  w.own_hits[1000]=(100.9,False);p.tick(101.1)
  self.assertIsNotNone(p.pending_action);self.stop(w,p,101.2,state=128)
  p.flush_action(101.3);self.assertEqual(self.attack_skill(p),81)
 def test_dangerous_health_recovery_still_precedes_damage_skill(self):
  w,p=self.make();w.own.values[1]=100;p.tick(100)
  self.assertIsNone(self.attack_skill(p));self.assertEqual(p.combat_skills.requests,0)

class Camps129Tests(unittest.TestCase):
 def make(self):
  w,t,p=travel.Travel58Tests().make();w.own.values[0]=54
  t.regions.directory=BotDirectory();d=t.regions.directory
  d.update(t.name,1,'garner',w.own.position,54,100)
  routes=[dict(travel.Travel58Tests().plan(w),name='Zephyr',arrival_cm=[10000,10000]),
          dict(travel.Travel58Tests().plan(w),name='Isle of Chill',to_map='magicsea',arrival_cm=[20000,20000])]
  t.routes=lambda *a:routes
  t.regions.hunting_arrival_camps=lambda mp,pt:{1 if mp=='garner' else 2:((0,tuple(pt)),)}
  t.rate=lambda model,*a:100 if model==1 else 85
  p.learning=SimpleNamespace(last_progress_at=None)
  return w,t,p,d
 def test_crowded_preferred_island_yields_to_safe_empty_chill(self):
  w,t,p,d=self.make()
  for i in range(12):d.update('other'+str(i),i,'garner',(10000,10000),54,100)
  plan=t.choose(100,p);self.assertEqual(plan['to_map'],'magicsea')
  self.assertEqual(d.lookup(t.name,100)['hunt_destination']['point'],(20000,20000))
  self.assertEqual(t.confirmed,0);p.emit.assert_not_called()
 def test_incoming_departures_count_without_changing_positions(self):
  w,t,p,d=self.make()
  for i in range(12):
   name='incoming'+str(i);d.update(name,i,'garner',w.own.position,54,100)
   d.annotate(name,hunt_destination={'map':'garner','point':(10000,10000),'until':200})
  self.assertEqual(t.choose(100,p)['to_map'],'magicsea')
 def test_expired_presence_does_not_make_an_empty_island_crowded(self):
  w,t,p,d=self.make()
  for i in range(12):d.update('stale'+str(i),i,'garner',(10000,10000),54,0)
  self.assertIsNotNone(t.choose(100,p))
 def test_crowding_never_enables_a_dangerous_camp(self):
  w,t,p,d=self.make();t.rate=lambda model,*a:100 if model==1 else 0
  for i in range(12):d.update('other'+str(i),i,'garner',(10000,10000),54,100)
  self.assertEqual(t.choose(100,p)['to_map'],'garner')
 @classmethod
 def setUpClass(cls):
  def life(assets):
   obj=LifeItems(assets);obj.owner_shops=dict(obj.owner_shops or {},catalog_revision=60);return obj
  with patch('life.LifeItems',side_effect=life):cls.regions=Regions(ROOT/'assets',600)
 def test_chill_has_verified_reachable_ground_camps(self):
  sites=self.regions.hunting_extended_arrival_camps('magicsea',(237600,72500))
  self.assertTrue({562,563,667}.issubset(sites))
  nav=self.regions.nav('magicsea')
  for m,points in sites.items():
   self.assertEqual(self.regions.mob_knowledge.get(m)['territory'],0)
   self.assertTrue(all(nav.land_component(p)==nav.land_component((237600,72500)) and nav.combat_allowed(p) for _,p in points))

if __name__=='__main__':unittest.main()

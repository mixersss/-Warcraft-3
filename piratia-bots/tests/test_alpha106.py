"""Break idle-walking, pinned species and primary-spell procurement deadlocks."""
import struct
import unittest
from unittest.mock import Mock
import test_alpha43
import test_alpha76
from test_adventure import role
from test_pet_economy import item
from owner_services import OwnerServices
from farm_plan import HuntLearning


class FreshWalk106Tests(unittest.TestCase):
    def make(self):
        w,p=test_alpha76.Combat76Tests().policy()
        p.motion_anchor=w.own.position;p.motion_progress_at=1
        return w,p

    def test_idle_time_after_item_use_is_not_failed_movement(self):
        w,p=self.make();p.last_sent_kind=11
        self.assertTrue(p.move_to((w.own.x+200,w.own.y),100,use_portals=False))
        self.assertEqual(p.stuck,0);self.assertEqual(p.motion_progress_at,100)

    def test_real_previous_walk_obstruction_is_not_erased(self):
        w,p=self.make();p.last_sent_kind=1;p.stuck=5
        self.assertFalse(p.move_to((w.own.x+200,w.own.y),100,use_portals=False))
        self.assertEqual(p.stuck,5)

    def test_resuming_after_pose_does_not_change_position_or_rewards(self):
        w,p=self.make();p.last_sent_kind=21;before=(w.own.position,dict(w.own.values))
        p.move_to((w.own.x+200,w.own.y),100,use_portals=False)
        self.assertEqual((w.own.position,w.own.values),before)
        self.assertEqual(p.stuck,0)


class FarmCommit106Tests(unittest.TestCase):
    def make(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values.update({0:45,31:2000,33:500,34:700,35:100})
        p.search_goal=(w.own.x+1000,w.own.y);p.search_deadline=2000;p.clock=1000
        p.learning.last_progress_at=100;p.target=None
        return w,p

    def test_no_xp_for_five_minutes_releases_species_hold(self):
        w,p=self.make();self.assertFalse(p.hold_farm_models())
        p.clock=399;self.assertTrue(p.hold_farm_models())

    def test_actual_selected_fight_keeps_its_commitment(self):
        w,p=self.make();p.target=123
        self.assertTrue(p.hold_farm_models())

    def test_long_dry_walk_can_probe_another_safe_species(self):
        w,p=self.make();origin=w.own.position
        record={'level':44,'hp':1000,'attack_max':100,'base_xp':500,'defence':20,'territory':0,'drops':[]}
        p.region={'farms':{str(i):dict(record,points=[(origin[0]+i*500,origin[1])]) for i in range(1,5)}}
        p.local_hunting_region=lambda funding=False:p.region
        p.learning=HuntLearning('probe106');p.learning.record_progress(w.own,100)
        first=p.learning.choose(p.region,w.own,100,position=origin)
        self.assertEqual(len(first),3)
        new=p.farm_models()
        self.assertEqual(len(new),1);self.assertFalse(new.intersection(first))
        self.assertEqual(p.learning.idle_probes,1)

    def test_species_change_releases_destination_not_belonging_to_new_species(self):
        w,p=self.make();old=p.search_goal
        p.region={'farms':{'2':{'points':[(old[0]+10000,old[1])]}}}
        p.local_hunting_region=lambda funding=False:p.region;p.planned_models=Mock(return_value={2})
        p.farm_plan_key=(w.map,45,(1,));p.move_goal=old
        p.refresh_farm_plan()
        self.assertIsNone(p.search_goal);self.assertIsNone(p.move_goal)

    def test_valid_same_camp_is_preserved_when_species_change(self):
        w,p=self.make();old=p.search_goal
        p.region={'farms':{'2':{'points':[old]}}}
        p.local_hunting_region=lambda funding=False:p.region;p.planned_models=Mock(return_value={2})
        p.farm_plan_key=(w.map,45,(1,));p.move_goal=old
        p.refresh_farm_plan();self.assertEqual(p.search_goal,old)


class CombatService106Tests(unittest.TestCase):
    def make(self):
        w,t,p=test_alpha43.ShoppingTests().make(job=4,body=2)
        w.own.values.update({0:14,4:4,7:10});w.skills={241:{'level':3}}
        w.bag_capacity=48
        c=OwnerServices(w,role(4),{'npcs':[]},Mock())
        return w,c

    def test_two_failed_restore_requests_release_ordinary_book_pipeline(self):
        w,c=self.make()
        for now in (100,200):
            c.pending=('combat',214,(48,()),now)
            self.assertFalse(c.tick(now,Mock(),False))
        self.assertIsNone(c.need());self.assertEqual(c.combat_failures,2)
        self.assertTrue(c.summary()['ordinary_book_fallback']);self.assertNotIn(214,w.skills)

    def test_failed_menu_wait_is_bounded_too(self):
        w,c=self.make()
        for now in (100,200):
            c.context=(1,'combat',214,now);c.tick(now,Mock(),False)
        self.assertIsNone(c.need());self.assertEqual(c.combat_failures,2)

    def test_profession_is_not_disabled_by_failed_combat_service(self):
        w,c=self.make();c.combat_failures=2;w.own.values[0]=40
        self.assertEqual(c.need(),('profession',16))

    def test_first_restore_attempt_and_native_skill_confirmation_remain(self):
        w,c=self.make();self.assertEqual(c.need(),('combat',214))
        c.pending=('combat',214,(48,()),112);w.skills[214]={'level':1}
        self.assertFalse(c.tick(101,Mock(),False));self.assertEqual(c.confirmed,1)
        self.assertEqual(c.combat_failures,0)


class PrimaryBooks106Tests(unittest.TestCase):
    def make(self,job):
        w,t,p=test_alpha43.ShoppingTests().make(job=job,body=2 if job==4 else 3)
        t.role=role(job);w.own.values.update({0:14,4:job,7:10,8:50000})
        w.skills={};w.bag={0:item(1847,15),1:item(867,energy=1000)};w.bag_capacity=48
        t.hunting_debt=True;t.urgent_coral=lambda:False
        return w,t

    def test_diligence_book_is_required_before_lightning(self):
        w,t=self.make(4);t.critical_items()
        self.assertIn(3227,t.combat_items);self.assertIn(3227,t.required_purchases())

    def test_experience_debt_does_not_prevent_buying_diligence(self):
        w,t=self.make(4)
        self.assertEqual(t.choose_want(),(3227,1))
        self.assertEqual(w.own.values[8],50000) # Goal, not fabricated purchase.

    def test_bolt_book_keeps_essential_purchase_priority(self):
        w,t=self.make(5)
        self.assertEqual(t.choose_want(),(3208,1));self.assertIn(3208,t.combat_items)

    def test_later_optional_books_do_not_become_combat_essentials(self):
        w,t=self.make(4);w.skills={214:{'level':1},210:{'level':2}}
        t.critical_items();self.assertNotIn(3227,t.combat_items)


if __name__=='__main__':unittest.main()

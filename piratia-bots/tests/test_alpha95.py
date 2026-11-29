"""Long camp trips, safe tree shortcuts and fleet-wide static farm views."""
import math
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from regions import Regions
from navigation import Navigation
from route_search import RoutePending
import test_alpha92
import test_alpha76
import test_alpha51


class Camp95Tests(unittest.TestCase):
    def test_actual_nearby_camp_avoids_nine_hundred_metre_tree_detour_in_bounded_slices(self):
        nav=Navigation(Path(__file__).resolve().parents[1]/'assets/garner-navigation.json')
        nav.enable_incremental()
        start,goal=(103250,279350),(100250,279350)
        route=None
        for _ in range(16):
            nav.begin_turn()
            try:route=nav.path(start,goal)
            except RoutePending:pass
            self.assertLessEqual(nav.local.turn_expanded,512)
            if route:break
        self.assertTrue(route)
        self.assertLess(sum(math.dist(a,b) for a,b in zip(route,route[1:])),20000)
        self.assertTrue(all(nav.line_clear(a,b) for a,b in zip(route,route[1:])))
        self.assertEqual(nav.planning_stats()['bounded_detour_trials_pending'],0)

    def test_gun_training_uses_real_headshot_prerequisites_without_resetting_bow_skills(self):
        fixture=test_alpha51.GuideSkillTests()
        fixture.setUpClass()
        world,plan=fixture.make('sharpshooter_speed')
        bow_goals=tuple(tuple(g) for g in plan.guides['profiles']['sharpshooter_speed']['goals'])
        self.assertEqual(plan.goals(),bow_goals)
        world.item_types[783]=4;world.own.equipment[9]=783
        world.skills[90]={'level':4,'state':0}
        self.assertEqual(plan.goals()[0],(96,1))
        self.assertFalse(any(skill in (90,224) for skill,_ in plan.goals()))
        steps=plan.next_steps()
        self.assertEqual(steps[0]['goal_skill'],96)
        self.assertNotEqual(steps[0]['skill'],96) # A real prerequisite is still missing.
        self.assertEqual(world.skills[90],{'level':4,'state':0})
        world.own.values[7]=0
        self.assertEqual(plan.missing_books(),[])
        world.item_types[783]=3
        self.assertEqual(plan.goals(),bow_goals)

    def test_component_view_is_shared_but_rebuilt_after_region_revision(self):
        guide=Regions.__new__(Regions)
        guide.region_lock=threading.Lock();guide.component_regions={}
        nav=SimpleNamespace(land_component=Mock(side_effect=lambda p:1 if p[0]<10 else 2))
        original={'farms':{'1':{'points':[(1,1),(20,1)]},'2':{'points':[(30,1)]}}}
        first=guide.component_region(original,nav,1)
        for _ in range(400):self.assertIs(guide.component_region(original,nav,1),first)
        self.assertEqual(nav.land_component.call_count,3)
        self.assertEqual(first['farms'],{'1':{'points':[(1,1)]}})
        self.assertEqual(len(original['farms']['1']['points']),2)
        revised={'farms':{**original['farms'],'3':{'points':[(2,1)]}}}
        self.assertIn('3',guide.component_region(revised,nav,1)['farms'])
        self.assertEqual(guide.component_region(original,nav,2)['farms']['2']['points'],[(30,1)])

    def test_deadline_uses_checked_trip_length_once_without_sliding_forever(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        goal=(224550,278750)
        policy.search_goal=goal;policy.search_started=100;policy.search_deadline=145
        policy.nav.local.route_estimate=(policy.nav.cell(goal),120000)
        policy.move_to=Mock(return_value=True)
        policy.move_to_camp(goal,[goal],101,world.own.position)
        deadline=policy.search_deadline
        self.assertGreater(deadline,400)
        self.assertLessEqual(deadline,1000)
        policy.nav.local.route_estimate=(policy.nav.cell(goal),900000)
        policy.move_to_camp(goal,[goal],200,world.own.position)
        self.assertEqual(policy.search_deadline,deadline)
        policy.search_started=500;policy.search_deadline=545
        policy.move_to_camp(goal,[goal],501,world.own.position)
        self.assertEqual(policy.search_deadline,1400)

    def test_other_destination_estimate_does_not_extend_camp(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        goal=(224550,278750)
        policy.search_goal=goal;policy.search_started=100;policy.search_deadline=145
        policy.nav.local.route_estimate=(policy.nav.cell((225550,278750)),120000)
        policy.move_to=Mock(return_value=True)
        policy.move_to_camp(goal,[goal],101,world.own.position)
        self.assertEqual(policy.search_deadline,145)

    def test_tree_prefix_shortcut_preserves_lake_and_temporary_obstacle(self):
        with tempfile.TemporaryDirectory() as folder:
            nav=test_alpha92.Ground92Tests().grid(Path(folder))
            start,goal=(150,150),(550,150)
            route=nav.segment(start,goal)
            self.assertTrue(all(nav.line_clear(a,b) for a,b in zip(route,route[1:])))
            self.assertGreater(nav.local.route_estimate[1],math.dist(start,goal))
            nav.avoid_cell((3,4),100)
            self.assertFalse(nav.segment(start,goal))
            self.assertIsNone(nav.local.route_estimate)

    def test_bounded_shortcut_removes_long_tree_root_detour_without_crossing_wall(self):
        with tempfile.TemporaryDirectory() as folder:
            nav=test_alpha92.Ground92Tests().grid(Path(folder))
            # Checked tree path deliberately repeats the dry arm before the
            # sole opening. A straight line between endpoints crosses the wall.
            start,goal=(150,150),(550,150)
            arm=[(150,y*100+50) for y in range(1,5)]
            opening=[(x*100+50,450) for x in range(2,6)]
            tail=[(550,y*100+50) for y in range(3,0,-1)]
            path=arm+[arm[-2],arm[-1]]*20+opening+tail
            nav.path=Mock(return_value=path)
            route=nav.segment(start,goal)
            self.assertFalse(nav.line_clear(start,goal))
            self.assertTrue(all(nav.line_clear(a,b) for a,b in zip(route,route[1:])))
            self.assertLess(nav.local.route_estimate[1],(len(path)-1)*100)
            self.assertEqual(route[-1],goal)

"""Cold routes from Alpha91 and source-safe compiled ground connectivity."""
import base64
import json
import math
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from navigation import Navigation
from route_atlas import build,encode,RouteAtlas
from economy import role_for
import test_alpha76

ROOT=Path(__file__).resolve().parents[1]


class Ground92Tests(unittest.TestCase):
    def test_broken_optional_shop_cache_does_not_prevent_equipment_loading(self):
        import shutil
        from equipment import ItemCatalog
        from mechanics import MechanicsKnowledge
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('items.json','mechanics.json'):shutil.copy2(ROOT/'assets'/name,root/name)
            (root/'owner-city-shops.json').write_text('{broken optional cache')
            gear=ItemCatalog(root/'items.json');knowledge=MechanicsKnowledge(root/'mechanics.json')
            self.assertEqual(gear.gems['12']['bonus_per_level'],5)
            self.assertEqual(knowledge.stones[12]['bonus_per_level'],5)

    def test_installed_gem_rules_update_bot_knowledge_without_rewriting_baseline(self):
        import shutil
        import test_owner_shops
        from mechanics import MechanicsKnowledge
        from equipment import ItemCatalog
        from crafting import Crafting
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('items.json','mechanics.json'):shutil.copy2(ROOT/'assets'/name,root/name)
            overlay=test_owner_shops.overlay()
            overlay['gem_rules92']={'version':92,'multiplier':2,'all_wearables':True,
                'wearable_kinds':[*range(1,12),20,22,23,24,25,26,27,29]}
            (root/'owner-city-shops.json').write_text(json.dumps(overlay))
            knowledge=MechanicsKnowledge(root/'mechanics.json')
            gear=ItemCatalog(root/'items.json')
            self.assertEqual(knowledge.stones[12]['bonus_per_level'],10)
            self.assertEqual(gear.gems['12']['bonus_per_level'],10)
            self.assertIn(26,knowledge.stones[12]['compatible_item_kinds'])
            world=SimpleNamespace(own=SimpleNamespace(values={4:13}))
            controller=SimpleNamespace(gear=SimpleNamespace(types={281:26}),world=world,
                life=SimpleNamespace(owner_shops=overlay),knowledge=knowledge)
            self.assertEqual(Crafting.gem_choices(controller,SimpleNamespace(identity=281)),(1012,862))
            baseline=json.loads((root/'mechanics.json').read_text())
            self.assertEqual(baseline['stones']['12']['bonus_per_level'],5)

    def grid(self,root,connected=True):
        width,height=7,5
        cells=bytes(0 if x==3 and (y<4 or not connected) else 1
                    for y in range(height) for x in range(width))
        data={'map':'test','origin':[0,0],'width':width,'height':height,'waypoints':[],
              'walkable_zlib':base64.b64encode(zlib.compress(cells)).decode()}
        path=root/'test-navigation.json';path.write_text(json.dumps(data))
        nav=Navigation(path);parents,stats=build(cells,width,height,[(1,1)])
        (root/'test-routes92.json').write_text(json.dumps(encode(nav,parents,stats)))
        nav=Navigation(path);nav.enable_incremental();return nav

    def test_tree_walks_around_lake_without_diagonal_or_changed_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            nav=self.grid(Path(folder));before=nav.cells
            route=nav.route_atlas.path(nav,(1,1),(5,1))
            self.assertTrue(route);self.assertEqual(route[0],(150,150));self.assertEqual(route[-1],(550,150))
            self.assertTrue(any(nav.cell(point)[1]==4 for point in route))
            self.assertTrue(all(nav.line_clear(a,b) for a,b in zip(route,route[1:])))
            self.assertEqual(nav.cells,before)

    def test_disconnected_free_island_rejected_without_exhausting_astar(self):
        with tempfile.TemporaryDirectory() as folder:
            nav=self.grid(Path(folder),False);nav.begin_turn()
            self.assertFalse(nav.path((150,150),(550,150)))
            self.assertEqual(nav.planning_stats()['expanded_nodes'],0)

    def test_temporary_obstacle_is_checked_against_static_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            nav=self.grid(Path(folder));nav.avoid_cell((3,4),100)
            self.assertEqual(nav.route_atlas.path(nav,(1,1),(5,1)),())
            nav.begin_turn();self.assertFalse(nav.path((150,150),(550,150)))
            self.assertFalse(nav.free((3,4)))

    def test_mismatched_atlas_cannot_replace_map_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);nav=self.grid(root)
            path=root/'test-routes92.json';data=json.loads(path.read_text());data['source_sha256']='wrong'
            path.write_text(json.dumps(data));nav=Navigation(root/'test-navigation.json')
            self.assertIsNone(nav.route_atlas);self.assertEqual(nav.atlas_error,'ValueError')
            self.assertFalse(nav.free((3,1)))

    def test_owner_bot196_long_cold_exit_ready_in_first_decision(self):
        nav=Navigation(ROOT/'assets/garner-navigation.json');nav.enable_incremental();nav.begin_turn()
        start,goal=(224550,270350),(103250,265350)
        route=nav.path(start,goal)
        self.assertEqual((route[0],route[-1]),(start,goal))
        self.assertEqual(nav.planning_stats()['expanded_nodes'],0)
        self.assertTrue(all(nav.line_clear(a,b) for a,b in zip(route,route[1:])))
        short=nav.movement_segment(start,goal)
        self.assertLessEqual(sum(math.dist(a,b) for a,b in zip(short,short[1:])),2401)

    def test_owner_disconnected_shop_approach_stops_search_immediately(self):
        nav=Navigation(ROOT/'assets/garner-navigation.json');nav.enable_incremental();nav.begin_turn()
        start,goal=(224950,271450),(217550,276050)
        self.assertTrue(nav.free(nav.cell(start)));self.assertTrue(nav.free(nav.cell(goal)))
        self.assertFalse(nav.path(start,goal))
        self.assertEqual(nav.planning_stats()['expanded_nodes'],0)

    def test_seller_cohort_reduced_by_twenty_percent(self):
        self.assertEqual(sum(role_for(i)=='gem_seller' for i in range(1,401)),160)

    def test_town_walks_to_dry_interaction_margin_not_npc_centre(self):
        # Use the real Town controller with an already selected nearby shop.
        import test_life
        w,t=test_life.ShopTests().make()
        p=SimpleNamespace(nav=Mock(),move_to=Mock(return_value=True),position=lambda now:w.own.position,send=Mock(),stuck_return=None,activity=None)
        w.own.values[8]=10000;w.bag_ready=True;w.bag_capacity=48
        point=(w.own.x+600,w.own.y)
        t.wanted=(1847,5);t.target_shop={'position':point,'offers':[1847]}
        w.entities={w.own_id:w.own}
        p.nav.nearest=Mock(side_effect=lambda point,*args:tuple(point))
        p.move_to=Mock(return_value=True)
        self.assertTrue(t.tick(100,p,True,medical=True))
        endpoint=p.move_to.call_args.args[0]
        self.assertNotEqual(endpoint,point);self.assertLessEqual(math.dist(endpoint,point),220)


if __name__=='__main__':unittest.main()

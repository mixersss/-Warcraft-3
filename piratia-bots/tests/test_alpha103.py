"""Keep a paid hunting trial and carry fairy food instead of repeating city trips."""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from farm_plan import HuntLearning,FIELDS
import test_alpha76
import test_alpha43
import test_alpha100
import test_pet_economy
import test_alpha42
from economy import Economy


class PaidCamp103Tests(unittest.TestCase):
    def make(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.x,w.own.y=0,0
        p.hunt_travel=SimpleNamespace(preferred_model=267,plan=None,site_until=1000,
            site_arrival=('garner',100),site_camp=('garner',267,((10000,0),)))
        p.learning.last_progress_at=100
        return w,p

    def test_real_forward_approach_keeps_paid_model_past_old_ninety_seconds(self):
        w,p=self.make()
        self.assertEqual(p.travel_farm_preference(110),267)
        for now in (140,180,220,260,300,340,380):
            w.own.x+=300
            self.assertEqual(p.travel_farm_preference(now),267)
        self.assertIsNone(p.travel_farm_preference(401)) # Absolute approach bound.

    def test_no_physical_progress_does_not_extend_trip_forever(self):
        w,p=self.make();p.travel_farm_preference(110)
        self.assertIsNone(p.travel_farm_preference(191))

    def test_actual_camp_arrival_gets_its_own_bounded_trial(self):
        w,p=self.make();p.travel_farm_preference(110)
        w.own.x=8000
        self.assertEqual(p.travel_farm_preference(240),267)
        self.assertEqual(p.travel_farm_preference(320),267)
        self.assertIsNone(p.travel_farm_preference(331))

    def test_map_change_and_pending_native_trip_do_not_reuse_old_trial(self):
        w,p=self.make();p.hunt_travel.plan={'pending':'native arrival'}
        self.assertIsNone(p.travel_farm_preference(110))
        p.hunt_travel.plan=None;w.map='magicsea'
        self.assertIsNone(p.travel_farm_preference(111))


class FairyStock103Tests(unittest.TestCase):
    def test_wealthy_advanced_actor_stocks_twenty_without_fabricating_food(self):
        w,c,p=test_pet_economy.FairyTests().make()
        w.own.values.update({0:55,8:1000000})
        w.bag={1:test_pet_economy.item(232),2:test_pet_economy.item(2312,3)}
        before=copy.deepcopy(w.bag)
        with patch.object(c.life,'owner_shops',{'catalog_revision':60,'fresh_fairies':True}):
            goal=next(g for g in c.purchase_goals() if g[0]==2312)
        self.assertEqual(goal[:2],(2312,17))
        self.assertEqual(c.summary()['food_stock_target'],20)
        self.assertEqual(w.bag,before);p.emit.assert_not_called()

    def test_young_or_poor_actor_keeps_existing_six_unit_goal(self):
        w,c,p=test_pet_economy.FairyTests().make()
        self.assertEqual(c.food_stock_target(),6)
        w.own.values.update({0:55,8:100})
        self.assertEqual(c.food_stock_target(),6)

    def test_nearby_food_refill_survives_optional_debt_but_cannot_create_remote_trip(self):
        w,t,p=test_alpha43.ShoppingTests().make(job=1,body=1)
        _,c,_=test_pet_economy.FairyTests().make();c.world=w;t.petcare=c
        w.own.values.update({0:55,8:1000000})
        w.bag={1:test_pet_economy.item(232),2:test_pet_economy.item(2312,3)}
        t.combat_supply_required=Mock(return_value=False)
        t.spend_limit=Mock(return_value=100000)
        t.nearby_supplier=Mock(return_value=True)
        t.service_budget.defer(100,w.own)
        self.assertEqual(t.nearby_maintenance(p,101),(2312,17))
        self.assertIn(2312,t.required_purchases())
        t.nearby_supplier.return_value=False
        self.assertIsNone(t.nearby_maintenance(p,101))


class XPEvidence103Tests(unittest.TestCase):
    def make(self):
        l=HuntLearning('zero-xp-evidence')
        l.rows={'1':dict(observed_level=55,level_wins=10,level_seconds=100,level_xp=10000),
                '2':dict(observed_level=55,level_wins=20,level_seconds=200,level_xp=0)}
        return l,{'farms':{'1':{},'2':{}}}

    def test_old_zero_xp_history_requires_fresh_trials_before_veto(self):
        l,region=self.make()
        self.assertEqual(l.inefficient(region,{1,2},55),set())
        l.session_wins[55,2]=1
        self.assertEqual(l.inefficient(region,{1,2},55),set())
        l.session_wins[55,2]=2
        self.assertEqual(l.inefficient(region,{1,2},55),{2})

    def test_real_positive_history_keeps_its_efficiency_comparison(self):
        l,region=self.make();l.rows['2']['level_xp']=100
        self.assertEqual(l.inefficient(region,{1,2},55),{2})

    def test_first_fresh_win_rebuilds_only_unproven_xp_bucket(self):
        w=test_alpha100.world();w.own.values.update({0:55,15:1000})
        l=HuntLearning('old-zero')
        row=dict.fromkeys(FIELDS,0)
        row.update(wins=100,seconds=10000,hp_cost=5,gold=400,observed_level=55,
                   level_wins=100,level_seconds=10000,level_xp=0,dry_wins=80)
        l.rows['103']=row
        l.begin(w,w.entities[456],100);w.own.values[15]=1100
        before=dict(w.own.values);l.finish(w,110,'win')
        self.assertEqual((row['wins'],row['seconds'],row['gold'],row['hp_cost']),(101,10010,400,5))
        self.assertEqual((row['level_wins'],row['level_seconds'],row['level_xp'],row['dry_wins']),(1,10,100,0))
        self.assertEqual(w.own.values,before)


class AssetCopies103Tests(unittest.TestCase):
    def test_cached_skill_and_economy_tables_remain_private_to_each_bot(self):
        w,p=test_alpha42.MagicTests().make()
        w2,p2=test_alpha42.MagicTests().make()
        before=copy.deepcopy(p2.combat_skills.rules[99])
        p.combat_skills.rules[99]['synthetic_test_field']=999
        self.assertEqual(p2.combat_skills.rules[99],before)
        first=Economy('first',ROOT/'assets');second=Economy('second',ROOT/'assets')
        before=copy.deepcopy(second.data)
        first.data['synthetic_test_field']=999
        self.assertEqual(second.data,before)


if __name__=='__main__':unittest.main()

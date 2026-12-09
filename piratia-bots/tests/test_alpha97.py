"""XP-first40+ priorities, safe camps and NPC income versus gem stalls."""
import random
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from economy import Economy,role_for
from farm_plan import HuntLearning
from repairs import Repairs
import test_alpha76
import test_alpha18
import test_alpha44
from town import Town
from regions import Regions

ROOT=Path(__file__).resolve().parents[1]


class Leveling97Tests(unittest.TestCase):
    def test_confirmed_intermediate_arrival_is_progress_for_watchdog(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        policy.hunt_travel=SimpleNamespace(confirmed=0,busy=False,mine_approach=lambda:False,ticket_recovery=None)
        policy.progress_monitor.fast_tick(100,policy)
        policy.hunt_travel.confirmed=1
        policy.progress_monitor.fast_tick(300,policy)
        self.assertEqual(policy.progress_monitor.work_since,300)
        self.assertEqual(policy.progress_monitor.recoveries,0)

    def test_ticket_recovery_watchdog_protection_is_bounded(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        policy.hunt_travel=SimpleNamespace(confirmed=0,busy=False,mine_approach=lambda:False,
                                          ticket_recovery=('owned ticket',100,(100,200),290))
        policy.resting=True
        policy.progress_monitor.fast_tick(100,policy)
        policy.progress_monitor.fast_tick(300,policy)
        self.assertEqual(policy.progress_monitor.recoveries,0)
        policy.progress_monitor.fast_tick(401,policy)
        self.assertEqual(policy.progress_monitor.recoveries,1)

    def test_shared_camp_choices_exclude_city_safe_zone_points(self):
        regions=Regions.__new__(Regions)
        regions.region_lock=threading.Lock();regions.component_regions={}
        nav=SimpleNamespace(land_component=lambda p:1,combat_allowed=lambda p:p!=(100,100))
        source={'farms':{'1':{'points':[(100,100),(200,200)]}}}
        actual=regions.component_region(source,nav,1)
        self.assertEqual(actual['farms']['1']['points'],[(200,200)])
        self.assertEqual(source['farms']['1']['points'],[(100,100),(200,200)])

    def test_needed_repair_money_allows_one_bank_income_audit_during_forced_xp(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        policy.bank=SimpleNamespace(patchouli_audited=False)
        policy.supply_funding_goal=5500;policy.started=0
        self.assertFalse(policy.bank_income_audit_due(800))
        self.assertTrue(policy.bank_income_audit_due(1000))
        policy.bank.patchouli_audited=True
        self.assertFalse(policy.bank_income_audit_due(1000))
        policy.supply_funding_goal=0
        self.assertFalse(policy.bank_income_audit_due(2000))

    def test_cash_scrolls_are_not_banked_and_old_banked_stacks_can_be_recovered(self):
        world,send,market,policy,bank=test_alpha44.BankTests().make()
        market.gem_only=True
        fixture=test_alpha18.VendorTests()
        world.bag={0:fixture.item(684,3),1:fixture.item(1092,2),2:fixture.item(1000,4)}
        self.assertFalse(any(item.identity in (684,1092,1000) for _,item,_ in bank.candidates(policy)))
        stored={0:fixture.item(684,3),1:fixture.item(1092,2),2:fixture.item(1000,4)}
        self.assertEqual({item.identity for _,item,_ in bank.candidates(policy,stored)},{684,1092,1000})

    def test_55_equipment_goal_prefers_current_affordable_tier_with_working_reserve(self):
        town=Town.__new__(Town)
        town.world=SimpleNamespace(own=SimpleNamespace(values={0:55,8:900000}),bag={},bag_capacity=48)
        town.world.own.model=1;town.world.own.equipment={}
        town.equipment_choices_key=None;town.equipment_goal_scans=town.equipment_goal_cache_hits=0
        town.life=SimpleNamespace(owner_shops={'catalog_revision':60},prices={10:50000,20:450000},
                                 equipment_goals={'items':{'10':{'level':35},'20':{'level':55}}})
        town.gear=SimpleNamespace(compatible=lambda *a:True,upgrade=lambda *a:(1,))
        self.assertEqual(town.equipment_goal(),20)
        town.world.own.values[8]=60000
        self.assertEqual(town.equipment_goal(),10)
        town.world.own.values[8]=1000
        self.assertEqual(town.equipment_goal(),20) # Save for an appropriate tier.

    def test_scrolls_are_npc_income_but_active_mission_materials_stay_protected(self):
        fixture=test_alpha18.VendorTests();world,vendor,policy=fixture.make()
        vendor.sell_surplus_loot=True;vendor.sell_patchouli=True
        vendor.junk.update({684:{},1092:{}})
        world.bag={0:fixture.item(684,3),1:fixture.item(1092,2),2:fixture.item(1000,4)}
        policy.market=SimpleNamespace(protected=lambda p:{684,1092,1000},gem_ids=lambda:set(),
                                     catalog=SimpleNamespace(curated_mode=False))
        self.assertEqual({i for _,i,_ in vendor.choices(policy)},{684,1092,1000})
        policy.story=SimpleNamespace(needed_items=lambda:{684})
        self.assertEqual({i for _,i,_ in vendor.choices(policy)},{1092,1000})

    def test_40plus_converts_craft_to_xp_but_preserves_trade_shift(self):
        e=Economy('same saved bot',ROOT/'assets');e.cycle=0;e.offset=0
        e.stages=[('craft',600),('trade',600),('progression',600)]
        world=SimpleNamespace(own=SimpleNamespace(values={0:55,4:12}))
        self.assertEqual(e.phase(world,100),'progression')
        self.assertEqual(e.phase(world,700),'trade')
        self.assertEqual(sum(role_for(i)=='gem_seller' for i in range(1,401)),160)

    def test_all_five_tiers_keep_safe_targets_and_reject_suicidal_camp(self):
        for level in (40,50,60,70,80):
            own=SimpleNamespace(values={0:level,4:9,31:2000,33:500,34:700,35:100,44:600},equipment={})
            safe={'level':level,'hp':1000,'attack_max':110,'defence':20,'base_xp':500,'points':[(2000,1000)]}
            dangerous=dict(safe,hp=5000,attack_max=1800)
            region={'farms':{'1':safe,'2':dangerous}}
            learning=HuntLearning('safe saved actor')
            self.assertEqual(learning.choose(region,own,1,position=(1000,1000)),{1})
            self.assertEqual(learning.admissible(region,own,2),{1})

    def test_opportunity_flag_does_not_replace_committed_camp_plan(self):
        own=SimpleNamespace(values={0:55,4:12,31:2000,33:500,34:700,35:100},equipment={})
        farm={'level':53,'hp':1000,'base_xp':500,'attack_max':110,'points':[(2000,1000)]}
        region={'farms':{'1':farm}}
        learning=HuntLearning('commit')
        first=learning.choose(region,own,1)
        learning.rng=Mock()
        self.assertEqual(learning.choose(region,own,200,fallback=True,hold=True),first)
        learning.rng.random.assert_not_called()
        learning.avoid[1]=1000
        self.assertEqual(learning.choose(region,own,201,hold=True),set())

    def test_armour_repair_is_included_in_funding_goal(self):
        repair=Repairs.__new__(Repairs);repair.budget_preflight=True
        repair.weapon_funding_target=Mock(return_value=0)
        repair.candidates=Mock(return_value=[(1,3),(2,4)])
        repair.estimated_fee=lambda key:5400 if key==(1,3) else 100
        self.assertEqual(repair.maintenance_funding_target(),5500)

    def test_optional_story_does_not_interrupt_40plus_xp(self):
        world,policy=test_alpha76.Combat76Tests().policy()
        world.own.values[0]=40;policy.mandatory_work=Mock(return_value=False)
        callback=Mock(return_value=True)
        feature=SimpleNamespace(context=None,pending=None)
        self.assertFalse(policy.task('story',feature,callback,100))
        callback.assert_not_called()

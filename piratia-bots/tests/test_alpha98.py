"""Broken-primary report57 replay; no movement-to-mob without a usable attack."""
import copy
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from inventory import BagItem
from equipment import Equipment
from weapon_recovery import WeaponRecovery
import test_alpha11
import test_alpha76


class Weapon98Tests(unittest.TestCase):
    def make(self):
        world,policy=test_alpha76.Combat76Tests().policy(1)
        world.own.values.update({0:28,4:1,1:942,31:942,8:194});world.own.model=1
        bad=BagItem(2,1,49,10000,3050,3050,0,False,(2000000000,0),((34,63),(35,78),(30,3),(0,0),(0,0)))
        good=BagItem(10,1,6500,10000,3030,3030,0,True,(2000000000,0),((34,51),(35,63),(29,3),(0,0),(0,0)))
        def detail(i):return {k:copy.deepcopy(getattr(i,k)) for k in i.__dataclass_fields__}
        world.own.equipment={9:2,6:10};world.own.equipment_details={9:detail(bad),6:detail(good)}
        world.bag_ready=True;world.bag_disabled=False;world.bag_capacity=48
        world.bag={0:test_alpha11.item(3388)};world.default_skill=0
        recovery=WeaponRecovery(world,test_alpha11.CATALOG)
        controller=SimpleNamespace(sequence=7,emit=Mock(),transaction_busy=lambda:False,
            drop_target=Mock(),clear_zone=Mock(),pending_action=None,flush_action=Mock())
        return world,policy,recovery,controller,bad,good,detail

    def test_three_native_steps_wait_for_bag_equipment_and_default_attack(self):
        w,p,r,c,bad,good,detail=self.make();before=copy.deepcopy(w.own.values)
        self.assertTrue(r.tick(100,c));self.assertEqual(w.own.equipment[9],2)
        self.assertEqual(c.emit.call_args.args[0],struct.pack('>IIBBh',w.own_id,7,10,9,1))
        self.assertTrue(r.tick(101,c));self.assertEqual(c.emit.call_count,1)
        w.own.equipment.pop(9);w.own.equipment_details.pop(9);w.bag[1]=bad
        r.tick(102,c)
        self.assertEqual(c.emit.call_args.args[0],struct.pack('>IIBBh',w.own_id,7,10,6,2))
        w.own.equipment.pop(6);w.own.equipment_details.pop(6);w.bag[2]=good
        r.tick(103,c)
        self.assertEqual(c.emit.call_args.args[0],struct.pack('>IIBhh',w.own_id,7,11,2,-1))
        w.own.equipment[9]=10;w.own.equipment_details[9]=detail(good);w.bag.pop(2)
        r.tick(104,c);self.assertTrue(r.busy);self.assertEqual(r.confirmed,0)
        w.default_skill=30;r.tick(105,c)
        self.assertFalse(r.busy);self.assertEqual(r.confirmed,1)
        self.assertEqual(w.bag[1],bad);self.assertEqual(w.own.values,before)

    def test_occupied_reserved_slot_never_overwrites_an_item(self):
        w,p,r,c,bad,good,detail=self.make();r.tick(100,c)
        w.own.equipment.pop(9);w.bag[1]=bad;w.bag[2]=test_alpha11.item(1640)
        r.tick(101,c)
        self.assertFalse(r.busy);self.assertEqual(c.emit.call_count,1)
        self.assertEqual(w.bag[2].identity,1640);self.assertEqual(w.own.equipment[6],10)

    def test_timeout_keeps_owned_items_and_does_not_spam(self):
        w,p,r,c,bad,good,detail=self.make();r.tick(100,c);r.tick(121,c)
        self.assertFalse(r.busy);self.assertEqual(r.timeouts,1)
        self.assertFalse(r.tick(122,c));self.assertEqual(c.emit.call_count,1)
        self.assertEqual(w.own.equipment,{9:2,6:10})

    def test_pending_move_stop_is_flushed_before_waiting_for_unfix(self):
        w,p,r,c,bad,good,detail=self.make();r.tick(100,c)
        c.pending_action=('native action waiting for stop',)
        r.tick(101,c);c.flush_action.assert_called_once_with(101)
        self.assertEqual(c.emit.call_count,1)

    def test_marker_full_bag_and_inflight_trade_are_not_recovery_candidates(self):
        for case in ('marker','full','trade'):
            w,p,r,c,*_=self.make()
            if case=='marker':w.own.equipment[6]=9999
            elif case=='full':w.bag_capacity=2
            else:c.transaction_busy=lambda:True
            self.assertFalse(r.tick(100,c));c.emit.assert_not_called()

    def test_default_zero_does_not_approach_or_send_attack(self):
        w,p,r,c,*_=self.make();p.equipment=None
        p.approach=Mock(side_effect=AssertionError('must not approach with attack0'))
        p.tick(100)
        self.assertIsNone(p.target);self.assertEqual(p.attacks,0)
        self.assertIn('нет рабочей атаки',p.mode);p.approach.assert_not_called()

    def test_known_broken_primary_buys_affordable_sword_and_equips_it_urgently(self):
        import random
        from town import Town
        from test_pet_economy import LIFE,item
        w,p,r,c,*_=self.make()
        w.own.equipment.pop(6);w.own.equipment_details.pop(6)
        w.bag={0:item(1847,10),1:item(4602,2),3:item(1848,10)}
        town=Town(w,LIFE,test_alpha11.CATALOG,{},random.Random(1),w.own.position)
        self.assertTrue(town.combat_supply_required())
        self.assertEqual(town.choose_want(),(8,1))
        self.assertLessEqual(LIFE.prices[8],town.spend_limit(8))
        w.bag[2]=test_alpha11.item(8)
        self.assertFalse(town.combat_supply_required())
        e=Equipment(w,test_alpha11.CATALOG,Mock());e.progression_first=True
        p.local_combat_ready=Mock(return_value=True)
        self.assertTrue(e.tick(100,p))
        self.assertEqual(e.pending[0],8)
        self.assertEqual(w.own.equipment[9],2) # Only a native receipt may equip the new sword.

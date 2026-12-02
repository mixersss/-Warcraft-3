"""Regressions for lost weapons, successful city loops and delayed reactions."""
import copy
import struct
import sys
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from classic_wire import Reader,ProtocolError
from world import skip_look
from inventory import BagItem
from service_budget import ServiceBudget
from auxiliary_work import AuxiliaryWork
import test_alpha42
import test_alpha43
import test_alpha76


def look(sync,items):
    result=struct.pack('>BHBH',sync,3,0,2000)
    for slot in range(10):
        item=items.get(slot)
        if item is None:result+=b'\0\0';continue
        identity,energy=item
        result+=struct.pack('>H',identity)
        result+=(struct.pack('>HHB',19,energy,1) if sync else
                 struct.pack('>HHHHHBBB',1,20,20,energy,100,0,1,0))
    return result


class Appearance99Tests(unittest.TestCase):
    def test_numeric_boot_update_preserves_staff_and_real_bolt_attack(self):
        w,p=test_alpha42.MagicTests().make(job=13)
        full=look(0,{2:(372,0),3:(559,0),4:(641,0),9:(97,0)})
        skip_look(Reader(full),w.own.equipment,w.own.equipment_details)
        packet=struct.pack('>IIB',w.own_id,9,5)+look(1,{4:(641,0)})
        w.observe(508,packet)
        self.assertEqual(len(w.own.equipment),4)
        self.assertEqual(w.own.equipment_details[9]['max_endurance'],20)
        p.tick(100)
        self.assertEqual(test_alpha42.MagicTests().last_skill(p),99)
        self.assertEqual(w.own.values[2],200) # Only a native response can spend SP.

    def test_partial_coral_charge_keeps_other_corals_and_forge_metadata(self):
        equipment={};details={}
        skip_look(Reader(look(0,{5:(817,100),6:(635,100),7:(867,100),9:(97,0)})),equipment,details)
        details[9]['parameters']=(3000000000,0)
        skip_look(Reader(look(1,{7:(867,96)})),equipment,details)
        self.assertEqual(details[7]['energy'],96)
        self.assertEqual(details[7]['max_energy'],100)
        self.assertEqual(details[6]['energy'],100)
        self.assertEqual(details[9]['parameters'],(3000000000,0))
        self.assertEqual(len(equipment),4)

    def test_full_switch_removes_truly_unequipped_staff(self):
        equipment={9:97};details={9:{'identity':97}}
        skip_look(Reader(look(0,{4:(641,0)})),equipment,details)
        self.assertNotIn(9,equipment);self.assertNotIn(9,details)

    def test_truncated_numeric_update_is_transactional(self):
        equipment={4:641,9:97};details={4:{'identity':641,'energy':0},9:{'identity':97}}
        before=copy.deepcopy((equipment,details))
        with self.assertRaises(ProtocolError):
            skip_look(Reader(look(1,{4:(641,7)})[:-1]),equipment,details)
        self.assertEqual((equipment,details),before)


class Maintenance99Tests(unittest.TestCase):
    def test_actual_ansil_seller_has_a_reachable_approach_despite_blocked_centre(self):
        from navigation import Navigation
        nav=Navigation(ROOT/'assets/garner-navigation.json')
        w,t,_=test_alpha43.ShoppingTests().make(job=1,body=1)
        w.own.x,w.own.y=219400,271050
        t.life=SimpleNamespace(services={'shops':{'garner':[{'position':(219250,271050),'offers':[123]}]}})
        self.assertFalse(nav.land_component((219250,271050)))
        self.assertTrue(t.nearby_supplier(SimpleNamespace(nav=nav,position=lambda now:w.own.position),123,100))

    def test_successful_different_purchases_do_not_renew_city_budget(self):
        w,t,_=test_alpha43.ShoppingTests().make(job=1,body=1)
        w.own.values.update({0:45,15:1000,8:1000000})
        for n,identity in enumerate((276,277,278)):
            t.service_budget.begin(100,w.own);t.optional_purchase=True
            t.pending=(identity,0,w.own.values[8]+5000,110+n)
            w.bag[10+n]=BagItem(identity,1,0,0,0,0,0,True)
            self.assertTrue(t.tick(101+n,SimpleNamespace(),False))
            self.assertIsNone(t.pending)
        self.assertFalse(t.optional_allowed(104))
        w.own.values[8]-=10000 # Spending money is not earned XP.
        self.assertFalse(t.optional_allowed(500))
        w.own.values[15]+=100
        self.assertTrue(t.optional_allowed(501))
        self.assertEqual(t.confirmed,3)

    def test_expired_visit_does_not_cancel_paid_confirmation(self):
        w,t,_=test_alpha43.ShoppingTests().make(job=1,body=1)
        w.own.values.update({0:45,15:1000})
        t.service_budget.begin(100,w.own);t.optional_allowed(191)
        t.pending=(276,0,w.own.values[8],220)
        self.assertTrue(t.tick(200,SimpleNamespace(),False))
        self.assertIsNotNone(t.pending)
        self.assertIn(1847,t.required_purchases())
        self.assertIn(4602,t.required_purchases())

    def test_time_alone_cannot_unlock_another_unproductive_visit(self):
        own=SimpleNamespace(values={0:50,15:1000,8:2000000})
        b=ServiceBudget();b.begin(100,own)
        self.assertFalse(b.allowed(191,own));self.assertFalse(b.allowed(10000,own))
        own.values[15]=900 # Death must not count as progress.
        self.assertFalse(b.allowed(10001,own))
        own.values[0]=51;self.assertTrue(b.allowed(10002,own))


class Reaction99Tests(unittest.TestCase):
    def test_slow_auxiliary_stage_yields_before_another_and_preserves_fairness(self):
        now=[100.0];called=[]
        q=AuxiliaryWork(clock=lambda:now[0],cpu=lambda:0)
        def slow():called.append('slow');now[0]+=9
        jobs={n:(lambda n=n:called.append(n)) for n in q.PERIODS}
        jobs['cooperation']=slow
        q.run(jobs)
        self.assertEqual(called,['slow'])
        for _ in range(6):now[0]+=1;q.run(jobs,combat=True)
        self.assertTrue({'contacts','attributes','social','dialogue','public_chat'}<=set(called))
        self.assertEqual(q.summary()['stages']['cooperation']['max_seconds'],9)

    def test_pacing_does_not_create_threads_or_run_every_stage_during_a_fight(self):
        now=[0.0];q=AuxiliaryWork(clock=lambda:now[0],cpu=lambda:0)
        jobs={n:Mock() for n in q.PERIODS}
        q.run(jobs,combat=True)
        self.assertEqual(sum(f.call_count for f in jobs.values()),1)
        for _ in range(6):q.run(jobs,combat=True)
        self.assertTrue(all(f.call_count==1 for f in jobs.values()))


class Watchdog99Tests(unittest.TestCase):
    def test_walking_in_circles_and_money_changes_do_not_mask_missing_xp(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values.update({0:45,15:1000})
        p.search_goal=(224000,278000);p.search_started=100;p.search_deadline=1000
        p.move_goal=p.search_goal
        for now in (100,150,200,250,300):
            w.own.x+=120 if now%100==0 else -120
            w.own.values[8]=now
            p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)
        self.assertIsNone(p.search_goal)

    def test_real_progress_towards_camp_is_not_interrupted(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values.update({0:45,15:1000})
        p.search_goal=(w.own.x+5000,w.own.y);p.search_started=100;p.search_deadline=1000
        p.move_goal=p.search_goal
        for now in (100,140,180,220,260,300):
            w.own.x+=300;p.progress_monitor.fast_tick(now,p)
        self.assertEqual(p.progress_monitor.recoveries,0)


class ProgressReport99Tests(unittest.TestCase):
    def test_stale_snapshots_and_stalls_are_distinguished_from_earned_levels(self):
        from show_leveling import collect
        base={'bot_index':1,'version':'test','time_utc':'2026-12-02T00:00:00+00:00',
              'hunt':{'world':{'level':51,'gold':100,'map':'garner'},'state':'test',
                      'hunting_learning':{'session_xp_net':-10,'session_xp_per_minute':-1,
                                          'seconds_without_xp':600},'observed_deaths_with_own_hit':1},
              'progression':{'level':51,'start_level':50},
              'market':{'active_confirmed':True,'state':'selling'}}
        from datetime import datetime
        stamp=datetime.fromisoformat(base['time_utc']).timestamp()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'bot-report-01.json';path.write_text(json.dumps(base))
            a=collect(folder,stamp+60)[0];b=collect(folder,stamp+600)[0]
        self.assertTrue(a['fresh']);self.assertFalse(b['fresh'])
        self.assertTrue(a['confirmed_stall']);self.assertEqual(a['xp_net'],-10)
        self.assertEqual(a['earned_levels_this_session'],1)

    def test_active_stall_is_preserved_without_xp(self):
        w,p=test_alpha76.Combat76Tests().policy()
        p.market=SimpleNamespace(busy=True)
        p.progress_monitor.fast_tick(100,p);p.progress_monitor.fast_tick(1000,p)
        self.assertEqual(p.progress_monitor.recoveries,0)


if __name__=='__main__':unittest.main()

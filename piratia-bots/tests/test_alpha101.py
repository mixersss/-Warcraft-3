"""Required hunt tickets must not be starved by the walking camp they replace."""
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from classic_wire import sequence
import test_alpha76
import test_alpha43
import test_alpha35
import test_travel58
from test_dialogue50 import fixture,incoming
import test_alpha99_fix01
from test_mechanics import item


class TicketPriority101Tests(unittest.TestCase):
    def policy(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values.update({0:48,4:13,8:1000000})
        p.camp_route_active=Mock(return_value=True);p.hunt_before_errands=Mock(return_value=True)
        p.local_combat_ready=Mock(return_value=True)
        trip=SimpleNamespace(plan={'kind':'ticket','returning':False},
                             purchase_goals=lambda:[(999,1,'required ticket')],settling_site=lambda *a:False)
        feature=SimpleNamespace(context=None,pending=None,wanted=(999,1),hunt_travel=trip,
            combat_items=set(),critical_items=lambda:[],combat_supply_required=lambda:False,
            life=SimpleNamespace(prices={999:500}),nearby_maintenance=lambda *a:None,
            nearby_fairy_fruit=lambda *a:None,nearby_xp_boost=lambda *a:None)
        p.hunt_travel=trip
        return w,p,feature

    def test_committed_walk_local_mob_and_optional_pause_do_not_block_required_ticket(self):
        w,p,t=self.policy();p.task_budget.paused['town']=1000
        callback=Mock(return_value=True)
        self.assertTrue(p.task('town',t,callback,100));callback.assert_called_once()

    def test_real_current_fight_still_precedes_ticket_shopping(self):
        w,p,t=self.policy()
        target=SimpleNamespace(alive=True);w.entities[999]=target;p.target=999
        callback=Mock(return_value=True)
        self.assertFalse(p.task('town',t,callback,100));callback.assert_not_called()

    def test_without_required_trip_city_errands_still_yield_to_camp(self):
        w,p,t=self.policy();p.hunt_travel.plan=None;t.hunt_travel.purchase_goals=lambda:[]
        callback=Mock(return_value=True)
        self.assertFalse(p.task('town',t,callback,100));callback.assert_not_called()

    def test_healthy_equipped_bot_buys_missing_trip_ticket_before_filling_apple_stock(self):
        w,t,_=test_alpha43.ShoppingTests().make(job=1,body=1)
        w.own.values.update({0:45,8:1000000,1:1000,31:1000})
        t.hunt_travel=SimpleNamespace(plan={'kind':'ticket'},purchase_goals=lambda:[(4602,1,'required')])
        t.combat_supply_required=lambda:False;t.healing_supply_goal=lambda:None
        self.assertEqual(t.choose_want(),(4602,1))


class ProcurementClock101Tests(unittest.TestCase):
    def make(self):
        w,c,p=test_travel58.Travel58Tests().make()
        c.plan=dict(test_travel58.Travel58Tests().plan(w,'ticket'),item_id=999)
        c.target_started=100;p.town=SimpleNamespace(wanted=(999,1))
        return w,c,p,[(999,1,'required')]

    def test_actual_supplier_approach_can_outlast_old_two_minute_deadline(self):
        w,c,p,missing=self.make()
        self.assertFalse(c.purchase_expired(100,p,missing))
        for now in (180,250,330):
            w.own.x+=300;self.assertFalse(c.purchase_expired(now,p,missing))
        self.assertTrue(c.purchase_expired(400,p,missing)) # Hard five-minute bound.

    def test_unrelated_city_walking_does_not_extend_procurement(self):
        w,c,p,missing=self.make();p.town.wanted=(1847,15)
        c.purchase_expired(100,p,missing);w.own.x+=1000
        self.assertTrue(c.purchase_expired(220,p,missing))

    def test_absence_of_supplier_progress_remains_bounded(self):
        w,c,p,missing=self.make()
        self.assertFalse(c.purchase_expired(219,p,missing))
        self.assertTrue(c.purchase_expired(220,p,missing))

    def test_abort_discards_old_procurement_clock(self):
        w,c,p,missing=self.make();c.purchase_expired(150,p,missing)
        c.abort(160,'test');self.assertIsNone(c.purchase_clock)


class MovementStop101Tests(unittest.TestCase):
    def test_multivertex_stop_reports_final_position_not_old_route_origin(self):
        w,p=test_alpha35.StoppedMovementTests().policy()
        origin=w.own.position;last=(origin[0]+300,origin[1])
        points=(origin,(origin[0]+150,origin[1]),last)
        packet=struct.pack('>IIBHH',w.own_id,9,1,1,0)+sequence(b''.join(struct.pack('<ii',*pt) for pt in points))
        with patch('world.time.monotonic',return_value=100):w.observe(508,packet)
        self.assertEqual(w.own.position,last);self.assertEqual(w.position(100),last)

    def test_accepted_but_stalled_native_action_gets_real_endaction_before_detour(self):
        w,p=test_alpha35.StoppedMovementTests().policy();origin=w.own.position
        p.move_to((origin[0]+1000,origin[1]),100)
        for now in (101,112):
            w.move_revision+=1;w.move_packet_number=p.move_packet;w.move_state=0
            w.motion[w.own_id]=([origin,p.move_endpoint],now-5,480)
            p.observe_movement(now)
        self.assertEqual(p.native_move_stalls,1)
        self.assertEqual(p.end_action_requests,1)
        self.assertEqual(p.cancelled_move_packet,p.move_packet)
        self.assertFalse(p.action_open)
        self.assertGreater(p.next_action,112)
        self.assertEqual(w.own.position,origin)


class IncomingChat101Tests(unittest.TestCase):
    def test_busy_incoming_election_defers_message_without_blocking_world_thread(self):
        import time
        w,p,s,public,c,send,a=fixture()
        release,thread=test_alpha99_fix01.ChatLock99Tests().held(c)
        try:
            started=time.monotonic()
            self.assertTrue(a.observe(*incoming('private','Player','какой у тебя уровень',a.name),10))
            self.assertLess(time.monotonic()-started,.5)
            self.assertEqual(len(a.incoming),1);send.assert_not_called()
        finally:release.set();thread.join(1)
        a.tick(15)
        self.assertEqual(len(a.incoming),0)
        self.assertEqual(a.intents['level'],1)
        a.tick(20);self.assertEqual(send.call_count,1)

    def test_human_request_answer_runs_outside_fleet_election_lock(self):
        import threading
        w,p,s,public,c,send,a=fixture()
        original=a.answer;probes=[]
        def answer(*args):
            def probe():
                won=c.lock.acquire(blocking=False);probes.append(won)
                if won:c.lock.release()
            t=threading.Thread(target=probe);t.start();t.join(1)
            return original(*args)
        a.answer=answer
        a.observe(*incoming('private','Player','какой у тебя уровень',a.name),10)
        self.assertEqual(probes,[True])

    def test_queued_questions_preserve_fifo_and_local_context_cannot_cross_maps(self):
        w,p,s,public,c,send,a=fixture()
        release,thread=test_alpha99_fix01.ChatLock99Tests().held(c)
        try:
            a.observe(*incoming('private','Player','какой у тебя уровень',a.name),10)
            a.observe(*incoming('private','Player','как тебя зовут',a.name),11)
            self.assertEqual([r[2] for r in a.incoming],[10,11])
        finally:release.set();thread.join(1)
        a.tick(15);self.assertFalse(a.incoming)
        a.defer_incoming(501,b'not a packet on the new map',16)
        w.map='different-map';a.tick(17)
        self.assertFalse(a.incoming);self.assertEqual(a.stale_local_messages,1)

    def test_bad_deferred_chat_cannot_poison_subsequent_valid_questions(self):
        w,p,s,public,c,send,a=fixture()
        a.defer_incoming(5403,b'incomplete private message',10)
        a.defer_incoming(*incoming('private','Player','какой у тебя уровень',a.name),11)
        a.tick(15)
        self.assertFalse(a.incoming);self.assertEqual(a.intents['level'],1)
        self.assertTrue(a.errors)


if __name__=='__main__':unittest.main()

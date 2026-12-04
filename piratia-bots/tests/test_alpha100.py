"""Complete native combat tails and nonblocking fleet coordination."""
import copy
import json
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from world import World,Entity
from classic_wire import ProtocolError
from coordination import Coordination
from party import BotDirectory
from show_leveling import collect
from service_budget import ServiceBudget
from types import SimpleNamespace
import test_alpha35
import test_alpha76

FIXTURES=json.loads((ROOT/'tests/fixtures/native_combat_complete.json').read_text())['fixtures']


def world():
    w=World();w.map='garner';w.own_id=123
    w.entities[123]=Entity(1,123,1123,1,1,210000,270000,40,
                          {0:39,1:1000,31:1000,2:200,32:200,15:1300000,12:0})
    w.entities[456]=Entity(103,456,1456,5,1,210100,270100,40,{0:40,1:100,31:100})
    w.own_states={37:1,90:2}
    return w


class NativeCombat100Tests(unittest.TestCase):
    def test_native_kill_updates_actual_attacker_level_xp_sp_hp_and_points(self):
        w=world();w.observe(508,bytes.fromhex(FIXTURES['target_kill_level_up']))
        self.assertEqual((w.own.values[0],w.own.values[15]),(40,1324567))
        self.assertEqual((w.own.values[31],w.own.values[32],w.own.values[12]),(1400,400,3))
        self.assertEqual(w.observed_xp_gain_by_map,{'garner':24567})
        self.assertEqual(w.own_states,{37:2,38:3})
        self.assertFalse(w.entities[456].alive)
        self.assertTrue(w.own_hits[456][1]);self.assertEqual(w.combat_attribute_updates,1)

    def test_source_full_body_updates_attributes_and_merges_changed_states(self):
        for label in ('source_entity_level_up','source_position_stop','source_death_stop'):
            with self.subTest(label=label):
                w=world();w.observe(508,bytes.fromhex(FIXTURES[label]))
                self.assertEqual(w.own.values[0],40)
                self.assertEqual(w.own_states,{37:1,90:2,20:1})
                self.assertEqual(w.own_states_revision,0)
                self.assertEqual(w.skill_packet_number,7)
                self.assertEqual(w.stop_revision,int(label!='source_entity_level_up'))
                self.assertEqual(w.observed_xp_gain_by_map,{'garner':24567})

    def test_source_zero_rank_removes_only_that_state(self):
        w=world();w.own_states={20:1,37:2}
        packet=bytearray.fromhex(FIXTURES['source_entity_level_up']);packet[-1]=0
        w.observe(508,packet);self.assertEqual(w.own_states,{37:2})

    def test_self_target_no_extra_source_and_knockback_preserves_damage(self):
        w=world();w.observe(508,bytes.fromhex(FIXTURES['target_self']))
        self.assertEqual(w.own.values[0],40);self.assertEqual(w.own_states,{20:1})
        w=world();w.observe(508,bytes.fromhex(FIXTURES['target_knockback']))
        self.assertEqual(w.entities[456].position,(210000,270000))
        self.assertEqual(w.entities[456].values[1],90)
        self.assertIn(456,w.own_hits)

    def test_unseen_monster_still_delivers_known_attacker_attributes(self):
        w=world();w.entities.pop(456)
        w.observe(508,bytes.fromhex(FIXTURES['target_kill_level_up']))
        self.assertEqual(w.own.values[0],40)

    def test_another_attacker_cannot_award_own_xp(self):
        w=world();w.own_id=999
        w.entities[999]=Entity(1,999,1999,1,1,210000,270000,40,{0:1,1:100,15:0})
        w.observe(508,bytes.fromhex(FIXTURES['target_kill_level_up']))
        self.assertEqual(w.own.values[0],1);self.assertEqual(w.own.values[15],0)
        self.assertEqual(w.observed_xp_gain_by_map,{})

    def test_partial_tail_rejected_without_partial_health_position_or_xp_commit(self):
        for label in ('target_knockback','source_entity_level_up'):
            packet=bytes.fromhex(FIXTURES[label])
            # Cut within the final state block; earlier fields are complete.
            for cut in (1,2):
                w=world();before=copy.deepcopy(w.__dict__)
                with self.assertRaises(ProtocolError):w.observe(508,packet[:-cut])
                self.assertEqual(w.__dict__,before)

    def test_same_xp_in_later_standalone_sync_not_double_counted(self):
        w=world();w.observe(508,bytes.fromhex(FIXTURES['target_kill_level_up']))
        w.observe(509,struct.pack('>IBHBI',123,3,1,15,1324567))
        self.assertEqual(w.observed_xp_gain_by_map,{'garner':24567})

    def test_native_empty_changes_do_not_erase_character_attributes_or_states(self):
        for label in ('source_no_changes','target_no_state_changes'):
            w=world();before=dict(w.own.values)
            w.observe(508,bytes.fromhex(FIXTURES[label]))
            self.assertEqual(w.own.values,before)
            self.assertEqual(w.own_states,{37:1,90:2})
            self.assertEqual(w.observed_xp_gain_by_map,{})


class FleetLocks100Tests(unittest.TestCase):
    def held(self,lock):
        entered=threading.Event();release=threading.Event()
        def holder():
            with lock:entered.set();release.wait(3)
        thread=threading.Thread(target=holder);thread.start();self.assertTrue(entered.wait(1))
        self.addCleanup(lambda:(release.set(),thread.join(1)))
        return release,thread

    def test_600_periodic_roster_reads_and_updates_do_not_wait_for_busy_lock(self):
        d=BotDirectory();d.update('one',1,'garner',(10,10),40,10)
        release,thread=self.held(d.lock);started=time.monotonic()
        for n in range(600):
            self.assertFalse(d.update('one',1,'garner',(20,20),40,11))
            d.annotate('one',wants_xp=True)
            self.assertEqual(d.active_count(11),1)
            self.assertEqual(d.lookup('one',11)['position'],(10,10))
            self.assertIn('one',d.peers('two',11))
        self.assertLess(time.monotonic()-started,.5)
        release.set();thread.join(1);d.update('one',1,'garner',(20,20),40,12)
        self.assertTrue(d.lookup('one',12)['wants_xp'])

    def test_busy_coordination_yields_without_granting_unsafe_combat_claims(self):
        c=Coordination(600);c.claim('one',('garner',456),10)
        release,thread=self.held(c.lock);started=time.monotonic()
        for n in range(600):
            self.assertFalse(c.claim('two',('garner',456),11))
            self.assertFalse(c.available('two',('garner',456),11))
            self.assertFalse(c.visit('two','garner',(10,10),11))
            self.assertIn(c.choose_zone('two','garner',[(10,10),(20,20)],11,(0,0)),[(10,10),(20,20)])
            self.assertEqual(c.available_camps('garner',[(10,10)],11),[(10,10)])
            c.renew_zone('two','garner',(10,10),11)
        self.assertLess(time.monotonic()-started,.5)
        release.set();thread.join(1)
        self.assertFalse(c.claim('two',('garner',456),11))

    def test_deferred_releases_apply_before_next_claim_without_leaking_lease(self):
        c=Coordination(600);c.claim('one','mob',10);c.choose_zone('one','garner',[(10,10)],10)
        c.visit('one','garner',(10,10),10)
        release,thread=self.held(c.lock)
        c.release('one',zone=True);c.leave_visit('one');c.leave_zone('one',mine=True)
        release.set();thread.join(1)
        self.assertTrue(c.claim('two','mob',11))
        self.assertNotIn('one',c.zones);self.assertNotIn('one',c.visits)

    def test_fleet_report_excludes_confirmed_stalls_in_both_old_and_new_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample={'bot_index':1,'time_utc':'2026-12-04T00:00:00Z',
                    'progression':{'level':40,'start_level':40},
                    'hunt':{'state':'selling','observed_deaths_with_own_hit':0,
                            'world':{'level':40,'gold':100,'map':'garner'},
                            'hunting_learning':{'session_xp_net':0,'session_xp_per_minute':0,'seconds_without_xp':1000}},
                    'market':{'state':'selling','confirmed_opens':1}}
            path=Path(tmp)/'bot-report-1.json'
            for active,expected in ((None,True),(True,True),(False,False)):
                if active is not None:sample['market']['active_confirmed']=active
                path.write_text(json.dumps(sample))
                self.assertEqual(collect(tmp)[0]['confirmed_stall'],expected)

    def test_busy_shared_path_cache_cannot_park_local_route_search(self):
        w,p=test_alpha35.StoppedMovementTests().policy();n=p.nav;n.enable_incremental()
        origin=w.own.position;goal=origin[0]+1000,origin[1]
        release,thread=self.held(n.cache_lock)
        n.begin_turn()
        started=time.monotonic()
        route=n.movement_segment(origin,goal)
        self.assertGreaterEqual(len(route),2)
        self.assertLess(time.monotonic()-started,.5)
        self.assertTrue(all(n.line_clear(a,b) for a,b in zip(route,route[1:])))
        n.end_turn()


class ShoreMovement100Tests(unittest.TestCase):
    def setup_move(self):
        w,p=test_alpha35.StoppedMovementTests().policy()
        origin=w.own.position;goal=origin[0]+1000,origin[1]
        p.move_to(goal,100)
        return w,p,origin,goal

    def ack(self,w,p,point,now):
        w.own.x,w.own.y=point;w.move_revision+=1;w.move_state=0
        w.move_packet_number=p.move_packet
        # A predicted endpoint is not a second authoritative observation.
        w.motion[w.own_id]=([point,p.move_endpoint],now-10,480)
        p.observe_movement(now)

    def test_accepted_routes_repeatedly_starting_at_same_shore_trigger_detour(self):
        w,p,origin,goal=self.setup_move()
        self.ack(w,p,origin,101);self.ack(w,p,origin,112)
        self.assertEqual(p.native_move_stalls,1);self.assertEqual(p.stuck,5)
        self.assertIsNotNone(p.last_blocked_step)
        self.assertTrue(p.nav.free(p.nav.cell(origin)))
        self.assertFalse(p.nav.free(p.nav.cell(p.last_blocked_step['position'])))
        self.assertEqual(w.own.position,origin)
        self.assertNotIn(w.own_id,w.motion)

    def test_real_native_advancement_and_single_slow_ack_not_blocked(self):
        w,p,origin,goal=self.setup_move()
        self.ack(w,p,origin,101)
        p.observe_movement(120) # No new native ACK: cannot infer an obstacle.
        self.assertEqual(p.native_move_stalls,0)
        self.ack(w,p,(origin[0]+300,origin[1]),121)
        self.assertEqual(p.native_move_stalls,0);self.assertIsNone(p.last_blocked_step)

    def test_old_move_ack_after_cancellation_not_shore_collision(self):
        w,p,origin,goal=self.setup_move()
        p.cancelled_move_packet=p.move_packet
        self.ack(w,p,origin,101);self.ack(w,p,origin,112)
        self.assertEqual(p.native_move_stalls,0);self.assertIsNone(p.last_blocked_step)


class CityPriority100Tests(unittest.TestCase):
    def test_optional_shopping_bound_applies_to_new_and_advanced_characters(self):
        for level in (1,9,20,39,40,55,80):
            own=SimpleNamespace(values={0:level,15:100})
            b=ServiceBudget();b.begin(100,own)
            for _ in range(3):b.complete()
            self.assertFalse(b.allowed(110,own))
            self.assertFalse(b.allowed(1000,own))
            own.values[15]=101
            self.assertTrue(b.allowed(1001,own))

    def test_city_income_does_not_hide_three_minutes_without_xp_at_low_levels(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values[0]=10;p.target=None
        for now in range(100,301,20):
            w.own.values[8]+=100 # Successful economic errands are not leveling.
            p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)
        self.assertIn('охот',p.progress_monitor.reason)



if __name__=='__main__':unittest.main()

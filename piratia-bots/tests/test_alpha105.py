"""Bounded launch catch-up, immutable facts and deliberate recovery logout."""
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch

from launch_pacing import LaunchPacer
from loot_catalog import mob_drop_ids,_load
from escape_plan import RescueDirectory,RecoveryResync
from headless import Client,Report
import auto_bots
import test_alpha76

ROOT=Path(__file__).resolve().parents[1]


class Clock:
    def __init__(self):self.now=0
    def __call__(self):return self.now
    def wait(self,seconds):self.now+=seconds;return False


class Launch105Tests(unittest.TestCase):
    def make(self):
        c=Clock();stop=Mock();stop.is_set.return_value=False;stop.wait.side_effect=c.wait
        return c,stop,LaunchPacer(clock=c)

    def test_work_overhead_does_not_accumulate_a_second_delay(self):
        c,s,p=self.make();times=[]
        for _ in range(4):
            self.assertTrue(p.wait(s));p.submitted();times.append(c.now);c.now+=.4
        self.assertEqual(times,[0,1,2,3])

    def test_late_scheduler_catches_up_without_burst(self):
        c,s,p=self.make();p.submitted();c.now=3
        times=[]
        for _ in range(5):
            self.assertTrue(p.wait(s));p.submitted();times.append(c.now)
        self.assertEqual(times,[3,3.5,4,4.5,5])
        self.assertTrue(all(b-a>=.5 for a,b in zip(times,times[1:])))

    def test_all_six_hundred_are_submitted_in_order_with_stop_checked(self):
        c,s,p=self.make();count=0
        for _ in range(600):
            self.assertTrue(p.wait(s));p.submitted();c.now+=.15;count+=1
        self.assertEqual(count,600);self.assertEqual(p.summary()['submitted'],600)
        self.assertAlmostEqual(p.last,599)

    def test_stop_cancels_wait_without_submitting_more(self):
        c,s,p=self.make();p.submitted();s.wait.return_value=True;s.wait.side_effect=None
        self.assertFalse(p.wait(s));self.assertEqual(p.count,1)
        s.is_set.return_value=True;self.assertFalse(p.wait(s))


class DropFacts105Tests(unittest.TestCase):
    def test_six_hundred_vendors_share_one_parse_and_immutable_ids(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'world-mobs.json';path.write_text('{"monsters":{"1":{"drops":[1,2]}}}')
            original=Path.read_text;reads=[]
            def read(p,*a,**kw):
                if p==path:reads.append(1)
                return original(p,*a,**kw)
            with patch.object(Path,'read_text',read):
                first=mob_drop_ids(d)
                for _ in range(600):self.assertIs(mob_drop_ids(d),first)
            self.assertEqual(len(reads),1);self.assertEqual(first,frozenset((1,2)))
            with self.assertRaises(AttributeError):first.add(3)

    def test_replacement_same_size_and_mtime_is_not_stale(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'world-mobs.json';path.write_text('{"monsters":{"1":{"drops":[1]}}}')
            self.assertEqual(mob_drop_ids(d),{1});st=path.stat()
            other=Path(d)/'replacement';other.write_text('{"monsters":{"1":{"drops":[2]}}}')
            os.utime(other,ns=(st.st_atime_ns,st.st_mtime_ns));other.replace(path)
            self.assertEqual(mob_drop_ids(d),{2})

    def test_deleted_or_invalid_source_does_not_reuse_old_good_data(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'world-mobs.json';path.write_text('{"monsters":{}}');mob_drop_ids(d)
            path.write_text('{')
            with self.assertRaises(ValueError):mob_drop_ids(d)
            path.unlink()
            with self.assertRaises(OSError):mob_drop_ids(d)

    def test_actual_catalog_drop_ids_are_preserved_exactly(self):
        rows=json.loads((ROOT/'assets/world-mobs.json').read_text())['monsters']
        expected={i for row in rows.values() for i in row['drops']}
        self.assertEqual(mob_drop_ids(ROOT/'assets'),expected)


class Resync105Tests(unittest.TestCase):
    def test_same_stranded_location_does_not_reconnect_every_ten_minutes(self):
        d=RescueDirectory();self.assertTrue(d.claim('a','garner',(100,100),0))
        self.assertFalse(d.claim('a','garner',(100,100),3600))

    def test_real_location_change_allows_a_new_resync(self):
        d=RescueDirectory();d.claim('a','garner',(100,100),0)
        self.assertTrue(d.claim('a','garner',(1100,100),100))

    def test_map_change_and_other_character_do_not_share_rescue_budget(self):
        d=RescueDirectory();d.claim('a','garner',(100,100),0)
        self.assertTrue(d.claim('a','magicsea',(100,100),10))
        self.assertTrue(d.claim('b','magicsea',(100,100),10))


class Transit105Tests(unittest.TestCase):
    def make(self):
        w,p=test_alpha76.Combat76Tests().policy();p.clock=100
        p.target=None;p.pending_action=None;p.move_goal=(w.own.x+10000,w.own.y)
        p.move_packet=55;w.move_packet_number=55;w.move_state=0
        w.own.values.update({1:1000,31:1000})
        w.motion[w.own_id]=([w.own.position,p.move_goal],100,480)
        return w,p

    def test_healthy_accepted_transit_uses_less_frequent_idle_decisions(self):
        w,p=self.make();self.assertEqual(p.decision_interval(0,object()),1.0)

    def test_fights_and_pending_actions_keep_fast_pulses(self):
        w,p=self.make();p.target=123
        self.assertLessEqual(p.decision_interval(0,object()),.21)
        p.target=None;p.pending_action=(b'',0,0,0)
        self.assertLessEqual(p.decision_interval(0,object()),.21)

    def test_unaccepted_or_unhealthy_walk_keeps_existing_interval(self):
        w,p=self.make();w.move_packet_number=54
        self.assertEqual(p.decision_interval(0,object()),.7)
        w.move_packet_number=55;w.own.values[1]=500
        self.assertEqual(p.decision_interval(0,object()),.7)


class DeliberateLogout105Tests(unittest.TestCase):
    def test_native_endplay_and_logout_sent_before_position_resync(self):
        a,b=socket.socketpair();a.settimeout(2);b.settimeout(2)
        self.addCleanup(a.close);self.addCleanup(b.close)
        client=Client(a,Report());client.wire.header_size=2
        client.authenticated=True;client.begin_requested=True;client.entered=True
        client.enter=Mock();client.idle=Mock(side_effect=RecoveryResync('bounded position refresh'))
        frames=[];errors=[]
        def peer():
            try:
                frames.append(b.recv(4));b.sendall(struct.pack('>HH',4,934));frames.append(b.recv(4))
            except BaseException as e:errors.append(type(e).__name__)
        worker=threading.Thread(target=peer);worker.start()
        bot={'character':'Bot00000000'}
        with tempfile.TemporaryDirectory() as d,patch.object(auto_bots,'connect_bot',return_value=(a,client,[{'name':bot['character']}])):
            ok,result=auto_bots._run_bot_once(1,bot,1973,0,threading.Event(),Path(d))
            from diagnostic_io import diagnostic_writer
            self.assertTrue(diagnostic_writer().flush()) # Drain retry diagnostics before removing the temporary directory.
        worker.join(2);self.assertFalse(worker.is_alive());self.assertEqual(errors,[])
        self.assertEqual(frames,[struct.pack('>HH',4,434),struct.pack('>HH',4,432)])
        self.assertFalse(ok);self.assertEqual(result['exit_reason'],'position_resync')

    def test_broken_connection_is_still_classified_as_network_error(self):
        sock=Mock();client=Mock();client._network_pump=None
        client.idle.side_effect=ConnectionError('synthetic broken connection')
        bot={'character':'Bot00000000'}
        with tempfile.TemporaryDirectory() as d,patch.object(auto_bots,'connect_bot',return_value=(sock,client,[{'name':bot['character']}])):
            ok,result=auto_bots._run_bot_once(1,bot,1973,0,threading.Event(),Path(d))
            from diagnostic_io import diagnostic_writer
            self.assertTrue(diagnostic_writer().flush()) # Drain retry diagnostics before removing the temporary directory.
        self.assertFalse(ok);self.assertEqual(result['exit_reason'],'network_error');client.logout.assert_not_called()


if __name__=='__main__':unittest.main()

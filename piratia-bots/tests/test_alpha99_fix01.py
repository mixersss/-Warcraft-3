"""Bot163: no social-lock wait in AI ticks; invalidate a camp after returning."""
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from test_dialogue50 import fixture,incoming
import test_travel58


class ChatLock99Tests(unittest.TestCase):
    def held(self,coordinator):
        entered=threading.Event();release=threading.Event()
        def holder():
            with coordinator.lock:entered.set();release.wait(2)
        thread=threading.Thread(target=holder);thread.start();self.assertTrue(entered.wait(1))
        return release,thread

    def test_busy_global_coordinator_cannot_hold_up_periodic_ai_work(self):
        w,p,s,public,c,send,a=fixture();release,thread=self.held(c)
        try:
            started=time.monotonic()
            for n in range(400):a.tick(100+n);a.summary()
            elapsed=time.monotonic()-started
            self.assertLess(elapsed,.5)
            self.assertGreater(a.coordination_deferrals,0)
            send.assert_not_called()
        finally:release.set();thread.join(1)

    def test_deferred_reply_is_preserved_and_sent_once_after_unlock(self):
        w,p,s,public,c,send,a=fixture()
        a.observe(*incoming('private','Player','какой у тебя уровень',a.name),10)
        self.assertTrue(a.queue);before=len(a.queue)
        release,thread=self.held(c)
        try:a.tick(15);self.assertEqual(len(a.queue),before);send.assert_not_called()
        finally:release.set();thread.join(1)
        a.tick(16);a.tick(17)
        self.assertEqual(send.call_count,1)
        self.assertEqual(send.call_args.args[0],6403)

    def test_tcp_send_never_holds_the_shared_scene_lock(self):
        w,p,s,public,c,send,a=fixture()
        a.observe(*incoming('private','Player','какой у тебя уровень',a.name),10)
        acquired=[]
        def sending(*args):
            def probe():
                won=c.lock.acquire(blocking=False);acquired.append(won)
                if won:c.lock.release()
            thread=threading.Thread(target=probe);thread.start();thread.join(1)
        send.side_effect=sending;a.tick(15)
        self.assertEqual(acquired,[True])

    def test_prepare_exception_releases_coordinator_for_other_threads(self):
        w,p,s,public,c,send,a=fixture()
        a.prepare_reply=Mock(side_effect=ValueError('bad optional dialogue'))
        a.tick(10)
        self.assertEqual(a.errors['ValueError'],1)
        acquired=[]
        def probe():
            won=c.lock.acquire(blocking=False);acquired.append(won)
            if won:c.lock.release()
        thread=threading.Thread(target=probe);thread.start();thread.join(1)
        self.assertEqual(acquired,[True])


class CampReturn99Tests(unittest.TestCase):
    def test_map_return_also_releases_arrival_without_landing_points(self):
        w,c,p=test_travel58.Travel58Tests().make()
        c.site_arrival=('magicsea',100);c.next_check=700
        c.refresh_site(200,p)
        self.assertIsNone(c.site_arrival);self.assertEqual(c.next_check,200)

    def test_native_return_to_argent_releases_old_magicsea_wait_before_tick_gates(self):
        w,c,p=test_travel58.Travel58Tests().make()
        c.site_camp=('magicsea',272,((164452,374737),))
        c.site_arrival=('magicsea',100);c.site_until=c.next_check=700;c.preferred_model=272
        self.assertFalse(c.tick(200,p,False))
        self.assertIsNone(c.site_camp);self.assertIsNone(c.site_arrival)
        self.assertIsNone(c.preferred_model)
        self.assertLessEqual(c.next_check,200)
        self.assertEqual(c.stale_sites_released,1)

    def test_still_at_real_camp_keeps_its_committed_session(self):
        w,c,p=test_travel58.Travel58Tests().make()
        c.site_camp=('garner',272,(w.own.position,));c.site_arrival=('garner',100)
        c.next_check=700
        c.refresh_site(200,p)
        self.assertIsNotNone(c.site_camp);self.assertEqual(c.next_check,700)

    def test_same_map_other_island_releases_camp_but_not_unknown_geometry(self):
        w,c,p=test_travel58.Travel58Tests().make()
        c.site_camp=('garner',272,((326000,328000),));c.site_arrival=('garner',100);c.next_check=700
        p.nav.land_component=lambda point:0
        c.refresh_site(200,p);self.assertIsNotNone(c.site_camp)
        p.nav.land_component=lambda point:2 if point==(326000,328000) else 1
        c.refresh_site(201,p);self.assertIsNone(c.site_camp)


if __name__=='__main__':unittest.main()

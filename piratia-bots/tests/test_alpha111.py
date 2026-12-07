"""Periodic diagnostics never wait on shared locks; paid travel can buy return tickets."""
import threading
import unittest
from types import SimpleNamespace
from pathlib import Path
import auto_bots
from unittest.mock import patch,Mock
from diagnostic_io import DiagnosticWriter
from headless import Report
from fleet import Fleet
import diagnostic_io
import test_alpha76
import test_travel58


class NonblockingDiagnostics111Tests(unittest.TestCase):
    def held(self,lock):
        entered=threading.Event();release=threading.Event()
        def hold():
            with lock:entered.set();release.wait(3)
        thread=threading.Thread(target=hold);thread.start();self.assertTrue(entered.wait(1))
        self.addCleanup(thread.join,4);self.addCleanup(release.set)
        return release

    def promptly(self,callback):
        done=threading.Event();values=[];errors=[]
        def call():
            try:values.append(callback())
            except BaseException as e:errors.append(e)
            finally:done.set()
        thread=threading.Thread(target=call);thread.start();self.addCleanup(thread.join,4)
        self.assertTrue(done.wait(1),'periodic diagnostics waited on a shared lock')
        self.assertFalse(errors);return values[0]

    def writer(self):
        writer=DiagnosticWriter(workers=1,write=lambda *a:True);self.addCleanup(writer.close)
        return writer

    def test_busy_report_lock_defers_snapshot_without_blocking_hunter(self):
        report=Report();self.held(report.lock)
        w,p=test_alpha76.Combat76Tests().policy(1)
        def work():
            result=report.write('synthetic',asynchronous=True);p.tick(100);return result
        self.assertFalse(self.promptly(work));self.assertGreater(p.attacks+p.approach_attacks,0)
        self.assertEqual(report.result['diagnostic_capture_deferrals'],1)

    def test_busy_writer_queue_defers_report_instead_of_waiting(self):
        writer=self.writer();self.held(writer.cv);report=Report()
        with patch('diagnostic_io._writer',writer):
            self.assertFalse(self.promptly(lambda:report.write('synthetic',asynchronous=True)))
        self.assertEqual(writer.contention_deferrals,1)

    def test_busy_writer_summary_returns_cached_status(self):
        writer=self.writer();writer.summary();self.held(writer.cv)
        status=self.promptly(lambda:writer.summary(nonblocking=True))
        self.assertTrue(status['status_deferred']);self.assertEqual(status['worker_limit'],1)

    def test_600_simultaneous_periodic_attempts_do_not_queue_behind_held_mutex(self):
        writer=self.writer();self.held(writer.cv)
        results=self.promptly(lambda:[writer.submit(str(i),{'n':i},nonblocking=True) for i in range(600)])
        self.assertEqual(results,[False]*600);self.assertEqual(writer.contention_deferrals,600)

    def test_initialized_writer_fast_path_never_waits_on_factory_lock(self):
        writer=self.writer();self.held(diagnostic_io._writer_lock)
        with patch('diagnostic_io._writer',writer):
            self.assertIs(self.promptly(lambda:diagnostic_io.diagnostic_writer(nonblocking=True)),writer)

    def test_busy_factory_without_writer_defers_snapshot(self):
        self.held(diagnostic_io._writer_lock)
        with patch('diagnostic_io._writer',None):
            self.assertIsNone(self.promptly(lambda:diagnostic_io.diagnostic_writer(nonblocking=True)))

    def test_async_population_status_does_not_wait_on_writer_mutex(self):
        writer=self.writer();self.held(writer.cv);fleet=Fleet(600,'synthetic-population')
        fleet.update(1,connected=True,level=50,gold=100)
        with patch('diagnostic_io._writer',writer):status=self.promptly(lambda:fleet.write(asynchronous=True))
        self.assertEqual(status['connected'],1);self.assertEqual(status['bots']['1']['level'],50)
        self.assertEqual(fleet.write_errors,1)


    def test_network_retry_report_does_not_wait_on_writer_mutex(self):
        writer=self.writer();self.held(writer.cv);sock=Mock();client=Mock();client._network_pump=None
        client.idle.side_effect=ConnectionError('synthetic failed connection')
        bot={'character':'synthetic'}
        with patch('diagnostic_io._writer',writer),patch.object(auto_bots,'connect_bot',return_value=(sock,client,[{'name':'synthetic'}])):
            ok,result=self.promptly(lambda:auto_bots._run_bot_once(1,bot,1973,0,threading.Event(),Path('/tmp/unused-diagnostic111')))
        self.assertFalse(ok);self.assertEqual(result['exit_reason'],'network_error')
        client.logout.assert_not_called()


class TravelPurchase111Tests(unittest.TestCase):
    def make(self):
        w,c,p=test_travel58.Travel58Tests().make();w.bag={}
        w.own.values[8]=100000;c.life=SimpleNamespace(prices={4602:500})
        x,y=w.own.position
        route={'kind':'portal','map':w.map,'to_map':'eastgoaf','position':(x+100,y),
               'arrival_cm':(2000,2000),'fare':500,'name':'verified nearby portal','label':'Go',
               'shopping_distance':500}
        c.routes=lambda *a:[route];c.rate=lambda *a:1
        return w,c,p,route,(x+100000,y)

    def test_nearby_portal_can_plan_real_return_ticket_purchase_during_long_walk(self):
        w,c,p,route,goal=self.make();cash=w.own.values[8]
        choice=c.choose(130,p,alternative_to=goal);self.assertIsNotNone(choice)
        c.plan=choice;self.assertEqual(c.purchase_goals()[0][:2],(4602,1))
        self.assertEqual(w.own.values[8],cash);self.assertEqual(w.bag,{})
        self.assertIsNone(c.pending);p.emit.assert_not_called()

    def test_missing_ticket_price_does_not_create_free_travel(self):
        w,c,p,route,goal=self.make();c.life.prices[4602]=0
        self.assertIsNone(c.choose(130,p,alternative_to=goal))

    def test_purchase_and_fare_must_be_affordable_with_reserve(self):
        w,c,p,route,goal=self.make();w.own.values[8]=2500
        self.assertIsNone(c.choose(130,p,alternative_to=goal))

    def test_ticket_shopping_detour_is_included_in_time_saving_check(self):
        w,c,p,route,goal=self.make();route['shopping_distance']=50000
        self.assertIsNone(c.choose(130,p,alternative_to=goal))

    def test_remote_portal_does_not_interrupt_a_walking_camp(self):
        w,c,p,route,goal=self.make();route['position']=(w.own.x+9000,w.own.y)
        self.assertIsNone(c.choose(130,p,alternative_to=goal))

    def test_short_walk_is_not_replaced_by_ticket_shopping_trip(self):
        w,c,p,route,goal=self.make()
        self.assertIsNone(c.choose(130,p,alternative_to=(w.own.x+5000,w.own.y)))


if __name__=='__main__':unittest.main()

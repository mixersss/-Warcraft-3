"""A blocked diagnostic disk must not block hunting or create 600 writer threads."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from diagnostic_io import DiagnosticWriter
from headless import Report
from fleet import Fleet
import test_alpha76


class Diagnostic110Tests(unittest.TestCase):
    def writer(self,**kwargs):
        writer=DiagnosticWriter(**kwargs);self.addCleanup(writer.close)
        return writer

    def blocked(self,**kwargs):
        entered=threading.Event();release=threading.Event();rows=[]
        def write(path,data):
            entered.set();release.wait(2);rows.append((str(path),data));return True
        writer=self.writer(workers=1,write=write,**kwargs)
        self.addCleanup(release.set)
        return writer,entered,release,rows

    def test_slow_report_disk_does_not_block_real_hunter_decision(self):
        writer,entered,release,rows=self.blocked();report=Report();done=threading.Event();errors=[]
        with patch('diagnostic_io._writer',writer):
            self.assertTrue(report.write('synthetic-report.json',asynchronous=True));self.assertTrue(entered.wait(1))
            w,p=test_alpha76.Combat76Tests().policy(1)
            def decide():
                try:
                    p.tick(100);report.write('synthetic-report.json',asynchronous=True)
                except BaseException as e:errors.append(e)
                finally:done.set()
            thread=threading.Thread(target=decide);thread.start()
            try:
                self.assertTrue(done.wait(1),'AI waited for blocked diagnostic disk')
                self.assertFalse(errors);self.assertGreater(p.attacks+p.approach_attacks,0)
                self.assertFalse(release.is_set())
            finally:release.set();thread.join(2)
        self.assertTrue(writer.flush())

    def test_latest_pending_snapshot_replaces_99_obsolete_generations(self):
        writer,entered,release,rows=self.blocked();writer.submit('a',{'n':0});self.assertTrue(entered.wait(1))
        for n in range(1,101):self.assertTrue(writer.submit('a',{'n':n}))
        self.assertEqual(writer.summary()['queued_paths'],1);self.assertEqual(writer.summary()['coalesced'],99)
        release.set();self.assertTrue(writer.flush());self.assertEqual([r[1]['n'] for r in rows],[0,100])

    def test_600_bots_have_bounded_pending_reports_and_no_per_bot_threads(self):
        writer,entered,release,rows=self.blocked(max_paths=600,max_bytes=1024*1024)
        writer.submit('bot0',{'n':0});self.assertTrue(entered.wait(1))
        for n in range(600):self.assertTrue(writer.submit('bot'+str(n),{'n':n,'text':'x'*100}))
        for n in range(600):self.assertTrue(writer.submit('bot'+str(n),{'n':n,'text':'latest'}))
        status=writer.summary();self.assertEqual(status['queued_paths'],600)
        self.assertEqual(status['worker_limit'],1);self.assertLess(status['queued_bytes'],1024*1024)
        self.assertFalse(writer.submit('bot601',{'n':601}))
        release.set();self.assertTrue(writer.flush());self.assertEqual(len(rows),601)

    def test_mutable_world_style_data_is_frozen_before_worker_receives_it(self):
        writer,entered,release,rows=self.blocked();writer.submit('block',{});self.assertTrue(entered.wait(1))
        data={'bag':{'count':3},'events':[1,2]};writer.submit('a',data)
        data['bag']['count']=99;data['events'].append(3)
        release.set();self.assertTrue(writer.flush());self.assertEqual(rows[-1][1],{'bag':{'count':3},'events':[1,2]})

    def test_final_report_cannot_be_overwritten_by_older_queued_snapshot(self):
        writer,entered,release,rows=self.blocked();writer.submit('a',{'n':0});self.assertTrue(entered.wait(1))
        writer.submit('a',{'n':1});finished=threading.Event()
        def final():writer.write_now('a',{'n':999});finished.set()
        thread=threading.Thread(target=final);thread.start()
        release.set();thread.join(2);self.assertTrue(finished.is_set());self.assertTrue(writer.flush())
        self.assertEqual(rows[-1][1]['n'],999)

    def test_write_failures_are_counted_without_stopping_other_reports(self):
        def write(path,data):
            if str(path)=='bad':raise PermissionError('synthetic blocked disk')
            return True
        writer=self.writer(workers=1,write=write);writer.submit('bad',{});writer.submit('good',{})
        self.assertTrue(writer.flush());self.assertEqual(writer.summary()['failures'],1);self.assertEqual(writer.summary()['written'],1)

    def test_byte_budget_rejection_keeps_latest_already_queued_snapshot(self):
        writer,entered,release,rows=self.blocked(max_bytes=50);writer.submit('block',{});self.assertTrue(entered.wait(1))
        self.assertTrue(writer.submit('a',{'value':1}));self.assertFalse(writer.submit('a',{'value':'x'*100}))
        self.assertLessEqual(writer.summary()['queued_bytes'],50)
        release.set();self.assertTrue(writer.flush());self.assertEqual(rows[-1][1],{'value':1})

    def test_flush_timeout_is_bounded_and_does_not_drop_pending_data(self):
        writer,entered,release,rows=self.blocked();writer.submit('a',{});self.assertTrue(entered.wait(1))
        self.assertFalse(writer.flush(timeout=.01));release.set();self.assertTrue(writer.flush());self.assertEqual(len(rows),1)

    def test_shutdown_drains_and_rejects_later_diagnostic_submissions(self):
        rows=[];writer=self.writer(workers=2,write=lambda p,d:rows.append(d) or True)
        for n in range(20):writer.submit(str(n),{'n':n})
        self.assertTrue(writer.close());self.assertEqual(len(rows),20);self.assertFalse(writer.submit('late',{}))

    def test_default_report_write_still_produces_synchronous_final_file(self):
        with tempfile.TemporaryDirectory() as d:
            report=Report();path=Path(d)/'final.json'
            self.assertTrue(report.write(path));self.assertEqual(json.loads(path.read_text())['stage'],'start')

    def test_async_fleet_status_returns_real_values_while_disk_is_blocked(self):
        writer,entered,release,rows=self.blocked();writer.submit('block',{});self.assertTrue(entered.wait(1))
        fleet=Fleet(600,'population-status.json');fleet.update(1,connected=True,level=55,gold=100)
        with patch('diagnostic_io._writer',writer):status=fleet.write(asynchronous=True)
        self.assertEqual(status['connected'],1);self.assertEqual(status['bots']['1']['level'],55)
        self.assertEqual(status['bots']['1']['gold'],100)

    def test_periodic_report_freezes_recent_events_and_exposes_queue_health(self):
        writer,entered,release,rows=self.blocked();writer.submit('block',{});self.assertTrue(entered.wait(1))
        report=Report();report.event('receive',508,29)
        with patch('diagnostic_io._writer',writer):self.assertTrue(report.write('bot',asynchronous=True))
        report.event('receive',509,10);release.set();self.assertTrue(writer.flush())
        saved=rows[-1][1];self.assertEqual(len(saved['recent_events']),1)
        self.assertEqual(saved['diagnostic_io']['worker_limit'],1)
        self.assertFalse(saved['diagnostic_io']['game_state_saved_here'])


if __name__=='__main__':unittest.main()

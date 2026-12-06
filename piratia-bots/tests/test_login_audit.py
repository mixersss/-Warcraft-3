"""Read-only login audit freshness and privacy checks."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import check_logins


class LoginAuditTests(unittest.TestCase):
    def test_only_fresh_reports_and_whitelisted_fleet_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            row={'time_utc':'2026-01-01T00:00:00+00:00','stage':'reconnecting','server_error_code':1104,'bot_index':76,'account':'private-user','password':'private-password'}
            (root/'bot-report-76.json').write_text(json.dumps(row))
            (root/'population-status.json').write_text(json.dumps({'updated_unix':1767225600,'connected':0,'bots':{'secret':'never include'}}))
            with patch.object(check_logins,'processes',return_value={'available':False}):
                out=check_logins.snapshot(root,1767225601)
                self.assertEqual(out['refused_1104_bot_indices'],[76]);self.assertEqual(out['fresh_reports'],1)
                self.assertNotIn('private-',json.dumps(out));self.assertNotIn('secret',json.dumps(out))
                old=check_logins.snapshot(root,1767226000)
                self.assertEqual(old['fresh_reports'],0);self.assertEqual(old['stale_reports_excluded'],1)

    def test_invalid_report_is_counted_without_stopping_audit(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'bot-report-01.json').write_text('{')
            with patch.object(check_logins,'processes',return_value={'available':False}):
                self.assertEqual(check_logins.snapshot(folder)['unreadable_reports'],1)

    def test_process_data_has_no_raw_arguments_even_if_provider_returns_extra_fields(self):
        row={'Name':'python.exe','ProcessId':10,'ParentProcessId':1,'SessionId':2,'CommandLine':'secret arguments','User':'private'}
        with patch.object(check_logins.os,'name','nt'),patch.object(check_logins.subprocess,'run',return_value=SimpleNamespace(stdout=json.dumps(row).encode())) as run:
            result=check_logins.processes()
        self.assertEqual(result['rows'],[{k:row[k] for k in ('Name','ProcessId','ParentProcessId','SessionId')}])
        self.assertNotIn('secret',json.dumps(result));self.assertNotIn('private',json.dumps(result))
        self.assertTrue(run.call_args.kwargs['check']);self.assertEqual(run.call_args.kwargs['timeout'],30)

    def test_process_failure_does_not_capture_raw_error_or_stop_audit(self):
        with patch.object(check_logins.os,'name','nt'),patch.object(check_logins.subprocess,'run',side_effect=OSError('private details')):
            result=check_logins.processes()
        self.assertEqual(result,{'available':False,'error_type':'OSError'})


if __name__=='__main__':unittest.main()

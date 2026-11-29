import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import diagnose_loot


class LootDiagnosticsTests(unittest.TestCase):
    def test_detects_unpatched_server_without_changing_any_file(self):
        with tempfile.TemporaryDirectory() as directory:
            resource = Path(directory)/'resource'
            script = resource/'script/MisScript/NpcScript01.lua'
            script.parent.mkdir(parents=True)
            script.write_bytes(b'-- original server, no owner modifications\n')
            result = diagnose_loot.inspect_resource(resource)
            self.assertFalse(result['script']['alpha93_trophies'])
            self.assertTrue(result['issues'])
            self.assertEqual(script.read_bytes(), b'-- original server, no owner modifications\n')
            self.assertEqual([p for p in resource.rglob('*') if p.is_file()], [script])

    def test_tables_and_bounded_log_tail_and_offline_exe_path(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            resource = base/'RESOURCE'
            resource.mkdir()
            exe = base/'GameServer.exe'; exe.write_bytes(b'not executed')
            script = resource/'SCRIPT/MISSCRIPT/NPCSCRIPT01.LUA'
            script.parent.mkdir(parents=True)
            script.write_bytes(b'-- OWNER_CITY_SHOPS_V2_BEGIN\n-- WORLD_EXPANSION_BEGIN\n'
                               b'return 6450+level-40\nfunction Owner57GroundDrop(dead,id,stack) end')
            raw = bytearray(struct.pack('<I',868))
            for level in range(40,80):
                record = bytearray(868)
                for offset in (4,108):struct.pack_into('<I',record,offset,6450+level-40)
                struct.pack_into('<h',record,308,41)
                struct.pack_into('<i',record,352,99)
                struct.pack_into('<i',record,320,(level//10)*2000)
                raw.extend(record)
            table = resource/'ITEMINFO.BIN';table.write_bytes(raw)
            log = base/'LOG/owner56_gems.log';log.parent.mkdir()
            log.write_bytes(b'old\n'*10000+b'last native failure\n')
            probe_log=log.with_name('owner93_loot_probe.log')
            probe_log.write_bytes(b'probe1 id=6467 native_result=0\n')
            output = base/'report.json'
            with patch.object(diagnose_loot,'running_servers',return_value=([],None)), \
                    patch('sys.argv',['diagnose_loot.py','--server',str(exe),'--output',str(output)]):
                self.assertEqual(diagnose_loot.main(),0)
            report = json.loads(output.read_text())
            self.assertFalse(report['server_files_changed'])
            self.assertEqual(len(report['resources']),1)
            result = report['resources'][0]
            self.assertEqual(result['issues'],[])
            self.assertEqual(result['item_bin']['missing_trophy_ids'],[])
            logs={Path(entry['path']).name:entry['last_lines'] for entry in result['logs']}
            self.assertEqual(logs['owner56_gems.log'][-1],'last native failure')
            self.assertEqual(len(logs['owner56_gems.log']),40)
            self.assertEqual(logs['owner93_loot_probe.log'],['probe1 id=6467 native_result=0'])
            self.assertEqual(table.read_bytes(),raw)
            self.assertEqual(exe.read_bytes(),b'not executed')


if __name__ == '__main__':
    unittest.main()

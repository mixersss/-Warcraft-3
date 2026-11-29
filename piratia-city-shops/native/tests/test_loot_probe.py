import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install_loot_probe as probe
import world_expansion
import test_native
from test_alpha56 import DROP_MOCKS, GROUND


class ProbeInstallerTests(unittest.TestCase):
    def fixture(self,root):
        script=root/probe.SCRIPT;script.parent.mkdir(parents=True)
        raw=b'-- original prefix\r\n'+(probe.ROOT/'world-expansion-alpha93.lua').read_bytes().replace(b'\n',b'\r\n')+b'\r\n-- original suffix\r\n'
        script.write_bytes(raw)
        marker=root/'owner-city-shops-v2.json'
        marker.write_text(json.dumps({'installed_sha256':{probe.SCRIPT:probe.digest(raw)},'foreign':'preserved'}))
        return script,marker

    def test_scoped_install_backup_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script,marker=self.fixture(root);old=script.read_bytes()
            self.assertTrue(probe.install(root)['preview']);self.assertEqual(script.read_bytes(),old)
            result=probe.install(root,True);self.assertTrue(result['applied'])
            new=script.read_bytes()
            a=new.index(probe.PROBE_START);b=new.index(probe.PROBE_END)+len(probe.PROBE_END)+2
            self.assertEqual(new[:a]+new[b:],old)
            self.assertEqual((Path(result['backup'])/'0-NpcScript01.lua').read_bytes(),old)
            self.assertEqual(json.loads(marker.read_text())['foreign'],'preserved')
            self.assertTrue(probe.install(root,True)['already_installed'])

    def test_refuses_unknown_world_block_even_with_matching_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script,marker=self.fixture(root)
            script.write_bytes(script.read_bytes().replace(b'math.random(1,100)>3',b'math.random(1,100)>99'))
            record=json.loads(marker.read_text());record['installed_sha256'][probe.SCRIPT]=probe.digest(script.read_bytes());marker.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError,'Неизвестный блок'):
                probe.install(root,True)

    def test_marker_write_failure_rolls_back_script(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script,marker=self.fixture(root);old=script.read_bytes();old_marker=marker.read_bytes()
            original=probe.atomic
            def write(path,raw):
                if path==marker:raise OSError('test disk error')
                original(path,raw)
            with patch.object(probe,'atomic',side_effect=write):
                with self.assertRaises(OSError):probe.install(root,True)
            self.assertEqual(script.read_bytes(),old);self.assertEqual(marker.read_bytes(),old_marker)


class ProbeLuaTests(unittest.TestCase):
    runlua=test_native.NativeLuaTests.runlua

    def test_preserves_drop_arguments_counts_and_does_not_retry_failures(self):
        self.runlua(DROP_MOCKS+GROUND+'''
local original_give=GiveItem
local native_calls=0
function GiveItem(...) native_calls=native_calls+1;return original_give(...) end
local restored_give,restored_check,restored_take,restored_capacity=GiveItem,CheckBagItem,TakeItem,GetKbCap
local logs={}
function LG(channel,message) if channel=="owner93_loot_probe" then table.insert(logs,message) end end
function GetItemName(id) return "test item "..id end
'''+(probe.ROOT/'ground_loot_probe.lua').read_text()+'''
local dead={player=false,attrs={[1]=0},slots={},capacity=24}
Owner57GroundDrop(dead,1000,99)
assert(#Ground==1 and Ground[1].count==1 and native_calls==1)
assert(Owner56GemStats.blueprints==1 and OwnerLootProbe1.failures==0)
assert(string.find(logs[#logs],"requested=2377",1,true))
assert(GiveItem==restored_give and CheckBagItem==restored_check and TakeItem==restored_take and GetKbCap==restored_capacity)
-- Simulate a native record with a different actual stack limit. No retry.
Owner57GroundDrop(dead,6467,99)
assert(native_calls==2 and OwnerLootProbe1.failures==1)
assert(string.find(logs[#logs],"id=6467",1,true) and string.find(logs[#logs],"bag_counts=0,24",1,true))
assert(string.find(logs[#logs],"remaining=0",1,true))
assert(GiveItem==restored_give and CheckBagItem==restored_check)
''')

    def test_restores_every_native_function_after_exception_and_preserves_error(self):
        self.runlua(DROP_MOCKS+GROUND+'''
local original_give=GiveItem
function GiveItem(...) error("native failure example") end
local restore=GiveItem
local messages={}
function LG(channel,message) if channel=="owner93_loot_probe" then table.insert(messages,message) end end
-- The original helper catches GiveItem errors and logs a generic failure.
'''+(probe.ROOT/'ground_loot_probe.lua').read_text()+'''
local dead={player=false,attrs={[1]=0},slots={},capacity=24}
Owner57GroundDrop(dead,1000,99)
assert(GiveItem==restore and OwnerLootProbe1.failures==1)
assert(string.find(messages[#messages],"native failure example",1,true))
''')

    def test_outer_failure_is_logged_and_all_functions_are_restored(self):
        self.runlua(DROP_MOCKS+GROUND+'''
function GetKbCap(role) error("capacity read failed") end
local give,check,take,cap=GiveItem,CheckBagItem,TakeItem,GetKbCap
local messages={}
function LG(channel,message) if channel=="owner93_loot_probe" then table.insert(messages,message) end end
'''+(probe.ROOT/'ground_loot_probe.lua').read_text()+'''
local dead={player=false,attrs={[1]=0},slots={},capacity=24}
local ok,message=pcall(Owner57GroundDrop,dead,6467,99)
assert(not ok and string.find(message,"capacity read failed",1,true))
assert(GiveItem==give and CheckBagItem==check and TakeItem==take and GetKbCap==cap)
assert(#Ground==0 and OwnerLootProbe1.failures==1)
assert(string.find(messages[#messages],"capacity read failed",1,true))
''')


if __name__=='__main__':unittest.main()

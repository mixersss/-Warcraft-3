import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import max_forge
import personal_forge
import test_native
from test_gems92 import SETUP
from test_gems98 import EXTRA
import test_lua50


SETUP_MAX=SETUP+EXTRA+r'''
function GetCharName(who)
 if type(who)=='table' then return who.name or 'AnyPlayer' end
 return npc_name or 'Master Forge'
end
function GetChaPos(role) return role.x or 222450,role.y or 270650 end
function GetChaMapName(role) return role.map or 'garner' end
function SystemNotice() end
function InitPage()
 Page={}
 for page=1,32 do
  Page[page]={count=0}
  for row=1,12 do Page[page][row]={} end
 end
end
function Talk(page,text)
 local p=Page[page];p.count=p.count+1;p[p.count].talk=text
end
function Text(page,text,handler,arg)
 local p=Page[page];p.count=p.count+1
 p[p.count].text=text;p[p.count].handler=handler;p[p.count].arg=arg
end
'''

ALL_KINDS=r'''
for _,name in ipairs({'buba','OtherPlayer'}) do
 for _,kind in ipairs({1,2,3,4,5,6,7,8,9,10,11,20,22,23,24,25,26,27,29}) do
  for stone=9,16 do
   local c={id=1,name=name,items={[0]={id=kind==20 and 5287 or 123,kind=kind,forge=0,attrs={[26]=5}}}}
   local target=c.items[0]
   for slot=1,3 do
    local before=TansferNum(target.forge)
    assert(OwnerMaxForgeAction(c,44,slot*100+stone)==1,c.message)
    assert(TansferNum(target.forge)==before)
    assert(OwnerMaxForgeAction(c,44,1)==1,c.message)
   end
   local value=TansferNum(target.forge)
   assert(GetNum_Part1(value)==3)
   assert(GetNum_Part2(value)==stone and GetNum_Part4(value)==stone and GetNum_Part6(value)==stone)
   assert(GetNum_Part3(value)==9 and GetNum_Part5(value)==9 and GetNum_Part7(value)==9)
   assert(target.id==(kind==20 and 5287 or 123) and target.attrs[26]==5)
   assert(not c.paid and c.synced==3 and c.items[1]==nil)
  end
 end
end
'''


class MaxForgeTests(unittest.TestCase):
    def lua(self,code):
        test_native.NativeLuaTests().runlua(SETUP_MAX+max_forge.module_script().decode('cp1251')+code)

    def test_all_players_gems_wearables_three_identical_max_ranks(self):
        self.lua(ALL_KINDS)

    def test_native_row_limit_and_all_24_drop_choices_and_confirmation(self):
        self.lua(r'''
InitPage();OwnMaxForge()
assert(Page[1].count==5 and Page[8][2].arg==1)
local choices=0
for page=1,32 do
 assert(Page[page].count<=12)
 for row=1,Page[page].count do
  local entry=Page[page][row]
  if entry.handler==OwnerMaxForgeAction and entry.arg~=1 then choices=choices+1 end
 end
end
assert(choices==24)
''')

    def test_menu_matches_drop_ids_and_excluded_types_cannot_be_inserted(self):
        import native_gems
        facts=json.loads((max_forge.ROOT/'gem-rules92.json').read_text())['stones']
        expected={int(s['stone_type']) for s in facts if s['item_id'] in native_gems.GEMS}
        self.assertEqual(expected,set(range(9,17)))
        self.lua(r'''
InitPage();OwnMaxForge()
local c={id=1,items={[0]={id=5,kind=26,forge=0,attrs={}}}}
for stone=1,8 do
 for slot=1,3 do assert(OwnerMaxForgeAction(c,44,slot*100+stone)==0) end
end
assert(c.items[0].forge==0)
for slot=1,3 do
 local seen={}
 for row=2,Page[slot*2].count do
  local e=Page[slot*2][row]
  if e.handler==OwnerMaxForgeAction then seen[e.arg-slot*100]=true end
 end
 for stone=1,16 do assert((seen[stone] or false)==(stone>=9)) end
end
''')

    def test_wrong_location_type_changed_item_expiry_and_cross_actor_rejected(self):
        self.lua(r'''
local c={id=1,items={[0]={id=5,kind=26,forge=0,attrs={}}}}
c.x=225750;assert(OwnerMaxForgeAction(c,44,112)==0);c.x=222450
c.map='darkblue';assert(OwnerMaxForgeAction(c,44,112)==0);c.map='garner'
npc_name='Banker';assert(OwnerMaxForgeAction(c,44,112)==0);npc_name=nil
c.items[0].kind=31;assert(OwnerMaxForgeAction(c,44,112)==0);c.items[0].kind=26
local clock=100;os.time=function() return clock end
assert(OwnerMaxForgeAction(c,44,112)==1)
local other={id=2,items=c.items};assert(OwnerMaxForgeAction(other,44,1)==0)
c.items[0].attrs[26]=1
assert(OwnerMaxForgeAction(c,44,1)==0 and c.items[0].forge==0)
assert(OwnerMaxForgeAction(c,44,112)==1);clock=161
assert(OwnerMaxForgeAction(c,44,1)==0 and c.items[0].forge==0)
''')

    def test_write_failure_restores_and_replacing_one_socket_preserves_others(self):
        self.lua(r'''
local c={id=1,items={[0]={id=123,kind=1,forge=3129139159,attrs={[7]=55,[8]=15,[26]=7}}}}
local target=c.items[0]
assert(OwnerMaxForgeAction(c,44,212)==1)
target.fail_once=true
assert(OwnerMaxForgeAction(c,44,1)==0)
assert(TansferNum(target.forge)==3129139159 and target.attrs[7]==55 and target.attrs[8]==15)
assert(OwnerMaxForgeAction(c,44,212)==1)
assert(OwnerMaxForgeAction(c,44,1)==1)
assert(TansferNum(target.forge)==3129129159 and target.attrs[26]==7)
''')

    @unittest.skipUnless(os.environ.get('PIRATIA_LUA50'),'Set PIRATIA_LUA50')
    def test_classic_vm_real_operations_and_sdk_rows(self):
        checker=test_lua50.Classic50Tests()
        checker.run_classic(SETUP_MAX+max_forge.module_script().decode('cp1251')+ALL_KINDS+'''
InitPage();OwnMaxForge();assert(Page[1].count==5)
for page=1,32 do assert(Page[page].count<=12) end
''')

    @unittest.skipUnless(os.environ.get('PIRATIA_LUA50'),'Set PIRATIA_LUA50')
    def test_loader_isolates_missing_bad_and_runtime_failure_from_existing_npcs(self):
        with tempfile.TemporaryDirectory() as directory:
            module=Path(directory)/'module.lua';script=Path(directory)/'test.lua'
            for content in (None,b'not valid Lua %',b'error("runtime failure")',max_forge.module_script()):
                if content is None:
                    module.unlink(missing_ok=True)
                else:module.write_bytes(content)
                code='''
function GetResPath(path) return MODULE_PATH end
function SystemNotice() end
function LG() end
function JumpPage() end
function CloseTalk() end
function InitPage()
 Page={};for p=1,32 do Page[p]={count=0};for r=1,12 do Page[p][r]={} end end
end
function Talk(p,t) Page[p].count=Page[p].count+1;Page[p][Page[p].count].talk=t end
function Text(p,t,h,a) Page[p].count=Page[p].count+1;Page[p][Page[p].count].func=h end
NpcInfoList={[1]={original=true}};local previous=NpcInfoList[1]
'''.replace('MODULE_PATH',repr(str(module)))+max_forge.LOADER.decode('ascii')+'''
InitPage();OwnMaxForge()
assert(Page[1].count>=2 and Page[1].count<=12)
assert(NpcInfoList[1]==previous and previous.original)
'''
                script.write_text(code)
                result=subprocess.run([os.environ['PIRATIA_LUA50'],str(script)],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)


class MaxForgeInstallerTests(unittest.TestCase):
    def fixture(self,root):
        import struct
        resource,_=test_native.fixture(root)
        rows,records=max_forge.city.validate_npcs((resource/personal_forge.TEXT).read_bytes(),(resource/personal_forge.BINARY).read_bytes())
        r=rows[0];r[1]=b'Banker Monica';r[5]=r[6]=b'222050,270400';r[11]=b'r_talk13'
        record=bytearray(records[0]);record[8:48]=r[1].ljust(40,b'\0');record[108:236]=r[1].ljust(128,b'\0')
        record[394:410]=r[11].ljust(16,b'\0');struct.pack_into('<iiii',record,244,222050,270400,222050,270400)
        records[0]=record
        (resource/personal_forge.TEXT).write_bytes(b'\n'.join(b'\t'.join(row) for row in rows.values())+b'\n')
        (resource/personal_forge.BINARY).write_bytes(struct.pack('<I',428)+b''.join(records))
        paths=(personal_forge.SCRIPT,personal_forge.SDK,personal_forge.TEXT,personal_forge.BINARY,Path('ItemInfo.txt'),Path('ItemInfo.bin'))
        (resource/personal_forge.MARKER).write_text(json.dumps({'installed_sha256':{p.as_posix():hashlib.sha256((resource/p).read_bytes()).hexdigest() for p in paths}}))
        return resource

    def test_one_actor_preserves_old_rows_prices_and_sdk_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            resource=self.fixture(Path(directory));paths=[p for p in resource.rglob('*') if p.is_file()]
            original={p:p.read_bytes() for p in paths}
            changes=max_forge.plan(resource)
            self.assertEqual({p:p.read_bytes() for p in paths},original)
            self.assertTrue(changes[resource/personal_forge.BINARY].startswith(original[resource/personal_forge.BINARY]))
            self.assertTrue(changes[resource/personal_forge.SCRIPT].startswith(original[resource/personal_forge.SCRIPT]))
            self.assertEqual(changes[resource/personal_forge.SDK].replace(max_forge.DISPATCH,b''),original[resource/personal_forge.SDK])
            self.assertNotIn(resource/'ItemInfo.txt',changes);self.assertNotIn(resource/'ItemInfo.bin',changes)
            for path,raw in changes.items():path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            self.assertEqual(max_forge.plan(resource),{})
            rows,_=max_forge.city.validate_npcs((resource/personal_forge.TEXT).read_bytes(),(resource/personal_forge.BINARY).read_bytes())
            self.assertEqual(sum(row[11]==max_forge.ACTOR for row in rows.values()),1)
            receipt=json.loads((resource/personal_forge.MARKER).read_text())
            for path,h in receipt['installed_sha256'].items():self.assertEqual(hashlib.sha256((resource/path).read_bytes()).hexdigest(),h)

    def test_changed_module_receipt_or_existing_script_is_refused(self):
        for target in ('module','script','marker'):
            with self.subTest(target=target),tempfile.TemporaryDirectory() as directory:
                resource=self.fixture(Path(directory))
                for path,raw in max_forge.plan(resource).items():path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
                p=resource/({'module':max_forge.MODULE,'script':personal_forge.SCRIPT,'marker':max_forge.MARKER}[target])
                if target=='marker':p.write_text('{}')
                else:p.write_bytes(p.read_bytes()+b'-- changed')
                with self.assertRaises(ValueError):max_forge.plan(resource)

    def test_known_incompatible98_script_is_rejected_before_adding_npc(self):
        with tempfile.TemporaryDirectory() as directory:
            resource=self.fixture(Path(directory));path=resource/personal_forge.SCRIPT
            path.write_bytes(path.read_bytes()+b'local selected_socket=(action-12)%3+1')
            with self.assertRaisesRegex(ValueError,'Alpha98 Fix01'):max_forge.plan(resource)
            self.assertFalse((resource/max_forge.MODULE).exists())


class RecompiledNpcTests(unittest.TestCase):
    def fixture(self,root):
        import struct
        r=MaxForgeInstallerTests().fixture(root)
        rows,records=max_forge.city.validate_npcs((r/personal_forge.TEXT).read_bytes(),(r/personal_forge.BINARY).read_bytes())
        rebuilt=[]
        for record in records:
            record=bytearray(record);row=rows[struct.unpack_from('<I',record,4)[0]]
            struct.pack_into('<H',record,236,int(row[2]))
            struct.pack_into('<I',record,240,int(row[4]))
            struct.pack_into('<H',record,260,int(row[7]) & 65535)
            struct.pack_into('<H',record,264,int(row[9]))
            record[266:394]=row[10].ljust(128,b'\0')
            record[410:426]=row[12].ljust(16,b'\0');rebuilt.append(record)
        binary=struct.pack('<I',428)+b''.join(rebuilt)
        (r/personal_forge.BINARY).write_bytes(binary)
        path=r/personal_forge.MARKER;receipt=json.loads(path.read_text())
        receipt['installed_sha256'][personal_forge.BINARY.as_posix()]=max_forge.digest(binary)
        path.write_text(json.dumps(receipt))
        return r

    def recompile(self,r,offset=52):
        p=r/personal_forge.BINARY;b=bytearray(p.read_bytes());b[4+offset]^=1;p.write_bytes(b)

    def test_only_bin_mismatch_preserves_every_old_byte_and_records_reconciliation(self):
        with tempfile.TemporaryDirectory() as directory:
            r=self.fixture(Path(directory));self.recompile(r)
            before=(r/personal_forge.BINARY).read_bytes()
            receipt_before=json.loads((r/personal_forge.MARKER).read_text())
            changes=max_forge.plan(r)
            self.assertTrue(changes[r/personal_forge.BINARY].startswith(before))
            self.assertEqual((r/personal_forge.BINARY).read_bytes(),before)
            receipt=json.loads(changes[r/personal_forge.MARKER])
            proof=receipt['master_forge_preserved_binary']
            self.assertEqual(proof['preserved_input_sha256'],max_forge.digest(before))
            self.assertEqual(proof['previous_receipt_sha256'],receipt_before['installed_sha256'][personal_forge.BINARY.as_posix()])
            for path,raw in changes.items():path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            self.assertEqual(max_forge.plan(r),{})

    def test_mismatch_in_another_receipt_file_is_not_accepted(self):
        for target in (personal_forge.TEXT,personal_forge.SDK,Path('ItemInfo.txt'),Path('ItemInfo.bin')):
            with self.subTest(target=target),tempfile.TemporaryDirectory() as directory:
                r=self.fixture(Path(directory));self.recompile(r)
                p=r/target;p.write_bytes(p.read_bytes()+b'\n')
                with self.assertRaises(ValueError):max_forge.plan(r)
                self.assertFalse((r/max_forge.MODULE).exists())

    def test_changed_npc_fields_and_duplicate_ids_are_rejected(self):
        for field in (236,240,260,264,266,410,'duplicate'):
            with self.subTest(field=field),tempfile.TemporaryDirectory() as directory:
                r=self.fixture(Path(directory))
                if field=='duplicate':
                    p=r/personal_forge.BINARY;b=p.read_bytes();p.write_bytes(b[:432]+b[4:432])
                else:self.recompile(r,field)
                with self.assertRaises(ValueError):max_forge.plan(r)
                self.assertFalse((r/max_forge.MODULE).exists())

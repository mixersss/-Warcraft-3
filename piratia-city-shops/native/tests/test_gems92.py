import json
import struct
import tempfile
import unittest
from pathlib import Path

import gem_upgrade as upgrade
import personal_forge
import test_native


SETUP=r'''
LUA_TRUE=1;LUA_FALSE=0;ITEMATTR_VAL_FUSIONID=7;ITEMATTR_VAL_LEVEL=8
StoneEff={};StoneTpye_ID={};StoneEff_Num=16
local bonuses={4,6,10,5,5,100,2,1,5,5,5,5,50,3,500,5}
local ids={878,879,880,881,882,883,884,887,860,861,862,863,864,865,866,1012}
for i=1,16 do StoneEff[i]=bonuses[i];StoneTpye_ID[i]=ids[i] end
function IsPlayer() return 1 end
function GetCharID(role) return role.id end
function GetChaPos() return 225750,277050 end
function GetChaMapName() return 'garner' end
function GetChaItem(role,bag,slot) return role.items[slot] end
function GetItemID(item) return item.id end
function GetItemName(id) return tostring(id) end
function GetItemType(item) return item.kind end
function GetItemAttr(item,key) return (item.attrs or {})[key] or 0 end
function SetItemAttr(item,key,value) item.attrs[key]=value end
function TansferNum(value) return value%4294967296 end
function GetItemForgeParam(item) return item.forge or 0 end
function SetItemForgeParam(item,_,value)
 if item.reject then return end
 if item.fail_once then item.fail_once=nil;error('simulated write failure') end
 item.forge=value
end
function GetNum_Part1(v) return math.floor(v/1000000000) end
function GetNum_Part2(v) return math.floor(v/10000000)%100 end
function GetNum_Part3(v) return math.floor(v/1000000)%10 end
function GetNum_Part4(v) return math.floor(v/10000)%100 end
function GetNum_Part5(v) return math.floor(v/1000)%10 end
function GetNum_Part6(v) return math.floor(v/10)%100 end
function GetNum_Part7(v) return v%10 end
function SetNum_Part1(v,n) return v%1000000000+n*1000000000 end
function Get_StoneLv(item) return item.rank or 1 end
function GetStone_TypeID(item) return item.stone end
function check_item_final_data(item)
 item.final=(item.attrs[26] or 0)+GetNum_Part3(TansferNum(item.forge or 0))*StoneEff[12]
end
function SetChaKitbagChange() end
function SynChaKitbag(role) role.synced=(role.synced or 0)+1 end
function RemoveChaItem() error('transfer must not consume equipment') end
function SendMissionPage(role,npc,page,message,options,count)
 assert(count==#options);role.message=message
end
function Talk() end
function Text() end
function CloseTalk() end
function JumpPage() end
function LG() end
'''


class Gem92Tests(unittest.TestCase):
    def test_forge_merchant_has_visible_first_transfer_and_working_confirmation_page(self):
        setup=SETUP+'''
local rows={}
function Talk(page,text) rows[page]=rows[page] or {};table.insert(rows[page],{talk=text}) end
function Text(page,text,func,arg) rows[page]=rows[page] or {};table.insert(rows[page],{text=text,func=func,arg=arg}) end
function get_rows() return rows end
'''
        test_native.NativeLuaTests().runlua(setup+personal_forge.forge_script()+'''
OwnerForge();local pages=get_rows()
for _,page in pairs(pages) do assert(#page<=12) end
assert(pages[1][2].func==OwnerPersonalForgeAction and pages[1][2].arg==11)
assert(pages[2][2].func==OwnerPersonalForgeAction and pages[2][2].arg==4)
function GetChaPos() return 219750,270350 end
local c={id=1,items={[0]={id=1,kind=1,forge=1121000000,attrs={}},[1]={id=2,kind=26,forge=0,attrs={}}}}
assert(OwnerPersonalForgeAction(c,44,11)==1)
assert(OwnerPersonalForgeAction(c,44,4)==1)
assert(TansferNum(c.items[0].forge)==0 and TansferNum(c.items[1].forge)==1121000000)
''')

    def test_empty_head_apparel_accepts_transferred_gems_without_fusion(self):
        self.lua('''
for _,identity in ipairs({5037,5287,5537,5553,5569,5577,5593,5661,5677}) do
local old={id=114,kind=1,forge=3129139159,attrs={}}
local head={id=identity,kind=20,forge=0,attrs={}}
local role={id=7,items={[0]=old,[1]=head}}
assert(OwnerPersonalForgeAction(role,44,11)==1)
assert(OwnerPersonalForgeAction(role,44,4)==1)
assert(TansferNum(old.forge)==0 and TansferNum(head.forge)==3129139159)
assert(head.attrs[7]==nil and head.id==identity)
end
''')

    def lua(self,code):
        test_native.NativeLuaTests().runlua(SETUP+personal_forge.forge_script()+code)

    def test_all_registered_gems_accept_all_wearables_and_bonuses_double_once(self):
        self.lua('''
assert(StoneEff[12]==10 and StoneEff[13]==100 and StoneEff[15]==1000)
for i=1,100 do assert(Owner92RefreshGemRules()) end
assert(StoneEff[12]==10 and StoneEff[13]==100 and StoneEff[15]==1000)
for _,kind in ipairs({1,2,3,4,5,6,7,8,9,10,11,20,22,23,24,25,26,27,29}) do
 assert(CheckItem_CanJinglian({kind=kind})==1)
 for _,id in pairs(StoneTpye_ID) do
  assert(Check_StoneItemType({kind=kind},{kind=49,id=id},{kind=50})==1)
  assert(Check_StoneItemType({kind=kind},{kind=50},{kind=49,id=id})==1)
 end
end
assert(CheckItem_CanJinglian({kind=31})==0)
assert(Check_StoneItemType({kind=26},{kind=49,id=999999},{kind=50})==0)
assert(Check_StoneItemType({kind=26},{kind=49,id=863},{kind=31})==0)
''')

    def test_unsigned_three_socket_forge_moves_and_preserves_both_base_items(self):
        self.lua('''
local value=3129139159
local old={id=5100,kind=1,forge=value,attrs={[26]=5,[7]=123,[8]=15}}
local new={id=5200,kind=26,forge=0,attrs={[26]=20,[7]=124,[8]=3}}
local c={id=100,items={[0]=old,[1]=new}}
assert(OwnerPersonalForgeAction(c,44,11)==1)
assert(TansferNum(old.forge)==value and new.forge==0)
assert(OwnerPersonalForgeAction(c,44,4)==1)
assert(TansferNum(old.forge)==0 and TansferNum(new.forge)==value)
assert(old.id==5100 and new.id==5200 and old.attrs[26]==5 and new.attrs[26]==20)
assert(old.attrs[7]==123 and new.attrs[7]==124 and old.attrs[8]==15 and new.attrs[8]==3)
assert(old.final==5 and new.final==110 and c.synced==1)
assert(OwnerPersonalForgeAction(c,44,4)==0)
''')

    def test_transfer_rejects_forged_recipient_and_modified_or_expired_quote(self):
        self.lua('''
local c={id=1,items={[0]={id=1,kind=1,forge=1121000000,attrs={}},[1]={id=2,kind=26,forge=1000000000,attrs={}}}}
assert(OwnerPersonalForgeAction(c,44,11)==0)
c.items[1].forge=0
assert(OwnerPersonalForgeAction(c,44,11)==1)
c.items[0].attrs[26]=1
assert(OwnerPersonalForgeAction(c,44,4)==0)
assert(c.items[0].forge==1121000000 and c.items[1].forge==0)
local now=100;os.time=function() return now end
assert(OwnerPersonalForgeAction(c,44,11)==1);now=200
assert(OwnerPersonalForgeAction(c,44,4)==0)
assert(c.items[0].forge==1121000000 and c.items[1].forge==0)
''')

    def test_transfer_write_failure_restores_original_without_duplication(self):
        self.lua('''
for _,failure in ipairs({'reject','fail_once'}) do
 local old={id=1,kind=1,forge=1121000000,attrs={[26]=5}}
 local new={id=2,kind=26,forge=0,attrs={[26]=20}}
 local c={id=100,items={[0]=old,[1]=new}}
 assert(OwnerPersonalForgeAction(c,44,11)==1)
 new[failure]=true
 assert(OwnerPersonalForgeAction(c,44,4)==0)
 assert(TansferNum(old.forge)==1121000000 and TansferNum(new.forge)==0)
 assert(old.attrs[26]==5 and new.attrs[26]==20)
end
''')

    def test_descriptions_only_touch_verified_descriptor_bytes_and_are_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            server,client=test_native.fixture(Path(directory))
            raw=(server/'ItemInfo.bin').read_bytes();patched=upgrade.patch_binary(raw)
            self.assertEqual(upgrade.patch_binary(patched),patched)
            ids={s['item_id'] for s in upgrade.FACTS['stones']}
            for pos in range(4,len(raw),868):
                identity=struct.unpack_from('<I',raw,pos+4)[0]
                if identity in ids:
                    self.assertEqual(raw[pos:pos+600],patched[pos:pos+600])
                    self.assertEqual(raw[pos+856:pos+868],patched[pos+856:pos+868])
                    self.assertIn('+',patched[pos+600:pos+856].split(b'\0')[0].decode('cp1251'))
                else:self.assertEqual(raw[pos:pos+868],patched[pos:pos+868])
            hints=b'-- unrelated lua stays byte exact\r\n'
            updated=upgrade.patch_hints(hints)
            self.assertTrue(updated.startswith(hints));self.assertEqual(upgrade.patch_hints(updated),updated)
            test_native.NativeLuaTests().runlua(updated.decode('ascii')+'''
assert(ItemHint_YanStrS(9):find('90',1,true))
assert(ItemHint_GaNaZhiShen(9):find('90',1,true))
assert(ItemHint_LongZhiXin(9):find('9000',1,true))
''')


if __name__=='__main__':unittest.main()

import unittest
import personal_forge
import test_native
from test_gems92 import SETUP


EXTRA = r"""
function put(v,d,n,b) return v+(n-math.floor(v/d)%b)*d end
function SetNum_Part2(v,n) return put(v,10000000,n,100) end
function SetNum_Part3(v,n) return put(v,1000000,n,10) end
function SetNum_Part4(v,n) return put(v,10000,n,100) end
function SetNum_Part5(v,n) return put(v,1000,n,10) end
function SetNum_Part6(v,n) return put(v,10,n,100) end
function SetNum_Part7(v,n) return put(v,1,n,10) end
function CheckBagItem(c,id)
 local n=0;for _,item in pairs(c.items) do if item.id==id then n=n+(item.count or 1) end end;return n
end
function RemoveChaItem(c,id,n,bag,slot)
 if c.fail then return 0 end
 assert(c.items[slot].id==id);c.items[slot]=nil;c.paid=(c.paid or 0)+n;return 1
end
function GetKbCap() return 48 end
function DelBagItem(c,id,n)
 if c.fail then return 0 end
 local needed=n
 for slot=2,3 do local it=c.items[slot];if it and it.id==id then
 local take=math.min(n,it.count);it.count=it.count-take;n=n-take
 if it.count==0 then c.items[slot]=nil end end end
 if n==0 then c.paid=(c.paid or 0)+needed;return 1 end;return 0
end
function gem(c,rank,typ,slot)
 c.items[slot or 2]={id=StoneTpye_ID[typ or 12],stone=typ or 12,rank=rank or 1,kind=49,attrs={}}
end
function perform(c,action)
 assert(OwnerPersonalForgeAction(c,44,action)==1,c.message)
 assert(OwnerPersonalForgeAction(c,44,4)==1,c.message)
end
"""


class Gem98Tests(unittest.TestCase):
    def lua(self, code):
        test_native.NativeLuaTests().runlua(SETUP+EXTRA+personal_forge.forge_script()+code)

    def test_three_identical_gems_independent_upgrade_all_wearables_and_rank_cap(self):
        self.lua(r"""
function GetChaPos() return 219750,270350 end
for _,kind in ipairs({1,2,3,4,5,6,7,8,9,10,11,20,22,23,24,25,26,27,29}) do
 local c={id=1,items={[0]={id=kind==20 and 5287 or 123,kind=kind,attrs={}}}}
 local target=c.items[0]
 for action=12,14 do gem(c);perform(c,action) end
 assert(TansferNum(target.forge)==3121121121 and c.paid==3)
 -- Improve the middle socket; the first and third stay rank one.
 gem(c);perform(c,13);assert(TansferNum(target.forge)==3121122121)
 for rank=3,9 do gem(c,rank-1);perform(c,13) end
 assert(TansferNum(target.forge)==3121129121)
 gem(c,9);assert(OwnerPersonalForgeAction(c,44,13)==0)
 -- A maxed middle slot must not prevent improving another slot, including material in bag4.
 gem(c,1,12,3);perform(c,17);assert(TansferNum(target.forge)==3121129122)
 assert(OwnerPersonalForgeAction(c,44,4)==0)
end
""")

    def test_wrong_type_stale_quote_and_failed_payment_preserve_equipment(self):
        self.lua(r"""
local c={id=2,items={[0]={id=5,kind=25,forge=3121121121,attrs={[26]=7}}}}
gem(c,1,13);assert(OwnerPersonalForgeAction(c,44,12)==0)
assert(TansferNum(c.items[0].forge)==3121121121 and c.items[2])
gem(c);assert(OwnerPersonalForgeAction(c,44,12)==1)
c.items[0].forge=3122121121
assert(OwnerPersonalForgeAction(c,44,4)==0 and c.items[2] and not c.paid)
c.items[0].forge=3121121121;c.fail=true
gem(c);assert(OwnerPersonalForgeAction(c,44,12)==1)
assert(OwnerPersonalForgeAction(c,44,4)==0)
assert(TansferNum(c.items[0].forge)==3121121121 and c.items[0].attrs[26]==7 and c.items[2])
""")

    def test_ground_stack_cost_and_choosing_third_socket_first(self):
        self.lua(r"""
ForgeGroundStacks={[6403]=863};StoneTpye_ID_Num=16
local c={id=3,items={[0]={id=123,kind=26,forge=0,attrs={}}}}
c.items[2]={id=6403,kind=31,count=4,attrs={}}
perform(c,14);assert(TansferNum(c.items[0].forge)==3000000121)
perform(c,12);perform(c,13)
assert(TansferNum(c.items[0].forge)==3121121121)
perform(c,14);assert(TansferNum(c.items[0].forge)==3121121122 and c.paid==4)
assert(OwnerPersonalForgeAction(c,44,14)==0)
c.items[3]={id=6403,kind=31,count=2,attrs={}}
perform(c,17);assert(TansferNum(c.items[0].forge)==3121121123 and c.paid==6)
""")

    def test_public_and_private_menus_offer_six_socket_choices_within_sdk_limit(self):
        self.lua(r"""
local pages={}
function Talk(p,t) pages[p]={t} end
function Text(p,t,f,a) table.insert(pages[p],{f=f,a=a}) end
for _,menu in ipairs({OwnerForge,OwnForgePrivate}) do
 pages={};menu()
 for _,rows in pairs(pages) do assert(#rows<=12) end
 local seen={};for _,row in ipairs(pages[6]) do if type(row)=='table' and row.f==OwnerPersonalForgeAction then seen[row.a]=true end end
 for a=12,17 do assert(seen[a]) end
 assert(pages[2][2].a==4)
end
""")

import unittest

import test_native
import world_expansion


class EquipmentMenuFixTests(unittest.TestCase):
    def test_first_choice_has_all_21_buyable_weapons_and_preserves_every_armour_page(self):
        test_native.NativeLuaTests().runlua('''
table.getn=function(t) return #t end
GetResPath=nil
local before={}
for i,page in ipairs(OwnerNativeShops.equipment.pages) do before[i]=page[2] end
'''+world_expansion.world_script().decode('ascii')+'''
local pages={}
function Talk(p,text) pages[p]=pages[p] or {};table.insert(pages[p],{talk=text}) end
function Text(p,text,func,a,b) pages[p]=pages[p] or {};table.insert(pages[p],{text=text,func=func,a=a,b=b}) end
OwnerEquipment()
assert(#pages[1]==9 and pages[1][2].func==OwnerOpenTrade and pages[1][2].b==5)
assert(string.find(pages[1][2].text,"Drakan",1,true))
assert(#OwnerNativeShops.equipment.pages==#before)
local reachable={}
for _,row in ipairs(pages[1]) do if row.func==OwnerOpenTrade then reachable[row.b]=true end end
for i,armour in ipairs(before) do
 assert(reachable[i] and OwnerNativeShops.equipment.pages[i][2]==armour)
end
local stock=OwnerNativeShops.equipment.pages[5]
assert(Trade==stock and stock[1].count==21 and stock[2].count==4)
local seen={}
for index,id in ipairs(stock[1].item) do
 assert(not seen[id]);seen[id]=true
 Prices[id]=1800000;Stacks[id]=1
 local player=Fresh();player.gold=4000000
 local npc={id=515}
 assert(OwnerOpenTrade(player,npc,"equipment",5)==1 and player.opened==stock)
 assert(OwnerNativeBuy(player,npc,stock,0,index-1,0,1)==1)
 assert(player.bag[id]==1 and player.gold==2200000)
end
assert(seen[114] and seen[110] and seen[2331] and seen[2344])
''')

    def test_bot_offer_mapping_uses_same_visible_page_and_retains_armour(self):
        native=test_native.native
        report={'npc_ids':list(range(100,108)),
                'positions_m':[s['position_m'] for s in test_native.CAT['shops']],
                'equipment_weapons94':{str(i):p for i,p in world_expansion.WEAPONS.items()},
                'equipment_weapon_page':5}
        overlay=native.make_overlay(test_native.CAT,report)
        actor=next(n for n in overlay['npcs'] if n['script_function']=='OwnerEquipment')
        for identity in world_expansion.WEAPONS:
            self.assertIn(identity,actor['offers'])
            self.assertEqual(actor['menu_pages'][str(identity)],5)
            self.assertEqual(overlay['prices'][str(identity)],1_800_000)
        self.assertIn(845,actor['offers'])
        self.assertEqual(actor['menu_pages']['845'],5)
        self.assertEqual(actor['menu_labels']['5'],'Lv75 WEAPONS: Drakan / Abaddon')


if __name__=='__main__':unittest.main()

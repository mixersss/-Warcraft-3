-- WORLD_EXPANSION_BEGIN
local ground_stones = {860,861,862,863,864,865,866,1012}
ForgeGroundStacks = {}
ForgeLegacyItems = {}
for offset=0,29 do ForgeLegacyItems[6410+offset]=5618+offset end
for offset,id in ipairs(ground_stones) do
    ForgeGroundStacks[5608+offset]=id
    ForgeGroundStacks[6399+offset]=id
    ForgeLegacyItems[6399+offset]=5608+offset
end

local function supply_page(weapons, armour, goods, key)
    return {tp=TRADE_NOMAL, berth=-1, owner_native_shop=key,
            [1]={itemtype=0,count=table.getn(weapons),item=weapons,price={}},
            [2]={itemtype=1,count=table.getn(armour),item=armour,price={}},
            [3]={itemtype=2,count=table.getn(goods),item=goods,price={}},
            [4]={itemtype=3,count=0,item={},price={}}}
end

OwnerNativeShops["forge-supply"] = {pages={
    supply_page({},{},{4019,1849,3122,3134,3135,4020,3123,3124,3136,3137,4021,3125,3126,3138,3139,4022,1078,1079,1084,1085,3127,3128,3099,3140,4023,1080,1082,1088,1087,1860,4024,1083,1089,1090,4025,4026},"forge-supply"),
    supply_page({},{},{4027,4028},"forge-supply"),
    supply_page({},{},{1067,1068,1069,1070,1135,2372,1137,1146,1145,1136,1138,1150,1152,2673,1139,2677,1140,1141,1142,1143,1151,2678,2236,2721,2373,2730,2729,2720,2719,2722,2724,2734,2736,2737,2723,2741},"forge-supply"),
    supply_page({},{},{2725,2726,2727,2735,2742,2750,2375,2745,2754,2753,2744,2743,2746,2758,2760,2761,2747,2765,2748,2749,2751,2759,2766,2769,2379,2778,2777,2768,2767,2770,2782,2784,2785,2771,2789,2772},"forge-supply"),
    supply_page({},{},{2773,2774,2775,2783,2790,2793,2380,2802,2801,2792,2791,2794,2806,2808,2809,2795,2796,2813,2797,2798,2799,2807,2814},"forge-supply")
}}
function ForgeSupply()
    Talk(1,"Cooking and Manufacturing")
    Trade=OwnerNativeShops["forge-supply"].pages[1]
    Text(1,"Cooking 1",OwnerOpenTrade,"forge-supply",1)
    Text(1,"Cooking 2",OwnerOpenTrade,"forge-supply",2)
    Text(1,"Manufacturing 1",OwnerOpenTrade,"forge-supply",3)
    Text(1,"Manufacturing 2",OwnerOpenTrade,"forge-supply",4)
    Text(1,"Manufacturing 3",OwnerOpenTrade,"forge-supply",5)
    Text(1,"Close",CloseTalk)
end

-- Native purchase initializes equipment produced by the manufacturing recipe.
local craft_tools={[1067]=true,[1068]=true,[1069]=true,[1070]=true,[2236]=true}
local prior_native_buy=OwnerNativeBuy
local prior_create=Creat_Item
local tool_purchase
if type(prior_native_buy)=="function" and type(prior_create)=="function" then
    function OwnerNativeBuy(character,npc,trade,itemtype,index1,index2,count)
        local selected=OwnerNativeSelection[character]
        local page=selected and OwnerNativeShops["forge-supply"].pages[selected.page]
        local identity
        if trade.owner_native_shop=="forge-supply" and itemtype==2 and type(index1)=="number" and page then
            identity=page[3].item[index1+1]
        end
        if not craft_tools[identity] then return prior_native_buy(character,npc,trade,itemtype,index1,index2,count) end
        local previous=tool_purchase
        tool_purchase=identity
        local ok,result=pcall(prior_native_buy,character,npc,trade,itemtype,index1,index2,count)
        tool_purchase=previous
        if not ok then error(result) end
        return result
    end
    function Creat_Item(item,kind,level,event)
        local attrs={prior_create(item,kind,level,event)}
        if tool_purchase and event==NPC_SALE and GetItemID(item)==tool_purchase then
            SetItemAttr(item,ITEMATTR_VAL_STR,tool_purchase==2236 and 20 or 1)
            if tool_purchase~=2236 then
                SetItemAttr(item,ITEMATTR_MAXENERGY,10000)
                SetItemAttr(item,ITEMATTR_ENERGY,1)
            end
        end
        return unpack(attrs)
    end
end

local equipment = OwnerNativeShops["equipment"].pages
local weapon_page = table.getn(equipment)+1
equipment[weapon_page] = supply_page(
    {2331,2332,2333,2334,2335,2336,2337,2338,2339,2340,2341,2342,2343,2344},
    {},{},"equipment")
local drakan_page=table.getn(equipment)+1
equipment[drakan_page]=supply_page({114,116,118,120,151,110,112},{},{},"equipment")
local prior_equipment=OwnerEquipment
function OwnerEquipment()
    prior_equipment()
    Text(1,"Abaddon weapons Lv75",OwnerOpenTrade,"equipment",weapon_page)
    Text(1,"Lv75 Drakan / Colossus / Twilight",OwnerOpenTrade,"equipment",drakan_page)
end

local masks={}
local function level_trophy(level)
    if level and level>=40 and level<80 then return 6450+level-40 end
    if level and level>=10 and level<=309 then return 5618+math.floor(level/10)-1 end
end

-- The older ground mechanism is a fallback for full monster tables.
function Owner56GroundGem(dead, attacker)
    if IsPlayer(dead)~=0 or IsPlayer(attacker)~=1 or GetChaAttr(dead,ATTR_HP)>0 then return end
    if Owner56MonsterModels and not Owner56MonsterModels[GetChaTypeID(dead)] then return end
    Owner56GemStats.kills=Owner56GemStats.kills+1
    Owner57GroundDrop(dead,1000,99)
    -- Independent server rolls, outside MF_RAID/luck/x10. Original IDs only.
    if math.random(1,100)<=10 then
        Owner57GroundDrop(dead,684,99)
        Owner56GemStats.new_scrolls=(Owner56GemStats.new_scrolls or 0)+1
    end
    if math.random(1,100)<=5 then
        Owner57GroundDrop(dead,1092,99)
        Owner56GemStats.old_scrolls=(Owner56GemStats.old_scrolls or 0)+1
    end
    local model=GetChaTypeID(dead)
    local level=GetChaAttr(dead,ATTR_LV)
    local trophy=level_trophy(level)
    if trophy and ((level>=40 and level<80) or not (masks[model] and masks[model].trophy)) then
        local before=Owner56GemStats.ground or 0
        Owner57GroundDrop(dead,trophy,99)
        if (Owner56GemStats.ground or 0)==before+1 then
            Owner56GemStats.ground=before
            Owner56GemStats.trophies=(Owner56GemStats.trophies or 0)+1
        end
    end
    if math.random(1,100)>3 then return end
    Owner56GemStats.rolls=Owner56GemStats.rolls+1
    Owner57GroundDrop(dead,Owner56GemIDs[math.random(1,8)],1)
end

-- Ordinary drops use indices into the compact positive ID/rate list.
-- Mission drops are evaluated separately by the engine.
local replaced={[1000]=true,[684]=true,[1092]=true}
local iterate=string.gmatch or string.gfind
local function fields(line, delimiter)
    local values={}
    for field in iterate(line..delimiter,"(.-)"..delimiter) do table.insert(values,field) end
    return values
end

-- Audited valuable original drops and two dungeon passes.
local retained={[684]=true,[938]=true,[2374]=true,[2843]=true,[2844]=true,[3141]=true,[4915]=true}
local function keep_drop(id, kind)
    if replaced[id] then return false end -- supplied by Owner56GroundGem
    if ForgeGroundStacks[id] then return false end -- retire old ground aliases
    if retained[id] or (id>=2461 and id<=2487) or (id>=5618 and id<=5647)
            or (id>=6410 and id<=6439) or (id>=6450 and id<=6489) then return true end
    if not kind then return true end -- a custom item absent from the text table
    return (kind>=1 and kind<=11) or (kind>=18 and kind<=27) or kind==29
           or kind==44 or kind==49 or kind==50
end

if type(GetResPath)=="function" then
    local items=io.open(GetResPath("ItemInfo.txt"),"rb")
    local characters=io.open(GetResPath("CharacterInfo.txt"),"rb")
    if items and characters then
        local kinds={}
        for line in items:lines() do
            local columns=fields(line,"\t")
            local id=tonumber(columns[1])
            if id then kinds[id]=tonumber(columns[11]) end
        end
        for line in characters:lines() do
            local columns=fields(line,"\t")
            local model=tonumber(columns[1])
            if model and tonumber(columns[5])==5 and columns[47] and columns[48] then
                local ids,rates=fields(columns[47],","),fields(columns[48],",")
                local entry={mask={},rates={}}
                local level=tonumber(columns[61])
                local trophy=level_trophy(level)
                for index,field in ipairs(ids) do
                    local id,rate=tonumber(field),tonumber(rates[index])
                    if id and id>0 and rate and rate>0 then
                        table.insert(entry.rates,rate)
                        local slot=table.getn(entry.rates)
                        if id==trophy or (level and level>=40 and level<80 and
                                (id==5618+math.floor(level/10)-1 or id==6410+math.floor(level/10)-1)) then entry.trophy=slot
                        elseif not keep_drop(id,kinds[id]) then entry.mask[slot]=true end
                    end
                end
                if next(entry.mask) or entry.trophy then masks[model]=entry end
            end
        end
    elseif type(LG)=="function" then
        LG("owner90_loot","Ordinary loot filter needs ItemInfo.txt and CharacterInfo.txt.")
    end
    if items then items:close() end
    if characters then characters:close() end
end

local active
local prior_fall=SetItemFall
if type(prior_fall)=="function" then
    function SetItemFall(count,a1,a2,a3,a4,a5,a6,a7,a8,a9,a10)
        local slots={a1,a2,a3,a4,a5,a6,a7,a8,a9,a10}
        if not active then return prior_fall(count,unpack(slots)) end
        local kept={}
        for i=1,count do
            if slots[i]~=active.slot then table.insert(kept,slots[i]) end
        end
        if active.award then table.insert(kept,active.slot) end
        active.emitted=true
        return prior_fall(table.getn(kept),unpack(kept))
    end
end

if type(Owner56OriginalDropCheck)=="function" then
    local logged={}
    function Check_Baoliao(attacker,defender,a1,a2,a3,a4,a5,a6,a7,a8,a9,a10)
        local previous,previous_active=Owner56FallFilter,active
        Owner56FallFilter,active=nil,nil
        local args={a1,a2,a3,a4,a5,a6,a7,a8,a9,a10}
        if IsPlayer(defender)==0 then
            local model=GetChaTypeID(defender)
            local entry=masks[model]
            if entry then
                local match=table.getn(entry.rates)==table.getn(args)
                for index,rate in ipairs(entry.rates) do
                    if args[index]~=rate then match=false; break end
                end
                if match then
                    Owner56FallFilter=entry.mask
                    if entry.trophy and type(prior_fall)=="function" then
                        local level=GetChaAttr(defender,ATTR_LV)
                        active={slot=entry.trophy,award=IsPlayer(attacker)==1 and not (level>=40 and level<80)}
                    end
                elseif not logged[model] then
                    logged[model]=true
                    if type(LG)=="function" then LG("owner90_loot","Drop table mismatch for monster "..model) end
                end
            end
        end
        local status,message=pcall(Owner56OriginalDropCheck,attacker,defender,unpack(args))
        if status and active and active.award and not active.emitted then
            status,message=pcall(SetItemFall,0)
        end
        Owner56FallFilter,active=previous,previous_active
        if not status then error(message) end
    end
end
-- WORLD_EXPANSION_END

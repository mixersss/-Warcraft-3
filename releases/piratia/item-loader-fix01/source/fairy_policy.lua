-- Server-side policy. Lua 5.0. No character grants on login.
-- No bag/bank deletion, no account changes, no bot scheduler replacement.
OwnerFairyPolicy01 = OwnerFairyPolicy01 or {version=7,frames={},lookup={},ready=false}
local P=OwnerFairyPolicy01

function OwnerFairyPolicyInstall01()
    if P.invalidated then P.error="Restart GameServer after reloading base scripts";return false end
    if P.ready then
        for name,fn in pairs(P.hooks or {}) do
            if _G[name]~=fn then P.ready=false;P.invalidated=true;P.error="Restart GameServer after reloading base scripts";return false end
        end
        return true
    end
    local required={"GetChaItem","GetItemType","GetItemAttr","SetItemAttr","GetItemFinalAttr",
        "Check_Baoliao","Owner56OriginalSetFall","GetKbCap","SetChaKbItemValid2","GetChaAttr","SetChaAttrMax","AddItemEffect",
        "BsAttrUpgrade","BsAttrSet","AttrRecheck","ExAttrCheck","ExAttrSet","cha_timer",
        "CheckHaveElf","CheckJobLegal","IsPlayer","ChaIsBoat","Skill_JLFT_BEGIN",
        "Skill_JLFT_End","State_JLFT_Add","Give_ElfEXP_MISSION","SynChaKitbag",
        "GetItemForgeParam","GetNum_Part1","SetCharaAttr","SkillUnable","SystemNotice","GetCharID","GetItemID","OwnerEquipment","OwnerOpenTrade","Owner57GroundDrop","GetExp_New","Owner56GroundGem","UseItemFailed","Text","CloseTalk","GetChaTypeID","GetMainCha","GetPacket","WriteCmd","WriteDword","WriteWord","WriteByte","SynPacket","Agi","Aspd_final"}
    for _,name in ipairs(required) do
        if type(_G[name])~="function" then
            P.error="Missing server function: "..name
            return false
        end
    end
    for _,name in ipairs({"ATTR_RADIX","ATTR_AP","ATTR_TP","ATTR_LV","ATTR_JOB","ATTR_BSTR","ATTR_BAGI",
        "ATTR_BDEX","ATTR_BCON","ATTR_BSTA","ATTR_BLUK","ATTR_ASPD","ATTR_BASPD","ATTR_HIT","ATTR_HP","ITEMATTR_URE","ITEMATTR_MAXURE","ITEMATTR_ENERGY",
        "ITEMATTR_VAL_STR","ITEMATTR_VAL_AGI","ITEMATTR_VAL_DEX","ITEMATTR_VAL_CON","ITEMATTR_VAL_STA"}) do
        if type(_G[name])~="number" then P.error="Missing server constant: "..name;return false end
    end
    if type(Aspd_agi_rad)~="table" then P.error="Missing attack-speed class coefficients";return false end
    if type(OwnerNativeShops)~="table" or type(OwnerNativeShops.equipment)~="table"
        or type(OwnerNativeShops.equipment.pages)~="table"
        or table.getn(OwnerNativeShops.equipment.pages)~=7
        or type(OwnerNativeShops.equipment.pages[7])~="table"
        or type(OwnerNativeShops.equipment.pages[7][2])~="table"
        or type(OwnerNativeShops.equipment.pages[7][2].item)~="table"
        or OwnerNativeShops.equipment.pages[7][2].count~=2
        or OwnerNativeShops.equipment.pages[7][2].item[1]~=1125
        or OwnerNativeShops.equipment.pages[7][2].item[2]~=1126
        or type(Owner56MonsterModels)~="table" or type(Owner56GemStats)~="table"
        or type(TRADE_NOMAL)~="number" then P.error="Unknown current shop/loot configuration";return false end
    P.get=GetChaItem;P.attr=GetItemAttr;P.set=SetItemAttr;P.effect=AddItemEffect
    P.valid=SetChaKbItemValid2
    local function fairy(item)
        return item~=nil and item~=0 and GetItemType(item)==59
    end
    local statkeys={ITEMATTR_VAL_STR,ITEMATTR_VAL_AGI,ITEMATTR_VAL_DEX,ITEMATTR_VAL_CON,ITEMATTR_VAL_STA}
    for _,key in ipairs(statkeys) do if type(key)~="number" then P.error="Missing fairy attribute";return false end end
    function P.scan(role)
        local cap=GetKbCap(role)
        if type(cap)~="number" or cap<1 or cap>256 or cap~=math.floor(cap) then error("Unsupported native bag capacity") end
        local best=nil;local bestlevel=-1;local bestgrowth=-1;local items={}
        for slot=0,cap-1 do
            local item=P.get(role,2,slot)
            if fairy(item) then
                local level=0
                for _,key in ipairs(statkeys) do level=level+P.attr(item,key) end
                local growth=P.attr(item,ITEMATTR_ENERGY)
                table.insert(items,{slot=slot,item=item})
                if level>bestlevel or level==bestlevel and growth>bestgrowth then
                    best=item;bestlevel=level;bestgrowth=growth
                end
            end
        end
        local native=P.get(role,2,1)
        if not fairy(native) then native=nil end
        return {best=best,native=native,items=items,delta={}}
    end
    function P.fill(role,frame)
        local changed=false
        for _,row in ipairs(frame.items) do
            local item=row.item
            local maximum=math.max(5000,P.attr(item,ITEMATTR_MAXURE))
            if P.attr(item,ITEMATTR_MAXURE)~=maximum then P.set(item,ITEMATTR_MAXURE,maximum);changed=true end
            if P.attr(item,ITEMATTR_URE)~=maximum then P.set(item,ITEMATTR_URE,maximum);changed=true end
            -- This restores a hungry item's native validity. For other bag
            -- slots the engine sets validity without applying native bonuses.
            if P.valid(role,item,1,0)~=1 then error("Native fairy validity update failed") end
            if P.attr(item,ITEMATTR_URE)~=maximum then error("Native fairy nutrition write did not persist") end
        end
        if changed then SynChaKitbag(role,13) end
    end
    function P.scope(role,fn,...)
        if IsPlayer(role)~=1 or ChaIsBoat(role)==1 then return fn(role,unpack(arg)) end
        local old=P.frames[role]
        if old then return fn(role,unpack(arg)) end
        local frame=P.scan(role);P.frames[role]=frame
        -- Lua 5.0 has function-local arg tables; capture the actual arguments.
        local supplied=arg
        local function execute() P.fill(role,frame);return fn(role,unpack(supplied)) end
        local ok,result=pcall(execute)
        P.frames[role]=nil
        if not ok then error(result) end
        return result
    end
    function P.find(role)
        local frame=P.frames[role]
        if frame then return frame.best end
        return P.scan(role).best
    end
    function P.delta(role,key)
        local frame=P.frames[role]
        if not frame then
            return P.scope(role,function(r) return P.delta(r,key) end)
        end
        if frame.delta[key]==nil then
            local chosen=frame.best and GetItemFinalAttr(frame.best,key) or 0
            local native=frame.native and GetItemFinalAttr(frame.native,key) or 0
            frame.delta[key]=chosen-native
        end
        return frame.delta[key]
    end
    -- Keep native formula order, coefficients, buffs, armour and rounding.
    -- These accessors are used by BsAttrSet/ExAttrCheck/ExAttrSet.
    P.attribute_keys={}
    local prefixes={"Str","Agi","Dex","Con","Sta","Luk","Mxhp","Mxsp","Mnatk","Mxatk",
        "Def","Hit","Flee","Mf","Crt","Hrec","Srec","Aspd","Adis","Mspd","Col"}
    for _,prefix in ipairs(prefixes) do
        for _,part in ipairs({{"Ia","ITEMATTR_COE_",true},{"Ib","ITEMATTR_VAL_",false}}) do
            local name=prefix..part[1];local original=_G[name]
            local key=_G[part[2]..string.upper(prefix)];local coefficient=part[3]
            if type(original)=="function" and type(key)=="number" then
                local function getter(role)
                    local value=original(role)
                    if IsPlayer(role)~=1 or ChaIsBoat(role)==1 then return value end
                    local extra=P.delta(role,key)
                    if coefficient then extra=extra/ATTR_RADIX end
                    return value+extra
                end
                _G[name]=getter
                table.insert(P.attribute_keys,key)
            end
        end
    end
    local function scoped(name,lookupslot)
        local original=_G[name]
        if type(original)~="function" then return end
        _G[name]=function(role,...)
            if IsPlayer(role)~=1 or ChaIsBoat(role)==1 then return original(role,unpack(arg)) end
            local prior=P.lookup[role];P.lookup[role]=lookupslot
            local supplied=arg
            local function call(r) return original(r,unpack(supplied)) end
            local ok,result=pcall(P.scope,role,call)
            P.lookup[role]=prior
            if not ok then error(result) end
            return result
        end
    end
    -- Native inventory calls are changed only inside audited pet routines.
    GetChaItem=function(role,kind,slot)
        if kind==2 and P.lookup[role]~=nil and P.lookup[role]==slot then return P.find(role) end
        return P.get(role,kind,slot)
    end
    -- Preserve growth, stat attributes, equipment and all non-fairy items.
    SetItemAttr=function(item,key,value)
        if fairy(item) then
            if key==ITEMATTR_URE then value=math.max(5000,P.attr(item,ITEMATTR_MAXURE))
            elseif key==ITEMATTR_MAXURE then value=math.max(5000,value) end
        end
        return P.set(item,key,value)
    end
    -- Fruit/training routines explicitly remove/reapply item effects. A fairy
    -- outside native slot1 is represented by the formula adapter, not added a
    -- second time to the engine's equipment counters.
    AddItemEffect=function(role,item,adding)
        if fairy(item) and P.get(role,2,1)~=item then return 1 end
        return P.effect(role,item,adding)
    end
    for _,name in ipairs({"AttrRecheck","BsAttrSet","ExAttrCheck","ExAttrSet"}) do scoped(name,nil) end
    for _,name in ipairs({"cha_timer","CheckHaveElf","Skill_JLFT_End","State_JLFT_Add",
        "Skill_jlzb_Begin","Skill_jlzb_End","JLTX_usu"}) do scoped(name,1) end
    scoped("Give_ElfEXP_MISSION",2)
    -- Bag moves outside native slot1 do not necessarily trigger an attribute
    -- rebuild. Recheck on changed pet/native contribution or observed stats,
    -- never on every idle tick and never by accumulating permanent bonuses.
    P.timer_signatures={};P.timer_count=0
    function P.signature(role)
        local f=P.frames[role];local row={f.best or false,f.native or false}
        for _,item in ipairs({f.best or false,f.native or false}) do
            for _,key in ipairs(P.attribute_keys) do
                table.insert(row,item and GetItemFinalAttr(item,key) or 0)
            end
        end
        for _,key in ipairs({ATTR_STR,ATTR_AGI,ATTR_DEX,ATTR_CON,ATTR_STA}) do
            table.insert(row,GetChaAttr(role,key))
        end
        return row
    end
    local function equal(a,b)
        if not a or table.getn(a)~=table.getn(b) then return false end
        for n=1,table.getn(b) do if a[n]~=b[n] then return false end end
        return true
    end
    local timer=cha_timer
    cha_timer=function(role,...)
        if IsPlayer(role)~=1 or ChaIsBoat(role)==1 then return timer(role,unpack(arg)) end
        local supplied=arg
        return P.scope(role,function(r)
            local result=timer(r,unpack(supplied))
            local identity=GetCharID(r);local old=P.timer_signatures[identity]
            local signature=P.signature(r)
            if not old or not equal(old.values,signature) then
                P.frames[r].delta={}
                AttrRecheck(r)
                signature=P.signature(r)
            end
            if not old then P.timer_count=P.timer_count+1 end
            local row={values=signature,time=os.time()}
            P.timer_signatures[identity]=row
            local shown,problem=pcall(P.appearance,r,old,row)
            if not shown and not P.appearance_error then
                P.appearance_error=tostring(problem)
                if type(LG)=="function" then LG("owner_fairy_policy", "Appearance failed: "..P.appearance_error) end
            end
            if P.timer_count>2048 then
                local oldest=nil;local stamp=nil
                for id,row in pairs(P.timer_signatures) do
                    if id~=identity and (not stamp or row.time<stamp) then oldest=id;stamp=row.time end
                end
                if oldest then P.timer_signatures[oldest]=nil;P.timer_count=P.timer_count-1 end
            end
            return result
        end)
    end
    -- Infinite nutrition removes only the satiety gate/cost. Generation and
    -- learned skill rank remain required; native SP/cooldown still apply.
    Skill_JLFT_BEGIN=function(role,rank)
        return P.scope(role,function(r)
            local item=P.find(r)
            if not item or GetNum_Part1(GetItemForgeParam(item,1))~=1
                or type(rank)~="number" or rank~=math.floor(rank) or rank<1 or rank>3 then
                SkillUnable(r);return
            end
        end)
    end
    local levelup=BsAttrUpgrade
    BsAttrUpgrade=function(role)
        local job=GetChaAttr(role,ATTR_JOB)
        if IsPlayer(role)~=1 or ChaIsBoat(role)==1 or CheckJobLegal(job)==0 then return levelup(role) end
        local beforeap=GetChaAttr(role,ATTR_AP);local beforetp=GetChaAttr(role,ATTR_TP)
        local level=GetChaAttr(role,ATTR_LV)
        levelup(role)
        local ap=level>60 and 7 or 5
        if math.floor(level/10)~=math.floor((level-1)/10) then ap=15 end
        local tp=2
        if level>=65 and math.floor(level/5)~=math.floor((level-1)/5) then tp=tp+1 end
        SetCharaAttr(beforeap+ap,role,ATTR_AP)
        SetCharaAttr(beforetp+tp,role,ATTR_TP)
    end
    -- Disable the authoritative validation/start/execution paths, not only UI.
    local function no_breeding(...) return 0 end
    can_jlborn_item=no_breeding;can_jlborn_item_main=no_breeding
    begin_jlborn_item=no_breeding;jlborn_item=no_breeding
    local function closed(role) SystemNotice(role,"Fairy breeding is disabled.");return 0 end
    OpenEidolonMetempsychosis=closed
    -- Old NPC Text callbacks already captured their function object at load.
    -- Validation/execution above also reject a previously opened native window.
    for _,key in ipairs({ATTR_BSTR,ATTR_BAGI,ATTR_BDEX,ATTR_BCON,ATTR_BSTA,ATTR_BLUK}) do SetChaAttrMax(key,900) end
    SetChaAttrMax(ATTR_AP,500);SetChaAttrMax(ATTR_TP,400)
    -- ATTR_ASPD is a native attack interval in milliseconds, not just UI speed.
    -- Keep all original item/state formulas; remove only the base AGI rate cap.
    local check_base=ExAttrCheck
    ExAttrCheck=function(role,...)
        local result=check_base(role,unpack(arg))
        if IsPlayer(role)==1 and ChaIsBoat(role)~=1 then
            local job=GetChaAttr(role,ATTR_JOB)
            if CheckJobLegal(job)~=0 and type(Aspd_agi_rad[job])=="number" then
                local rate=math.max(1,math.floor(65+Agi(role)*Aspd_agi_rad[job]))
                SetCharaAttr(math.max(1,math.floor(100000/rate)),role,ATTR_BASPD)
            end
        end
        return result
    end
    local set_attribute=SetCharaAttr
    SetCharaAttr=function(value,role,key)
        if key==ATTR_ASPD and IsPlayer(role)==1 and ChaIsBoat(role)~=1 then
            -- Native integer milliseconds cannot represent a positive fraction.
            -- Prevent zero/overflow; this is not a new game balance rate cap.
            if value~=value or value>100000000 then value=100000000 end
            value=math.max(1,value)
        end
        return set_attribute(value,role,key)
    end
    function P.appearance(role,previous,row)
        local item=P.find(role)
        local fairy=item and GetItemID(item) or 0
        local native=P.get(role,2,1)
        local native_id=native and native~=0 and GetItemID(native) or 0
        local overriding=fairy>0 and fairy~=native_id
        local owned=previous and previous.virtual_fairy
        row.virtual_fairy=overriding
        -- Native slot users need no extra packet unless a previous override
        -- must be cleared. Off-slot pets are reasserted for new observers.
        if not overriding and not owned then return end
        local now=os.time()
        local ids={}
        for slot=0,3 do
            local current=P.get(role,2,slot)
            ids[slot+1]=current and current~=0 and GetItemID(current) or 0
        end
        ids[2]=fairy
        local signature=table.concat(ids,":")
        row.look_signature=signature
        row.look_time=previous and previous.look_time or 0
        if previous and previous.look_signature==signature and now-row.look_time<2 then return end
        local world=GetCharID(role)
        if type(world)~="number" or world<=0 or world>=4294967296 then error("Invalid visual world ID") end
        for _,id in ipairs(ids) do
            if type(id)~="number" or id<0 or id>32767 or id~=math.floor(id) then error("Invalid visual item ID") end
        end
        -- Same four-entry APPEND_LOOK message as this classic server.
        -- No item is moved, duplicated, equipped or removed.
        local packet=GetPacket()
        if packet==nil or packet==0 then error("No appearance packet") end
        WriteCmd(packet,547);WriteDword(packet,world)
        for _,id in ipairs(ids) do
            WriteWord(packet,id)
            if id~=0 then WriteByte(packet,1) end
        end
        SynPacket(role,packet)
        row.look_time=now
    end
    -- This section runs inside the prevalidated policy installer.
    local fruit_attributes={[4283]=ATTR_BSTR,[4284]=ATTR_BAGI,[4285]=ATTR_BSTA,[4286]=ATTR_BDEX,[4287]=ATTR_BCON}
    OwnerConsumeFruit04=function(role,item)
        local identity=item and item~=0 and GetItemID(item) or 0
        local key=fruit_attributes[identity]
        if not key or IsPlayer(role)~=1 or ChaIsBoat(role)==1 or GetChaAttr(role,ATTR_HP)<=0 then
            UseItemFailed(role);return
        end
        local owned=false
        local capacity=GetKbCap(role)
        if type(capacity)~="number" or capacity<1 or capacity>256 then UseItemFailed(role);return end
        for slot=0,capacity-1 do if P.get(role,2,slot)==item then owned=true;break end end
        if not owned then UseItemFailed(role);return end
        local before=GetChaAttr(role,key)
        if type(before)~="number" or before<0 or before>898 or before~=math.floor(before) then
            UseItemFailed(role);SystemNotice(role,"Cannot add the full +2: base attribute limit is 900.");return
        end
        local ok,problem=pcall(function()
            SetCharaAttr(before+2,role,key)
            if GetChaAttr(role,key)~=before+2 then error("Base stat update not confirmed") end
            AttrRecheck(role)
        end)
        if not ok then
            pcall(SetCharaAttr,before,role,key)
            pcall(AttrRecheck,role)
            UseItemFailed(role)
            if type(LG)=="function" then LG("owner_economy04","Fruit rejected: "..tostring(problem)) end
            return
        end
        -- Classic native item use consumes exactly one item after this callback.
        -- No manual TakeItem: it would consume twice. Base attributes use the
        -- existing character save path, not a temporary buff or login reward.
    end
    SetChaAttrMax(ATTR_HIT,500)
    SetChaAttrMax(ATTR_AP,10000)
    -- Extend the existing Chaos gloves/boots page. Keep all seven pages,
    -- old button indices and the ordinary native purchase callback unchanged.
    local stock=OwnerNativeShops["equipment"].pages
    local panel=stock[7][2]
    local additions={1935,1939,1947,1951,1962,1969,1980,1984,1936,1940,1948,1952,1963,1966,1970,1973,1981,1985,1937,1941,1949,1953,1964,1967,1971,1974,1982,1986,1988,1989,1990,1991,1992,1993,1994,1995,1996,1997,1938,1942,1950,1954,1965,1968,1972,1975,1983,1987}
    for _,identity in ipairs(additions) do table.insert(panel.item,identity) end
    panel.count=table.getn(panel.item)
    local prior_equipment=OwnerEquipment
    OwnerEquipment=function(...)
        local native_text=Text
        Text=function(number,label,callback,key,page,...)
            if number==1 and callback==OwnerOpenTrade and key=="equipment" and page==7 then
                label="Chest30/40/50/60 + Chaos/DW55: Gloves/Boots"
            end
            return native_text(number,label,callback,key,page,unpack(arg))
        end
        local args=arg
        local ok,result=pcall(function() return prior_equipment(unpack(args)) end)
        Text=native_text
        if not ok then error(result) end
    end
    -- Full native loot tables are cleared by the installer (ordinary AND quest
    -- lists of real monsters only). Owned items, NPC gifts and chest use stay.
    local fruit_ids={4283,4284,4285,4286,4287}
    local gem_ids={860,861,862,863,864,865,866,1012}
    Owner56GroundGem=function(dead,attacker)
        if IsPlayer(dead)~=0 or GetChaAttr(dead,ATTR_HP)>0 then return end
        if not Owner56MonsterModels[GetChaTypeID(dead)] then return end
        if not attacker or attacker==0 then return end
        local owner=GetMainCha(attacker)
        if not owner or owner==0 or IsPlayer(owner)~=1 then return end
        Owner56GemStats.kills=Owner56GemStats.kills+1
        Owner57GroundDrop(dead,1000,99)
        if math.random(1,100)<=10 then
            Owner57GroundDrop(dead,684,99)
            Owner56GemStats.new_scrolls=(Owner56GemStats.new_scrolls or 0)+1
        end
        if math.random(1,100)<=5 then
            Owner57GroundDrop(dead,1092,99)
            Owner56GemStats.old_scrolls=(Owner56GemStats.old_scrolls or 0)+1
        end
        if math.random(1,100)<=3 then
            Owner56GemStats.rolls=Owner56GemStats.rolls+1
            Owner57GroundDrop(dead,gem_ids[math.random(1,8)],1)
        end

    end


    -- Fruits use the engine's ordinary monster ItemCount/ItemSpawn path.
    -- The five native slots are installed in CharacterInfo, not a corpse bag.
    local native_fall=Owner56OriginalSetFall
    local prior_drop_check=Check_Baoliao
    if type(native_fall)~="function" or type(prior_drop_check)~="function" then
        error("Native fruit drop callbacks unavailable; restart after repairing installation")
    end
    local fruit_calls=0
    Check_Baoliao=function(attacker,dead,...)
        local rates=arg
        local ours=IsPlayer(dead)==0 and Owner56MonsterModels[GetChaTypeID(dead)]
        if ours then
            if rates.n<5 or rates.n>10 then ours=false end
            for slot=1,rates.n do
                if rates[slot]~=(slot<=5 and 1 or 0) then ours=false end
            end
        end
        if not ours then return prior_drop_check(attacker,dead,unpack(rates)) end
        -- Reset native global selection for EVERY call, including failed rolls.
        native_fall(0,0,0,0,0,0,0,0,0,0,0)
        local owner=attacker and attacker~=0 and GetMainCha(attacker)
        if not owner or owner==0 or IsPlayer(owner)~=1 then return end
        fruit_calls=fruit_calls+1
        Owner56GemStats.native_fruit_kills=(Owner56GemStats.native_fruit_kills or 0)+1
        if fruit_calls==1 and type(LG)=="function" then
            LG("owner_fruit06","ACTIVE: native monster fruit table reached; separate 8 percent roll")
        end
        if math.random(1,100)<=8 then
            local slot=math.random(1,5)
            native_fall(1,slot,0,0,0,0,0,0,0,0,0)
            Owner56GemStats.native_fruit_selected=(Owner56GemStats.native_fruit_selected or 0)+1
            if type(LG)=="function" then
                LG("owner_fruit06","SELECTED item="..fruit_ids[slot].." monster="..GetChaTypeID(dead).."; native ItemSpawn follows")
            end
        end
    end

    P.hooks={}
    for _,name in ipairs({"Check_Baoliao","OwnerConsumeFruit04","OwnerEquipment","Owner56GroundGem","GetChaItem","SetItemAttr","AddItemEffect","AttrRecheck","BsAttrSet","ExAttrCheck",
        "ExAttrSet","SetCharaAttr","cha_timer","CheckHaveElf","Skill_JLFT_BEGIN","Skill_JLFT_End","State_JLFT_Add",
        "Skill_jlzb_Begin","Skill_jlzb_End","JLTX_usu","Give_ElfEXP_MISSION","BsAttrUpgrade",
        "can_jlborn_item","can_jlborn_item_main","begin_jlborn_item","jlborn_item","StrIb","StrIa"}) do
        P.hooks[name]=_G[name]
    end
    P.ready=true;P.error=nil
    return true
end
local installed=OwnerFairyPolicyInstall01()
if type(LG)=="function" then
    LG("owner_fairy_policy",installed and "READY v7: native fruits8pct; base900; AP5/7 or15; HIT500; permanent fruits; whitelisted loot; fairy/corals preserved" or (P.error or "NOT READY"))
end

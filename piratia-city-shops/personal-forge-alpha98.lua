-- OWNER_PERSONAL_FORGE_BEGIN
-- Owner92 changes only real registered gem bonuses and target compatibility.
-- This file is inserted into the owned personal-forge block after calculate loads.
local function wearable(kind)
    return (kind >= 1 and kind <= 11) or kind == 20
        or (kind >= 22 and kind <= 27) or kind == 29
end

function Owner92RefreshGemRules()
    if type(StoneEff) ~= "table" or type(StoneTpye_ID) ~= "table" then return false end
    Owner92GemTables = Owner92GemTables or {}
    local baseline = Owner92GemTables[StoneEff]
    if not baseline then
        baseline = {}
        for id, value in pairs(StoneEff) do
            if type(id)=="number" and id>0 and type(value)=="number" and StoneTpye_ID[id] then
                baseline[id]=value
            end
        end
        Owner92GemTables[StoneEff]=baseline
    end
    for id, value in pairs(baseline) do StoneEff[id]=value*2 end
    return true
end

function CheckItem_CanJinglian(item)
    return wearable(GetItemType(item)) and 1 or 0
end

function Check_StoneItemType(item,first,second)
    if not wearable(GetItemType(item)) then return 0 end
    local gem
    if GetItemType(first)==49 and GetItemType(second)==50 then gem=first end
    if GetItemType(second)==49 and GetItemType(first)==50 then gem=second end
    if not gem then return 0 end
    local identity=GetItemID(gem)
    for _, id in pairs(StoneTpye_ID or {}) do
        if id==identity then return 1 end
    end
    return 0
end

Owner92RefreshGemRules()

local pending = {}
local unavailable

local function notice(role, npc, message, confirmation)
    if confirmation then
        SendMissionPage(role, npc, 2, message, {"Подтвердить", "Назад"}, 2, nil, 0)
        return LUA_TRUE
    end
    SendMissionPage(role, npc, 3, message, {"Назад"}, 1, nil, 0)
    return LUA_FALSE
end

local function identify(item)
    if item == nil or item == 0 then return 0 end
    return GetItemID(item) or 0
end

local function packed(item)
    return TansferNum(GetItemForgeParam(item, 1))
end

local function snapshot(item)
    local attrs = {}
    for index = 1, 47 do attrs[index] = GetItemAttr(item, index) end
    return {id = identify(item), forge = packed(item), attrs = attrs}
end

local function unchanged(item, before)
    if identify(item) ~= before.id or packed(item) ~= before.forge then return false end
    for index = 1, 47 do
        if GetItemAttr(item, index) ~= before.attrs[index] then return false end
    end
    return true
end

local function put_forge(item, value)
    SetItemForgeParam(item, 1, value >= 2147483648 and value - 4294967296 or value)
    return packed(item) == value
end

local function put_attr(item, key, value)
    SetItemAttr(item, key, value)
    return GetItemAttr(item, key) == value
end

local function restore(item, before)
    for index = 1, 47 do
        if GetItemAttr(item, index) ~= before.attrs[index] then
            SetItemAttr(item, index, before.attrs[index])
        end
    end
    put_forge(item, before.forge)
    check_item_final_data(item)
    return unchanged(item, before)
end

local function sync(role)
    SetChaKitbagChange(role, 1)
    SynChaKitbag(role, 13)
end

local function equipment(kind)
    return (kind >= 1 and kind <= 11) or kind==20 or (kind>=22 and kind<=27) or kind==29
end

local function can_pay_raw(role, identity, count)
    local seen = 0
    for slot = 1, 47 do
        local item = GetChaItem(role, 2, slot)
        if identify(item) == identity then
            if Get_StoneLv(item) ~= 1 then return false end
            seen = seen + 1
        end
    end
    return seen >= count and CheckBagItem(role, identity) == seen
end

local function migration_plan(role)
    for slot=2,3 do
        local item=GetChaItem(role,2,slot)
        local old=identify(item)
        local new=ForgeLegacyItems and ForgeLegacyItems[old]
        if new then
            local count=CheckBagItem(role,old)
            if count<=0 or GetChaFreeBagGridNum(role)<math.ceil(count/99) then
                return nil, "Освободи в рюкзаке место для переноса."
            end
            return {item=item, old=old, new=new, count=count, slot=slot},
                "Перенос всех "..count.." шт. одного вида из старой таблицы. Количество и вид сохранятся."
        end
    end
    return nil, "Положи старые стопки в ячейку 3 или 4."
end

local function migrate(role,npc,quote)
    local plan,message=migration_plan(role)
    if not plan or plan.old~=quote.old or plan.count~=quote.count
            or plan.slot~=quote.slot or not unchanged(plan.item,quote.item) then
        return notice(role,npc,message or "Стопки изменились. Проверь перенос заново.")
    end
    local initial=CheckBagItem(role,plan.new)
    -- Space was verified above so GiveItem cannot spill onto the ground.
    pcall(GiveItem,role,0,plan.new,plan.count,101)
    local gained=CheckBagItem(role,plan.new)-initial
    local removed=0
    if gained==plan.count then
        pcall(DelBagItem,role,plan.old,plan.count)
        removed=plan.count-CheckBagItem(role,plan.old)
    end
    if gained>removed then pcall(DelBagItem,role,plan.new,gained-removed) end
    sync(role)
    if removed~=plan.count or CheckBagItem(role,plan.new)~=initial+removed then
        if type(LG)=="function" then
            pcall(LG,"OwnerPersonalForge","Legacy transfer stopped; item="..plan.old.." moved="..removed)
        end
        return notice(role,npc,"Перенос остановлен. Перенесено "..removed.." шт. Проверь рюкзак.")
    end
    SendMissionPage(role,npc,3,"Перенесено "..removed.." шт. в новые стопки.",{"Назад"},1,nil,0)
    return LUA_TRUE
end

local function request(role, mode, material_slot, selected_socket)
    material_slot = material_slot or 1
    local target = GetChaItem(role, 2, 0)
    local material = GetChaItem(role, 2, material_slot)
    local first, second = identify(target), identify(material)
    if first == 0 or (mode ~= 3 and second == 0) then
        return nil, "Положи нужные предметы в первые ячейки рюкзака."
    end
    local fusion = GetItemAttr(target, ITEMATTR_VAL_FUSIONID)
    local kind = GetItemType(target)
    if mode == 1 then
        if first < 5000 or first >= 6000 or fusion ~= 0 or packed(target) ~= 0 then
            return nil, "В ячейку 1 положи чистую аппарель без слияния и ковки."
        end
        local base_kind = GetItemType(material)
        if second >= 5000 or not equipment(base_kind)
                or (kind ~= base_kind and not (kind == 27 and base_kind == 22))
                or CheckFusionItem(target, material) == LUA_FALSE then
            return nil, "В ячейке 2 нужна совместимая экипировка без аппарели."
        end
        return {target=target, material=material, id=second, forge=packed(material)},
            "Аппарель "..GetItemName(first)..", основа "..GetItemName(second)..". Основа будет потрачена. Итог: 110%."
    end
    if mode == 3 then
        local rank = GetItemAttr(target, ITEMATTR_VAL_LEVEL)
        if fusion == 0 or rank >= 15 then
            return nil, "Нужна слитая аппарель с эффективностью ниже 110%."
        end
        return {target=target}, "Усилить "..GetItemName(first).." до 110%."
    end
    -- ItemInfo type20 is headwear (including Lance hats); type27 is Carsise
    -- body armour, not a hat. Keep previously permitted type27 compatible.
    if not equipment(kind) or (first >= 5000 and first < 6000 and fusion == 0 and kind~=20 and kind~=27) then
        return nil, "В ячейку 1 положи экипировку, слитую аппарель или пустую аппарель головы."
    end
    local base = ForgeGroundStacks and ForgeGroundStacks[second]
    local stone
    if base then
        for id=1,StoneTpye_ID_Num do
            if StoneTpye_ID[id]==base then stone=id; break end
        end
    elseif GetItemType(material) == 49 then
        stone = GetStone_TypeID(material)
    end
    if not stone or stone < 1 then
        return nil, "В выбранной ячейке нужен самоцвет, который поддерживает сервер."
    end
    local num = packed(target)
    local types = {GetNum_Part2(num), GetNum_Part4(num), GetNum_Part6(num)}
    local ranks = {GetNum_Part3(num), GetNum_Part5(num), GetNum_Part7(num)}
    local rank, used = 1, 0
    local slot, first_free
    for i = 1, 3 do
        if types[i] ~= 0 then
            used = used + 1
            if types[i] == stone then rank, slot = ranks[i] + 1, i end
        elseif not first_free then
            first_free = i
        end
    end
    if selected_socket then
        if selected_socket < 1 or selected_socket > 3 then return nil, "Выбери гнездо 1, 2 или 3." end
        if types[selected_socket] ~= 0 and types[selected_socket] ~= stone then
            return nil, "В выбранном гнезде другой самоцвет. Его замена запрещена."
        end
        slot = types[selected_socket] ~= 0 and selected_socket or nil
        first_free = selected_socket
        rank = slot and ranks[slot] + 1 or 1
    end
    if rank > 9 then return nil, "Этот самоцвет уже 9-го ранга." end
    if not slot and not first_free then return nil, "Все гнёзда заняты другими самоцветами." end
    local required = math.max(1, rank - 1)
    local cost = math.floor(2^(required-1))
    local raw
    if base then
        local capacity = GetKbCap(role)
        if type(capacity) ~= "number" or capacity < 4 then
            return nil, "Не удалось проверить ячейки рюкзака."
        end
        for i=0,capacity-1 do
            if i~=2 and i~=3 and identify(GetChaItem(role,2,i))==second then
                return nil, "Оставь стопки этого вида только в ячейках 3 и 4."
            end
        end
        if CheckBagItem(role, second) < cost then
            return nil, "Для этого шага нужно "..cost.." гемов в ячейках 3 и 4."
        end
        raw = true
    else
        raw = Get_StoneLv(material) == 1 and required > 1 and can_pay_raw(role, second, cost)
    end
    if not raw and Get_StoneLv(material) ~= required then
        return nil, "До ранга "..rank.." нужен один гем ранга "..required.." или "..cost.." одинаковых гемов первого ранга."
    end
    local sockets = GetNum_Part1(num)
    if selected_socket then
        if sockets < selected_socket then num = SetNum_Part1(num, selected_socket) end
    elseif not slot and used >= sockets then num = SetNum_Part1(num, used + 1) end
    local result
    if base or selected_socket then
        local socket = slot or first_free
        local put_stone = ({SetNum_Part2, SetNum_Part4, SetNum_Part6})[socket]
        local put_rank = ({SetNum_Part3, SetNum_Part5, SetNum_Part7})[socket]
        result = put_rank(put_stone(num, stone), rank)
    else
        result = SetJinglian_Lv(material, rank, num)
    end
    if result == num then return nil, "Сервер не смог рассчитать ковку." end
    local payment = raw and (cost.." гемов первого ранга") or ("1 гем ранга "..required)
    local bonus = fusion ~= 0 and " Эффективность: 110%." or " Обычная вещь: только ковка."
    local change = slot and ("ранг "..(rank-1).." -> "..rank) or "вставка ранга 1"
    return {target=target, material=material, id=second, forge=result, raw=raw,
            count=raw and cost or 1, strengthen=fusion ~= 0, material_slot=material_slot},
        GetItemName(first)..": "..GetItemName(second)..". Гнездо "..(slot or first_free)..": "..change..". Цена: "..payment.."."..bonus
end

local function apply(role, mode, plan)
    local target = plan.target
    if mode == 2 then
        return put_forge(target, plan.forge)
            and (not plan.strengthen or put_attr(target, ITEMATTR_VAL_LEVEL, 15))
    end
    if mode == 1 then
        if not put_attr(target, ITEMATTR_VAL_FUSIONID, plan.id) then return false end
        local fused = FusionItem(target, plan.material)
        if fused ~= 1 and fused ~= true then return false end
        if not put_attr(target, ITEMATTR_MAXURE, 20000)
                or not put_attr(target, ITEMATTR_URE, 20000)
                or not put_forge(target, plan.forge) then return false end
    end
    return put_attr(target, ITEMATTR_VAL_LEVEL, 15)
end

local combine_menus = {}

local function bag_gems(role)
    local capacity = GetKbCap(role)
    local by_id, seen = {}, {}
    if type(capacity)~="number" or capacity<1 or capacity>256 then return by_id end
    for slot=0,capacity-1 do
        local item=GetChaItem(role,2,slot)
        local id=identify(item)
        local kind=id>0 and GetItemType(item)
        if kind==49 or kind==50 then
            local rank=Get_StoneLv(item)
            seen[id]=(seen[id] or 0)+1
            if rank and rank>=1 and rank<=8 and rank==math.floor(rank) then
                if not by_id[id] then by_id[id]={{},{},{},{},{},{},{},{},{}} end
                table.insert(by_id[id][rank],{slot=slot, rank=rank, count=1, key=slot..":"..rank})
            end
        end
    end
    -- A pair spends one whole bag slot. Refuse any items of the same ID
    -- if the engine reports stacked entries instead of single gemstones.
    for id in pairs(by_id) do
        if CheckBagItem(role,id)~=seen[id] then by_id[id]=nil end
    end
    return by_id
end

local function best_combination(ranks)
    local best
    for level=1,8 do
        local queue=ranks[level]
        table.sort(queue,function(a,b)
            if a.count~=b.count then return a.count<b.count end
            return a.slot<b.slot
        end)
        for index=1,table.getn(queue)-1,2 do
            local left,right=queue[index],queue[index+1]
            local node={left=left,right=right,slot=left.slot,rank=level+1,
                        count=left.count+right.count,key=left.key..","..right.key}
            if index==1 then best=node end
            table.insert(ranks[level+1],node)
        end
    end
    return best
end

local function combinations(role)
    local result={}
    for id,ranks in pairs(bag_gems(role)) do
        result[id]=best_combination(ranks)
    end
    return result
end

local function show_combinations(role,npc,actor,now,start)
    local plans, ids = combinations(role), {}
    for id in pairs(plans) do table.insert(ids,id) end
    table.sort(ids)
    if table.getn(ids)==0 then
        combine_menus[actor]=nil
        return notice(role,npc,"Нужны два обычных гема одного вида и одинакового ранга.")
    end
    if start>table.getn(ids) then start=1 end
    local options, visible = {"Назад","Следующие виды"}, {}
    for i=start,math.min(start+5,table.getn(ids)) do
        local id=ids[i]
        table.insert(visible,id)
        table.insert(options,GetItemName(id).." -> ур. "..plans[id].rank)
    end
    combine_menus[actor]={ids=visible,next=start+6,expires=now+60}
    SendMissionPage(role,npc,4,"Выбери гем. Кузница использует минимум камней для максимального ранга.",
                    options,table.getn(options),nil,0)
    return LUA_TRUE
end

local function combination_preview(role,npc,actor,action,now)
    local menu=combine_menus[actor]
    if not menu or menu.expires<now then return notice(role,npc,"Открой список гемов заново.") end
    local id=menu.ids[action-19]
    if not id then return LUA_FALSE end
    local plan=combinations(role)[id]
    if not plan then return notice(role,npc,"Гемы изменились. Открой список заново.") end
    pending[actor]={combination=id,key=plan.key,rank=plan.rank,expires=now+60}
    return notice(role,npc,GetItemName(id)..": нужно "..plan.count..
        " шт. из рюкзака. Результат — один гем "..plan.rank.." ранга. Остальные остаются.",true)
end

local function verify_stone(role,slot,id,rank)
    local item=GetChaItem(role,2,slot)
    if identify(item)==id and Get_StoneLv(item)==rank then return item end
end

local function execute_combination(role,id,node,progress)
    if not node.left then return verify_stone(role,node.slot,id,node.rank)~=nil end
    if not execute_combination(role,id,node.left,progress)
        or not execute_combination(role,id,node.right,progress) then return false end
    local previous=node.rank-1
    local receiver=verify_stone(role,node.slot,id,previous)
    if not receiver or not verify_stone(role,node.right.slot,id,previous) then return false end
    pcall(Set_StoneLv,receiver,node.rank)
    if not verify_stone(role,node.slot,id,node.rank) then return false end
    local before=CheckBagItem(role,id)
    pcall(RemoveChaItem,role,id,1,2,node.right.slot,2,1,0)
    local removed=before-CheckBagItem(role,id)
    if removed==0 then
        pcall(Set_StoneLv,receiver,previous)
        if not verify_stone(role,node.slot,id,previous) then
            unavailable=true
            LG("OwnerPersonalForge","Combination rollback failed, item "..id)
        end
        return false
    end
    if removed~=1 or identify(GetChaItem(role,2,node.right.slot))==id
            or not verify_stone(role,node.slot,id,node.rank) then
        unavailable=true
        LG("OwnerPersonalForge","Combination write not confirmed, item "..id.." debit "..removed)
        return false
    end
    progress.done=progress.done+1
    return true
end

local function confirm_combination(role,npc,quote)
    local id=quote.combination
    local plan=combinations(role)[id]
    if not plan or plan.rank~=quote.rank or plan.key~=quote.key then
        return notice(role,npc,"Гемы изменились. Открой список заново.")
    end
    local progress={done=0}
    local ok=execute_combination(role,id,plan,progress)
    sync(role)
    if not ok then
        return notice(role,npc,"Операция остановлена. Завершено пар: "..progress.done..". Проверь рюкзак.")
    end
    SendMissionPage(role,npc,3,"Готово. "..GetItemName(id).." теперь "..plan.rank.." ранга.",
                    {"Назад"},1,nil,0)
    return LUA_TRUE
end

local function restore_gem_plan(role)
    if not ForgeGroundStacks then return end
    for slot=2,3 do
        local old=identify(GetChaItem(role,2,slot))
        local native=ForgeGroundStacks[old]
        if native then
            local count=math.min(CheckBagItem(role,old),GetChaFreeBagGridNum(role))
            if count>0 then return {old=old,native=native,count=count} end
            return nil,"Освободи место для отдельных гемов. На каждый нужен свободный слот."
        end
    end
    return nil,"Положи старую стопку гемов в ячейку 3 или 4."
end

local function restore_gems(role,npc,quote)
    local plan=restore_gem_plan(role)
    if not plan or plan.old~=quote.old or plan.count~=quote.count then
        return notice(role,npc,"Стопки или свободное место изменились. Проверь операцию заново.")
    end
    local capacity=GetKbCap(role)
    if type(capacity)~="number" or capacity<1 or capacity>256 then
        return notice(role,npc,"Не удалось проверить рюкзак.")
    end
    local moved=0
    for i=1,plan.count do
        local free={}
        for slot=0,capacity-1 do
            if identify(GetChaItem(role,2,slot))==0 then table.insert(free,slot) end
        end
        if table.getn(free)==0 then break end
        local native_count=CheckBagItem(role,plan.native)
        local previous=Owner56CreatingGroundGem
        Owner56CreatingGroundGem=plan.native
        pcall(GiveItem,role,0,plan.native,1,101)
        Owner56CreatingGroundGem=previous
        local slot,item
        for _,candidate in ipairs(free) do
            local created=GetChaItem(role,2,candidate)
            if identify(created)==plan.native then slot,item=candidate,created; break end
        end
        if not item then break end
        if Get_StoneLv(item)~=1 then pcall(Set_StoneLv,item,1) end
        local old_count=CheckBagItem(role,plan.old)
        if Get_StoneLv(item)==1 and CheckBagItem(role,plan.native)==native_count+1 then
            pcall(DelBagItem,role,plan.old,1)
        end
        local debit=old_count-CheckBagItem(role,plan.old)
        if debit~=1 then
            if debit==0 then pcall(RemoveChaItem,role,plan.native,1,2,slot,2,1,0) end
            if debit~=0 or CheckBagItem(role,plan.native)~=native_count then
                unavailable=true
                LG("OwnerPersonalForge","Gem restoration stopped, item "..plan.old)
            end
            break
        end
        moved=moved+1
    end
    sync(role)
    if moved~=plan.count then
        return notice(role,npc,"Перенос остановлен. Обычных гемов получено: "..moved..". Проверь рюкзак.")
    end
    SendMissionPage(role,npc,3,"Обычных гемов первого ранга получено: "..moved..".",{"Назад"},1,nil,0)
    return LUA_TRUE
end
-- One owned forge state moves; base stats, IDs and apparel stay on their items.
local function transfer_plan(role)
    local source=GetChaItem(role,2,0)
    local target=GetChaItem(role,2,1)
    if identify(source)==0 or identify(target)==0 or source==target then
        return nil,"Положи старую вещь в ячейку 1, новую — в ячейку 2."
    end
    for _,item in ipairs({source,target}) do
        if not equipment(GetItemType(item)) or
                (identify(item)>=5000 and identify(item)<6000 and GetItemAttr(item,ITEMATTR_VAL_FUSIONID)==0 and GetItemType(item)~=20 and GetItemType(item)~=27) then
            return nil,"Нужны две вещи экипировки. Пустая аппарель головы тоже подходит; прочую аппарель сначала слей с основой."
        end
    end
    local value=packed(source)
    if value<=0 or GetNum_Part1(value)>3 then return nil,"На исходной вещи нет допустимой ковки." end
    if packed(target)~=0 then return nil,"На новой вещи уже есть ковка. Выбери вещь без гнёзд и камней." end
    return {source=source,target=target,value=value},
        "Перенести всю ковку с "..GetItemName(identify(source)).." на "..GetItemName(identify(target))..
        "? Камни, ранги и гнёзда снимутся со старой вещи. Собственные статы и аппарели сохранятся."
end

local function transfer_confirm(role,npc,quote)
    local plan,message=transfer_plan(role)
    if not plan or not unchanged(plan.source,quote.first) or not unchanged(plan.target,quote.second) then
        return notice(role,npc,message or "Вещи изменились. Проверь перенос заново.")
    end
    local ok=pcall(function()
        if not put_forge(plan.source,0) then error("source write failed") end
        check_item_final_data(plan.source)
        if not put_forge(plan.target,plan.value) then error("target write failed") end
        check_item_final_data(plan.target)
    end)
    if not ok or packed(plan.source)~=0 or packed(plan.target)~=plan.value then
        -- Clear destination BEFORE restoring source: never create a second copy.
        local cleared=pcall(function()
            if not put_forge(plan.target,quote.second.forge) then error("target rollback failed") end
            check_item_final_data(plan.target)
        end)
        if cleared and packed(plan.target)==quote.second.forge then
            pcall(function() put_forge(plan.source,quote.first.forge);check_item_final_data(plan.source) end)
        end
        sync(role)
        if type(LG)=="function" then
            pcall(LG,"OwnerForgeTransfer","Transfer failed; source="..identify(plan.source)..
                " target="..identify(plan.target).." old="..quote.first.forge..
                " source_now="..packed(plan.source).." target_now="..packed(plan.target))
        end
        return notice(role,npc,"Перенос остановлен. Проверь обе вещи; при ошибке восстановления смотри OwnerForgeTransfer.")
    end
    sync(role)
    SendMissionPage(role,npc,3,"Ковка перенесена. На исходной вещи камней и гнёзд больше нет.",{"Назад"},1,nil,0)
    return LUA_TRUE
end


local function handle_action(role, npc, action)
    if IsPlayer(role) ~= 1 then return LUA_FALSE end
    local x, y = GetChaPos(role)
    local near_private=(x-225750)^2+(y-277050)^2<=500^2
    local near_public=(x-219750)^2+(y-270350)^2<=500^2
    if GetChaMapName(role) ~= "garner" or not (near_private or ((action==11 or action==5 or action==4 or action==2 or action==6 or (action>=12 and action<=17)) and near_public)) then
        return notice(role, npc, "Подойди ближе к личной кузнице.")
    end
    if unavailable then return notice(role, npc, "Кузница остановлена после сбоя. Нужна проверка сервера.") end
    if action == 5 then
        return notice(role, npc, "Для ковки до рангов 1-9, в гемах первого ранга: 1, 1, 2, 4, 8, 16, 32, 64, 128. Принеси один гем соответствующего ранга.")
    end
    if action < 1 or (action > 17 and action < 20) or action > 25 then return LUA_FALSE end
    local actor = GetCharID(role)
    if type(actor) ~= "number" or actor == 0 then
        return notice(role, npc, "Сервер не распознал персонажа. Открой кузницу заново.")
    end
    local now = os.time()
    for id, quote in pairs(pending) do
        if quote.expires < now then pending[id] = nil end
    end
    for id, menu in pairs(combine_menus) do
        if menu.expires<now then combine_menus[id]=nil end
    end
    if action == 8 or action == 9 then
        pending[actor]=nil
        local menu=combine_menus[actor]
        return show_combinations(role,npc,actor,now,action==9 and menu and menu.next or 1)
    end
    if action >= 20 then
        pending[actor]=nil
        return combination_preview(role,npc,actor,action,now)
    end
    if action == 10 then
        pending[actor]=nil
        local plan,message=restore_gem_plan(role)
        if not plan then return notice(role,npc,message) end
        pending[actor]={restore_gems=true,old=plan.old,count=plan.count,expires=now+60}
        return notice(role,npc,"Восстановить обычные гемы первого ранга: "..plan.count.." шт.?",true)
    end
    if action == 7 then
        pending[actor]=nil
        local plan,message=migration_plan(role)
        if not plan then return notice(role,npc,message) end
        pending[actor]={migration=true, old=plan.old, count=plan.count, slot=plan.slot,
                        item=snapshot(plan.item), expires=now+60}
        return notice(role,npc,message,true)
    end
    if action==11 then
        pending[actor]=nil
        local plan,message=transfer_plan(role)
        if not plan then return notice(role,npc,message) end
        pending[actor]={transfer=true,first=snapshot(plan.source),second=snapshot(plan.target),expires=now+60}
        return notice(role,npc,message,true)
    end
    if action <= 3 or action == 6 or (action>=12 and action<=17) then
        pending[actor] = nil
        local mode = action == 6 and 2 or action
        local material_slot = 1
        if mode == 2 and ForgeGroundStacks then material_slot = action == 6 and 3 or 2 end
        local selected_socket
        if action>=12 and action<=17 then
            mode=2
            material_slot=action<=14 and 2 or 3
            selected_socket=(action-12)%3+1
        end
        local plan, message = request(role, mode, material_slot, selected_socket)
        if not plan then return notice(role, npc, message) end
        pending[actor] = {mode=mode, material_slot=material_slot, selected_socket=selected_socket, first=snapshot(plan.target), second=plan.material and snapshot(plan.material),
                          count=plan.count, raw=plan.raw, expires=now+60}
        return notice(role, npc, message, true)
    end
    local quote = pending[actor]
    pending[actor] = nil
    if type(SetChaKitbagChange) ~= "function" or type(SynChaKitbag) ~= "function"
            or type(RemoveChaItem) ~= "function" then
        return notice(role, npc, "На сервере недоступны функции обновления рюкзака.")
    end
    if not quote then return notice(role, npc, "Сначала снова проверь операцию.") end
    if not near_private and not quote.transfer and quote.mode~=2 then return notice(role,npc,"Эта операция доступна у личной кузницы.") end
    if quote.transfer then return transfer_confirm(role,npc,quote) end
    if quote.migration then return migrate(role,npc,quote) end
    if quote.combination then return confirm_combination(role,npc,quote) end
    if quote.restore_gems then return restore_gems(role,npc,quote) end
    local plan = request(role, quote.mode, quote.material_slot, quote.selected_socket)
    if not plan or quote.count ~= plan.count or quote.raw ~= plan.raw
            or not unchanged(plan.target, quote.first)
            or (quote.second and not unchanged(plan.material, quote.second)) then
        return notice(role, npc, "Предметы изменились. Проверь операцию заново.")
    end
    local ok, changed = pcall(apply, role, quote.mode, plan)
    if ok and changed then
        local refreshed = pcall(check_item_final_data, plan.target)
        local paid = false
        if refreshed then
            if plan.raw then
                paid = DelBagItem(role, plan.id, plan.count) == 1
            else
                paid = not plan.id or RemoveChaItem(role, plan.id, 1, 2, plan.material_slot or 1, 2, 1, 0) == 1
            end
        end
        if paid then
            sync(role)
            SendMissionPage(role, npc, 3, "Готово. Улучшенная вещь осталась в ячейке 1.", {"Назад"}, 1, nil, 0)
            return LUA_TRUE
        end
    end
    local rolled_back, verified = pcall(restore, plan.target, quote.first)
    if not rolled_back or not verified then
        unavailable = true
        LG("OwnerPersonalForge", "Item rollback could not be verified")
    end
    sync(role)
    return notice(role, npc, "Операция остановлена. Проверь предметы в рюкзаке.")
end

function OwnerPersonalForgeAction(role, npc, action)
    local ok, result = pcall(handle_action, role, npc, action)
    if ok then return result end
    local found, actor = pcall(GetCharID, role)
    if found and actor then pending[actor] = nil end
    if type(LG) == "function" then
        pcall(LG, "OwnerPersonalForge", "Action "..tostring(action).." failed: "..tostring(result))
    end
    return notice(role, npc, "Сервер не завершил операцию. Проверь рюкзак. Причина записана в журнал кузницы.")
end

local function socket_menu()
    Talk(6,"Вещь в ячейке 1. Выбери гнездо: одинаковые гемы разрешены. Каждое гнездо улучшается отдельно до ранга 9.")
    for socket=1,3 do
        Text(6,"Гнездо "..socket..": гем из ячейки 3",OwnerPersonalForgeAction,11+socket)
        Text(6,"Гнездо "..socket..": гем из ячейки 4",OwnerPersonalForgeAction,14+socket)
    end
    Text(6,"Стоимость улучшений",OwnerPersonalForgeAction,5)
    Text(6,"Назад",JumpPage,1)
end

function OwnForgePrivate()
    if ForgeGroundStacks then
        Talk(1, "Слияние: аппарель в 1, основа во 2. Ковка: вещь в 1, гемы в 3 и 4.")
    else
        Talk(1, "Для слияния: аппарель в ячейку 1, оружие или броню во 2. Для ковки: вещь в 1, гем во 2.")
    end
    Text(1, "Слияние с аппарелью 110%", OwnerPersonalForgeAction, 1)
    if ForgeGroundStacks then
        Text(1, "Ковка гемом из ячейки 3", OwnerPersonalForgeAction, 2)
        Text(1, "Ковка гемом из ячейки 4", OwnerPersonalForgeAction, 6)
        Text(1, "Перенести старые стопки", OwnerPersonalForgeAction, 7)
        Text(1, "Вернуть обычные гемы", OwnerPersonalForgeAction, 10)
    else
        Text(1, "Проверить ковку", OwnerPersonalForgeAction, 2)
    end
    Text(1, "Усиление аппарели 110%", OwnerPersonalForgeAction, 3)
    Text(1, "Скомбинировать гемы", OwnerPersonalForgeAction, 8)
    Text(1, "Три одинаковых гема: выбрать гнездо", JumpPage, 6)
    Text(1, "Перенести ковку: ячейка 1 -> 2", OwnerPersonalForgeAction, 11)
    Text(1, "Закрыть", CloseTalk)
    Talk(2, "Сначала проверь операцию.")
    Text(2, "Подтвердить", OwnerPersonalForgeAction, 4)
    Text(2, "Назад", JumpPage, 1)
    Talk(3, "Личная кузница")
    Text(3, "Назад", JumpPage, 1)
    socket_menu()
    Talk(4, "Скомбинировать гемы")
    Text(4, "Назад", JumpPage, 1)
    Text(4, "Следующие виды", OwnerPersonalForgeAction, 9)
    for i=20,25 do Text(4,"Самоцвет",OwnerPersonalForgeAction,i) end
end
if type(OwnerForge)=="function" then
    function OwnerForge()
        -- Talk itself consumes a classic SDK row: old 12-row menu + transfer
        -- produced a thirteenth row. Keep the primary action visible first.
        Talk(1,"Перенос: старая вещь в ячейке 1, новая в ячейке 2. После подтверждения старая потеряет всю ковку.")
        Text(1,"Перенести ВСЕ самоцветы и гнёзда",OwnerPersonalForgeAction,11)
        Text(1,"Ковка вещи/пустой головы: гем в ячейке 3",OwnerPersonalForgeAction,2)
        Text(1,"Ковка вещи/пустой головы: гем в ячейке 4",OwnerPersonalForgeAction,6)
        for page,stock in ipairs(OwnerNativeShops.forge.pages) do
            Text(1,"Материалы для ковки "..page,OwnerOpenTrade,"forge",page)
        end
        Text(1,"Одинаковые гемы: выбрать гнездо 1/2/3",JumpPage,6)
        Text(1,"Обычная ковка и другие услуги",JumpPage,5)
        Text(1,"Закрыть",CloseTalk)
        Talk(2,"Подтверждение операции")
        Text(2,"Подтвердить",OwnerPersonalForgeAction,4)
        Text(2,"Назад",JumpPage,1)
        Talk(3,"Перенос самоцветов")
        Text(3,"Назад",JumpPage,1)
        socket_menu()
        Talk(5,"Обычные услуги кузнеца")
        Text(5,"Вставить самоцветы",OpenForge)
        Text(5,"Объединить самоцветы",OpenUnite)
        Text(5,"Создать гнёзда",OpenMilling)
        Text(5,"Извлечь самоцветы",OpenGetStone)
        Text(5,"Слить аппарель",OpenFusion)
        Text(5,"Усилить аппарель",OpenUpgrade)
        Text(5,"Улучшить снаряжение",OpenItemTiChun)
        Text(5,"Зарядить коралл",OpenItemEnergy)
        Text(5,"Починить",OpenRepair)
        Text(5,"Назад",JumpPage,1)
        Text(5,"Закрыть",CloseTalk)
    end
end
-- OWNER_PERSONAL_FORGE_END
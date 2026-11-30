-- Dedicated maximum forge. Classic Lua5.0: no modern syntax or shared menu state.
local gems = { -- OWNER_MAX_FORGE_GEMS
}
local pending = {}
local stopped = false
local function message(role,npc,text,confirm)
    SendMissionPage(role,npc,confirm and 8 or 9,text,
        confirm and {"Подтвердить","Назад"} or {"Назад"},confirm and 2 or 1,nil,0)
    return confirm and 1 or 0
end
local function usable_kind(kind)
    return (kind>=1 and kind<=11) or kind==20 or (kind>=22 and kind<=27) or kind==29
end
local function permitted(role,npc)
    if IsPlayer(role)~=1 then return false end
    if GetChaMapName(role)~="garner" or GetCharName(npc)~="Master Forge" then return false end
    local x,y=GetChaPos(role)
    return (x-222450)^2+(y-270650)^2<=500^2
end
local function snapshot(item)
    if not item or item==0 then return nil end
    local before={id=GetItemID(item),forge=TansferNum(GetItemForgeParam(item,1)),attrs={}}
    for key=1,47 do before.attrs[key]=GetItemAttr(item,key) end
    return before
end
local function same(item,before)
    if not item or item==0 or GetItemID(item)~=before.id or TansferNum(GetItemForgeParam(item,1))~=before.forge then return false end
    for key=1,47 do if GetItemAttr(item,key)~=before.attrs[key] then return false end end
    return true
end
local function write(item,value)
    SetItemForgeParam(item,1,value>=2147483648 and value-4294967296 or value)
    return TansferNum(GetItemForgeParam(item,1))==value
end
local function restore(item,before)
    for key=1,47 do
        if GetItemAttr(item,key)~=before.attrs[key] then SetItemAttr(item,key,before.attrs[key]) end
    end
    if not write(item,before.forge) then return false end
    check_item_final_data(item)
    return same(item,before)
end
local function synced(role)
    SetChaKitbagChange(role,1)
    SynChaKitbag(role,13)
end
local function selection(role,slot,stone)
    local gem=gems[stone]
    if not gem or slot<1 or slot>3 or not StoneTpye_ID or StoneTpye_ID[stone]~=gem.id
            or not StoneEff or type(StoneEff[stone])~="number" then return nil,"Таблица самоцветов сервера отличается. Ковка отменена." end
    local item=GetChaItem(role,2,0)
    if not item or item==0 or not usable_kind(GetItemType(item)) then
        return nil,"Положи вещь, оружие, кольцо или ожерелье в первую ячейку обычной сумки."
    end
    -- Native callbacks must never be guessed on a different server build.
    if type(check_item_final_data)~="function" or type(SetItemForgeParam)~="function"
            or type(SetChaKitbagChange)~="function" or type(SynChaKitbag)~="function" then
        return nil,"Недоступны штатные функции ковки. Ничего не изменено."
    end
    local value=TansferNum(GetItemForgeParam(item,1))
    if GetNum_Part1(value)>3 then return nil,"Неизвестный формат ковки вещи." end
    value=SetNum_Part1(value,3)
    local set_type=({SetNum_Part2,SetNum_Part4,SetNum_Part6})[slot]
    local set_rank=({SetNum_Part3,SetNum_Part5,SetNum_Part7})[slot]
    if type(set_type)~="function" or type(set_rank)~="function" then return nil,"Недоступна запись выбранного гнезда." end
    value=set_rank(set_type(value,stone),9)
    return {item=item,value=value,bonus=StoneEff[stone]*9,gem=gem}
end
local function action(role,npc,command)
    if not permitted(role,npc) then return message(role,npc,"Подойди к Master Forge в Аргенте (2224, 2706).") end
    if stopped then return message(role,npc,"Кузница остановлена после ошибки восстановления. Нужна проверка OwnerMaxForge.") end
    local actor=GetCharID(role)
    if type(actor)~="number" or actor<=0 then return message(role,npc,"Не удалось определить персонажа.") end
    local now=os.time()
    for id,quote in pairs(pending) do if quote.expires<now then pending[id]=nil end end
    if command==1 then
        local quote=pending[actor];pending[actor]=nil
        if not quote then return message(role,npc,"Сначала снова выбери камень и гнездо.") end
        local plan,reason=selection(role,quote.slot,quote.stone)
        if not plan or not same(plan.item,quote.before) or plan.value~=quote.value then
            return message(role,npc,reason or "Вещь изменилась. Выбери операцию заново.")
        end
        local ok=pcall(function()
            if not write(plan.item,plan.value) then error("forge write not confirmed") end
            check_item_final_data(plan.item)
            -- Gems must not change base attributes, fusion or item identity.
            if GetItemID(plan.item)~=quote.before.id then error("item identity changed") end
            for key=1,47 do if GetItemAttr(plan.item,key)~=quote.before.attrs[key] then error("base attribute changed") end end
        end)
        if not ok or TansferNum(GetItemForgeParam(plan.item,1))~=plan.value then
            local rolled,verified=pcall(restore,plan.item,quote.before)
            if not rolled or not verified then stopped=true end
            synced(role)
            if type(LG)=="function" then LG("OwnerMaxForge","Forge failed; item="..quote.before.id) end
            return message(role,npc,"Ковка остановлена. Проверь вещь; ошибка записана в OwnerMaxForge.")
        end
        synced(role)
        message(role,npc,"Готово: гнездо "..quote.slot..", "..plan.gem.name.." 9-го уровня. Остальные гнёзда сохранены. Выбери следующее гнездо.")
        return 1
    end
    pending[actor]=nil
    if type(command)~="number" then return message(role,npc,"Выбери камень в меню.") end
    local slot=math.floor(command/100)
    local stone=command-slot*100
    if slot<1 or slot>3 then return message(role,npc,"Выбери гнездо 1, 2 или 3.") end
    local plan,reason=selection(role,slot,stone)
    if not plan then return message(role,npc,reason) end
    pending[actor]={slot=slot,stone=stone,before=snapshot(plan.item),value=plan.value,expires=now+60}
    return message(role,npc,GetItemName(GetItemID(plan.item))..": гнездо "..slot.." — "..plan.gem.name..
        " 9-го уровня ("..plan.gem.stat.." +"..plan.bonus..
        "). Бесплатно, без расходников. Если в этом гнезде был камень, он будет заменён без возврата. Остальные гнёзда и собственные статы вещи сохраняются.",true)
end
function OwnerMaxForgeAction(role,npc,command)
    local ok,result=pcall(action,role,npc,command)
    if ok then return result end
    if type(LG)=="function" then pcall(LG,"OwnerMaxForge",tostring(result)) end
    return message(role,npc,"Личная кузница не завершила операцию. Причина в журнале OwnerMaxForge.")
end
local function build_menu()
    Talk(1,"Личная максимальная ковка. Вещь в ячейку 1. Выбери гнездо и камень: сразу ранг 9. Три одинаковых разрешены.")
    for slot=1,3 do Text(1,"Выбрать камень для гнезда "..slot,JumpPage,slot*2) end
    Text(1,"Закрыть",CloseTalk)
    for slot=1,3 do
        for part=0,1 do
            local page=slot*2+part
            Talk(page,"Гнездо "..slot..": все камни сразу 9-го уровня. Вещь должна лежать в ячейке 1.")
            for index=part*8+1,part*8+8 do
                local gem=gems[index]
                Text(page,gem.name.." (9)",OwnerMaxForgeAction,slot*100+index)
            end
            Text(page,part==0 and "Следующие камни" or "Предыдущие камни",JumpPage,part==0 and page+1 or page-1)
            Text(page,"К гнёздам",JumpPage,1)
        end
    end
    Talk(8,"Подтверждение личной ковки")
    Text(8,"Подтвердить",OwnerMaxForgeAction,1)
    Text(8,"Назад",JumpPage,1)
    Talk(9,"Личная кузница")
    Text(9,"Назад",JumpPage,1)
end

function OwnMaxForge()
    local ok,reason=pcall(build_menu)
    if not ok then
        InitPage()
        Talk(1,"Master Forge: ошибка меню. Остальные НПС работают. Проверь журнал OwnerMaxForge.")
        Text(1,"Закрыть",CloseTalk)
        if type(LG)=="function" then pcall(LG,"OwnerMaxForge",tostring(reason)) end
    end
end

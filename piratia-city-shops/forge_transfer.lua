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

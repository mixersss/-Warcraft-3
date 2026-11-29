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

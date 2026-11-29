-- OWNER_LOOT_PROBE_1_BEGIN
-- Observe the existing native operation; never retry or grant replacement loot.
OwnerLootProbe1={calls=0,failures=0}
local owner_probe_ground=Owner57GroundDrop
function Owner57GroundDrop(dead,identity,stack)
    local trace={id=identity,stack=stack,counts={}}
    local give,check,capacity,take=GiveItem,CheckBagItem,GetKbCap,TakeItem
    function GiveItem(role,npc,id,count,event)
        if role==dead and id==identity then trace.requested=count end
        local ok,result=pcall(give,role,npc,id,count,event)
        if role==dead and id==identity then
            trace.native_result=ok and tostring(result) or "exception"
            if not ok then trace.native_error=tostring(result) end
        end
        if not ok then error(result,0) end
        return result
    end
    function CheckBagItem(role,id)
        local result=check(role,id)
        if role==dead and id==identity then table.insert(trace.counts,tostring(result)) end
        return result
    end
    function GetKbCap(role)
        local result=capacity(role)
        if role==dead then trace.capacity=result end
        return result
    end
    function TakeItem(role,npc,id,count)
        local result=take(role,npc,id,count)
        if role==dead and id==identity then trace.removed=count;trace.remove_result=tostring(result) end
        return result
    end
    local failures=Owner56GemStats.failures or 0
    local ok,message=pcall(owner_probe_ground,dead,identity,stack)
    GiveItem,CheckBagItem,GetKbCap,TakeItem=give,check,capacity,take
    OwnerLootProbe1.calls=OwnerLootProbe1.calls+1
    local failed=not ok or (Owner56GemStats.failures or 0)>failures
    if failed then OwnerLootProbe1.failures=OwnerLootProbe1.failures+1 end
    if failed or OwnerLootProbe1.calls<=5 then
        local read,remaining=pcall(check,dead,identity)
        local name="unavailable"
        if type(GetItemName)=="function" then
            local named,value=pcall(GetItemName,identity)
            if named then name=tostring(value) end
        end
        local line="probe1 id="..identity.." name="..name.." stack="..tostring(stack)
            .." capacity="..tostring(trace.capacity).." requested="..tostring(trace.requested)
            .." native_result="..tostring(trace.native_result).." bag_counts="..table.concat(trace.counts,",")
            .." remaining="..(read and tostring(remaining) or "read_error")
            .." removed="..tostring(trace.removed).." remove_result="..tostring(trace.remove_result)
            .." failed="..tostring(failed).." error="..(trace.native_error or (ok and "none" or tostring(message)))
        OwnerLootProbe1.last=line
        if type(LG)=="function" then pcall(LG,"owner93_loot_probe",line) end
    end
    if not ok then error(message) end
end
if type(LG)=="function" then
    local path="unavailable"
    if type(GetResPath)=="function" then
        local ok,value=pcall(GetResPath,"ItemInfo.bin")
        if ok then path=tostring(value) end
    end
    pcall(LG,"owner93_loot_probe","probe1 loaded; ItemInfo="..path)
end
-- OWNER_LOOT_PROBE_1_END

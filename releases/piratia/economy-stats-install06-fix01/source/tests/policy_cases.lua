local base=assert(arg[1],'resource directory required')..'/script/calculate/'
local fixture=assert(arg[2],'private fixtures directory required')..'/'
dofile(base..'AttrType.lua');dofile(base..'ItemAttrType.lua');dofile(base..'JobType.lua')
dofile(base..'SkillStateType.lua')
dofile(fixture..'functions.lua');dofile(base..'AttrCalculate.lua')
local real_excheck=ExAttrCheck;local real_exset=ExAttrSet
dofile(fixture..'skilleffect.lua');dofile(fixture..'forge.lua')
ATTR_RADIX=1000;ELEEXP_GETRAD=1
local limits={};local checks=0;local effects=0
function SetChaAttrMax(k,v) limits[k]=v end
function GetChaAttr(r,k) return r.attrs[k] or 0 end
function SetCharaAttr(v,r,k) r.setter_calls=(r.setter_calls or 0)+1;r.attrs[k]=math.min(limits[k] or 100000000,math.floor(v));return 1 end
function GetChaItem(r,kind,slot) if kind==2 then return r.bag[slot] end;if kind==1 then return r.equipment and r.equipment[slot] end;return nil end
function GetKbCap(r) return r.capacity end
local worldcounter=100
function GetCharID(r) if not r.world then worldcounter=worldcounter+1;r.world=worldcounter end;return r.world end
function GetItemType(i) return i and i.kind or 0 end
function GetItemAttr(i,k) return i and i.attrs[k] or 0 end
function GetItemFinalAttr(i,k) return GetItemAttr(i,k) end
function SetItemAttr(i,k,v) i.attrs[k]=v;return 1 end
local prefixes={'STR','AGI','DEX','CON','STA','LUK','MXHP','MXSP','MNATK','MXATK','DEF','HIT','FLEE','MF','CRT','HREC','SREC','ASPD','ADIS','MSPD','COL'}
function AddItemEffect(r,i,on)
 effects=effects+1;local sign=on==1 and 1 or -1
 for _,p in ipairs(prefixes) do
  for _,pair in ipairs({{'ATTR_ITEMC_','ITEMATTR_COE_'},{'ATTR_ITEMV_','ITEMATTR_VAL_'}}) do
   local k=_G[pair[1]..p];local a=_G[pair[2]..p]
   if k and a then r.attrs[k]=(r.attrs[k] or 0)+sign*GetItemFinalAttr(i,a) end
  end
 end
 return 1
end
local nativeeffect=AddItemEffect
function SetChaKbItemValid2(r,i,on,sync)
 if i.valid~=(on==1) then
  i.valid=on==1
  if r.bag[1]==i then nativeeffect(r,i,on) end
 end
 return 1
end
function SynChaKitbag(r,kind) r.synced=(r.synced or 0)+1 end
function IsPlayer(r) return r.player==false and 0 or 1 end
function ChaIsBoat(r) return r.boat and 1 or 0 end
function GetMainCha(r) return r.owner or r end
function ShipAttrRecheck(r,ship) ship.shipChecked=true end
function CheckJobLegal(j) return j==999 and 0 or 1 end
ExAttrCheck=real_excheck
ExAttrSet=real_exset
function GetChaParam(r,k) return r.params[k] or 0 end
function SetChaParam(r,k,v) r.params[k]=v end
function GetChaStateLv(r,k) return 0 end
function IsChaLiving(r) return 1 end
function Resume(r) end
function GiveItemX(r,...) end
function TakeItem(r,...) r.foodtaken=(r.foodtaken or 0)+1;return 1 end
function GetItemID(i) return i and i.id or 0 end
function GetItemForgeParam(i,k) return i.parameters[k] or 0 end
function SkillUnable(r) r.unable=(r.unable or 0)+1 end
function SystemNotice(r,text) end
function AddState(r,target,state,level,seconds) r.laststate=state end
function GetItemLv(i) return 1 end
local function eq(a,b,label) checks=checks+1;assert(a==b,(label or 'check')..': expected '..tostring(b)..', got '..tostring(a)) end
local function character(cap)
 local r={attrs={},bag={},capacity=cap or 48,params={}}
 for _,key in ipairs({ATTR_BSTR,ATTR_BAGI,ATTR_BDEX,ATTR_BCON,ATTR_BSTA,ATTR_BLUK}) do r.attrs[key]=5 end
 for _,p in ipairs(prefixes) do
  local k=_G['ATTR_ITEMC_'..p];if k then r.attrs[k]=ATTR_RADIX end
  k=_G['ATTR_STATEC_'..p];if k then r.attrs[k]=ATTR_RADIX end
 end
 r.attrs[ATTR_LV]=55;r.attrs[ATTR_JOB]=8;r.attrs[ATTR_HP]=1000;r.attrs[ATTR_MXHP]=1000
 r.attrs[ATTR_AP]=11;r.attrs[ATTR_TP]=13
 return r
end
local function pet(str,energy)
 return {id=681,kind=59,valid=true,parameters={1000000000},attrs={
  [ITEMATTR_VAL_STR]=str,[ITEMATTR_VAL_AGI]=0,[ITEMATTR_VAL_DEX]=0,[ITEMATTR_VAL_CON]=0,[ITEMATTR_VAL_STA]=0,
  [ITEMATTR_URE]=5000,[ITEMATTR_MAXURE]=5000,[ITEMATTR_ENERGY]=energy or 0,[ITEMATTR_MAXENERGY]=240}}
end
local function move(r,from,to)
 local i=r.bag[from]
 if from==1 and i.valid then nativeeffect(r,i,0) end
 r.bag[from]=nil;r.bag[to]=i
 if to==1 and i.valid then nativeeffect(r,i,1) end
 AttrRecheck(r)
end
local packets={}
function GetPacket() return {} end
local function write(p,value,size)
 assert(type(value)=="number" and value==math.floor(value))
 for n=1,size do table.insert(p,string.char(math.mod(value,256)));value=math.floor(value/256) end
end
function WriteCmd(p,v) write(p,v,2) end
function WriteDword(p,v) write(p,v,4) end
function WriteWord(p,v) write(p,v,2) end
function WriteByte(p,v) write(p,v,1) end
function SynPacket(r,p) table.insert(packets,{role=r,bytes=table.concat(p)}) end
-- Only known shop/loot configuration is supplied to the runtime policy.
TRADE_NOMAL=0;TRADE_BUY=1;LUA_TRUE=1;LUA_FALSE=0
local rows={}
function Text(page,label,callback,...) table.insert(rows,{page=page,label=label,callback=callback,args=arg}) end
function Talk(page,label) table.insert(rows,{page=page,talk=label}) end
function CloseTalk() end
function OwnerOpenTrade(role,npc,key,page) role.opened=page;return 1 end
OwnerNativeShops={equipment={pages={}}}
for n=1,7 do OwnerNativeShops.equipment.pages[n]={tp=0,owner_native_shop="equipment",[1]={count=0,item={}},[2]={count=0,item={}},[3]={count=0,item={}},[4]={count=0,item={}}} end
OwnerNativeShops.equipment.pages[7][2]={itemtype=1,count=2,item={1125,1126},price={}}
function OwnerEquipment()
 Talk(1,"Existing merchant")
 for n=1,7 do Text(1,"Existing page"..n,OwnerOpenTrade,"equipment",n) end
 Text(1,"Close",CloseTalk)
end
Owner56MonsterModels={[107]=true,[562]=true}
Owner56GemStats={kills=0,rolls=0,ground=0,failures=0}
local drops={}
function GetExp_New(dead,attacker) end
function GetChaTypeID(role) return role.model or 107 end
function Owner56GroundGem() end
function Owner57GroundDrop(dead,id,stack) table.insert(drops,{role=dead,id=id,stack=stack}) end
function UseItemFailed(role) role.use_failed=true end

local nativeSelected={count=99,slots={99}}
local nativeFallback=0
function Owner56OriginalSetFall(count,...)
 nativeSelected={count=count,slots=arg}
 return 1
end
function Check_Baoliao(...) nativeFallback=nativeFallback+1 end
local policy=assert(arg[3],'policy file required')
dofile(fixture..'coral-skills.lua')
function RefreshCha(r) r.refreshed=(r.refreshed or 0)+1;AttrRecheck(r) end
dofile(assert(arg[4],'existing owner_progression.lua required; never ship private server sources'))
local legacy_corals=Owner56RefillCorals
local legacy_timer=cha_timer
dofile(policy);eq(OwnerFairyPolicy01.ready,true,'policy ready')
eq(Owner56RefillCorals,legacy_corals,'legacy coral function retained')

for _,level in ipairs({2,9,10,19,20,59,60,64,65,66,70,95,100}) do
 local r=character();r.attrs[ATTR_LV]=level;BsAttrUpgrade(r)
 eq(r.attrs[ATTR_AP],11+(math.mod(level,10)==0 and 10 or (level>=60 and 4 or 3)),'AP level '..level)
 eq(r.attrs[ATTR_TP],13+2+(level>=65 and math.mod(level,5)==0 and 1 or 0),'TP level '..level)
end
for _,k in ipairs({ATTR_BSTR,ATTR_BAGI,ATTR_BDEX,ATTR_BCON,ATTR_BSTA,ATTR_BLUK}) do
 eq(limits[k],900,'base cap');local r=character();SetCharaAttr(901,r,k);eq(r.attrs[k],900,'server cap setter')
end
local r=character();r.attrs[ATTR_TP]=0;r.attrs[ATTR_AP]=4
for lv=2,100 do r.attrs[ATTR_LV]=lv;BsAttrUpgrade(r) end
eq(r.attrs[ATTR_AP],407,'full AP progression');eq(r.attrs[ATTR_TP],206,'TP not truncated at old cap200')
for i=1,10 do AttrRecheck(r) end
eq(r.attrs[ATTR_AP],407,'recheck no new points');eq(r.attrs[ATTR_TP],206,'recheck no skill grants')
-- Every normal slot and the top expanded-bag slot: full stats and real growth.
for slot=0,47 do
 local r=character();local i=pet(12);r.bag[slot]=i
 if slot==1 then nativeeffect(r,i,1) end
 AttrRecheck(r);eq(r.attrs[ATTR_STR],17,'stats slot '..slot)
 r.params[1]=60;cha_timer(r,1,1)
 eq(i.attrs[ITEMATTR_ENERGY],1,'growth slot '..slot)
 eq(i.attrs[ITEMATTR_URE],5000,'nutrition slot '..slot)
 eq(r.foodtaken or 0,0,'no automatic ration consumed')
end
local r=character(256);local i=pet(10);r.bag[255]=i;AttrRecheck(r);eq(r.attrs[ATTR_STR],15,'expanded bag slot255')
for _,slot in ipairs({1,47,0,1,255,1,8}) do
 local from=nil;for s,v in pairs(r.bag) do if v==i then from=s end end
 move(r,from,slot);eq(r.attrs[ATTR_STR],15,'move no duplicate')
 for n=1,5 do AttrRecheck(r);eq(r.attrs[ATTR_STR],15,'repeated recheck') end
end
-- Native weaker pet is subtracted; only the strongest is active. Neither deleted.
local r=character();local weak=pet(3);local strong=pet(19)
r.bag[1]=weak;r.bag[40]=strong;nativeeffect(r,weak,1);AttrRecheck(r)
eq(r.attrs[ATTR_STR],24,'strongest exactly once');eq(CheckHaveElf(r),strong,'skill uses strongest');eq(r.bag[1],weak,'no deletion')
-- Training outside the native slot must not pollute native equipment counters.
local r=character();local i=pet(7);r.bag[30]=i;AttrRecheck(r)
AddItemEffect(r,i,0);SetItemAttr(i,ITEMATTR_VAL_STR,8);AddItemEffect(r,i,1);AttrRecheck(r)
eq(r.attrs[ATTR_STR],13,'trained pet not doubled');r.bag[30]=nil;AttrRecheck(r);eq(r.attrs[ATTR_STR],5,'bonus removed')
-- Actual non-native bag changes may provide no immediate native recheck.
local r=character();local i=pet(14);r.bag[10]=i;r.params[1]=1
cha_timer(r,1,1);eq(r.attrs[ATTR_STR],19,'timer picks new pet without native recheck')
r.bag[10]=nil;cha_timer(r,1,1);eq(r.attrs[ATTR_STR],5,'timer removes stale bonus without native recheck')
-- Coefficients and existing buffs stay in their original formula positions.
local r=character();local i=pet(10);i.attrs[ITEMATTR_COE_STR]=100;r.bag[20]=i
r.attrs[ATTR_ITEMV_STR]=3;r.attrs[ATTR_STATEC_STR]=1200;r.attrs[ATTR_STATEV_STR]=2
AttrRecheck(r);eq(r.attrs[ATTR_STR],24,'buff formula');move(r,20,1);eq(r.attrs[ATTR_STR],24,'native slot buff formula')
-- Nutrition does not change item identity, growth, stats or forge parameters.
local r=character();local i=pet(60,200);i.valid=false;i.attrs[ITEMATTR_URE]=0;r.bag[35]=i
AttrRecheck(r);eq(i.valid,true,'hungry fairy restored');eq(i.attrs[ITEMATTR_URE],5000,'full restoration')
SetItemAttr(i,ITEMATTR_URE,-20000);eq(i.attrs[ITEMATTR_URE],5000,'all Lua satiety costs intercepted')
Skill_JLFT_BEGIN(r,1);eq(r.unable or 0,0,'high level possession no satiety failure')
Skill_JLFT_BEGIN(r,0);eq(r.unable,1,'bad rank refused')
i.parameters[1]=0;Skill_JLFT_BEGIN(r,3);eq(r.unable,2,'first generation still refused')
eq(i.attrs[ITEMATTR_ENERGY],200,'growth preserved');eq(i.attrs[ITEMATTR_VAL_STR],60,'stats preserved')
local junk={id=1000,kind=31,attrs={[ITEMATTR_URE]=100}};SetItemAttr(junk,ITEMATTR_URE,4);eq(junk.attrs[ITEMATTR_URE],4,'nonfairy unchanged')
-- No global inventory redirection outside pet handlers.
local r=character();local i=pet(4);local junk={id=1,kind=1,attrs={}};r.bag[1]=junk;r.bag[12]=i
eq(GetChaItem(r,2,1),junk,'real bag lookup');eq(CheckHaveElf(r),i,'scoped lookup');eq(GetChaItem(r,2,1),junk,'lookup restored')
local before=StrIb;dofile(policy);eq(StrIb,before,'idempotent load')
local r=character();r.bag[10]=pet(11);r.params[1]=1;cha_timer(r,1,1)
local writes=r.setter_calls
for pulse=1,20 do cha_timer(r,1,1) end
eq(r.setter_calls,writes,'unchanged timer does not force full recalculation')
for _,f in ipairs({can_jlborn_item,can_jlborn_item_main,begin_jlborn_item,jlborn_item}) do eq(f(r),0,'breeding blocked') end
local r=character();r.player=false;AttrRecheck(r);eq(OwnerFairyPolicy01.frames[r],nil,'nonplayer no frame')
-- Non-player and ship timer paths must not start scanning a player bag.
local npc=character(0);npc.player=false;cha_timer(npc,1,1);eq(OwnerFairyPolicy01.frames[npc],nil,'NPC timer unchanged')
local ship=character(0);ship.boat=true;AttrRecheck(ship);eq(OwnerFairyPolicy01.frames[ship],nil,'ship unchanged')
local r=character();local i=pet(12);r.bag[5]=i;r.bank={pet(25),{id=1000}}
local bank=r.bank;AttrRecheck(r);eq(r.bank,bank,'bank never rewritten');eq(r.bank[1].attrs[ITEMATTR_VAL_STR],25,'bank fairy not mistaken for equipped')
r.attrs[ATTR_BSTR]=900;AttrRecheck(r);eq(r.attrs[ATTR_STR],912,'final stats may exceed base cap')
local tie=pet(12,30);r.bag[40]=tie;eq(CheckHaveElf(r),tie,'growth breaks equal-level tie')
local started=os.clock()
local fleet={}
for index=1,600 do local r=character();r.bag[math.mod(index,48)]=pet(20);if r.bag[1] then nativeeffect(r,r.bag[1],1) end;table.insert(fleet,r) end
for pulse=1,5 do
 for _,r in ipairs(fleet) do AttrRecheck(r);eq(r.attrs[ATTR_STR],25,'600 role recalculation');eq(OwnerFairyPolicy01.frames[r],nil,'frame released') end
end
print('600 simulated characters / 5 recalculations CPU seconds: '..(os.clock()-started))
-- Both native equipment lookups and old refill hooks still operate.
for _,row in ipairs({{817,5,Skill_Jf_Begin,SkillSp_Jf},{867,7,Skill_Lj_Begin,SkillSp_Lj},{635,6,Skill_Bkcj_Begin,SkillSp_Bkcj}}) do
 local r=character();r.equipment={[row[2]]={id=row[1],kind=29,valid=true,parameters={0},attrs={[ITEMATTR_ENERGY]=0,[ITEMATTR_MAXENERGY]=1000}}}
 local c=r.equipment[row[2]]
 r.attrs[ATTR_SP]=500;r.attrs[ATTR_MXSP]=500
 r.bag[30]=pet(11);AttrRecheck(r)
 eq(r.attrs[ATTR_STR],16,'fairy works alongside coral')
 eq(GetChaItem(r,1,row[2]),c,'coral equipped lookup')
 row[3](r,3)
 eq(c.attrs[ITEMATTR_ENERGY],1000,'coral full before cast')
 eq(r.attrs[ATTR_SP],500-row[4](3),'SP cost retained')
 SetItemAttr(c,ITEMATTR_ENERGY,12);r.params[1]=1;cha_timer(r,1,1)
 eq(c.attrs[ITEMATTR_ENERGY],1000,'coral refills through chained timer')
 eq(Owner56RefillCorals,legacy_corals,'refill function not replaced')
 eq(r.attrs[ATTR_STR],16,'coral refresh does not stack fairy bonus')
 eq(GetChaItem(r,2,30),r.bag[30],'fairy remains in original bag slot')
end
local r=character();local c={id=99999,kind=29,attrs={[ITEMATTR_ENERGY]=12,[ITEMATTR_MAXENERGY]=1000}}
r.equipment={[5]=c};r.params[1]=1;cha_timer(r,1,1)
eq(c.attrs[ITEMATTR_ENERGY],12,'other coral ID not made infinite')
SetItemAttr(c,ITEMATTR_ENERGY,3);eq(c.attrs[ITEMATTR_ENERGY],3,'ordinary coral energy write preserved')
-- Server attack interval: every class, including novice; physical/magic alike.
for job,coefficient in pairs(Aspd_agi_rad) do
 local r=character();r.attrs[ATTR_JOB]=job;r.attrs[ATTR_BAGI]=200;r.attrs[ATTR_ITEMV_AGI]=300
 AttrRecheck(r)
 local rate=math.floor(65+500*coefficient)
 eq(r.attrs[ATTR_BASPD],math.floor(100000/rate),'base rate not clipped for class '..job)
 eq(r.attrs[ATTR_ASPD],math.max(1,math.floor(100000/Aspd_final(r))),'real interval uses all bonuses '..job)
 assert(r.attrs[ATTR_ASPD]<333)
 r.attrs[ATTR_ITEMC_ASPD]=1500;r.attrs[ATTR_ITEMV_ASPD]=20
 r.attrs[ATTR_STATEC_ASPD]=700;r.attrs[ATTR_STATEV_ASPD]=-5
 AttrRecheck(r)
 eq(r.attrs[ATTR_ASPD],math.max(1,math.floor(100000/Aspd_final(r))),'item/buff/slow formula preserved '..job)
end
local r=character();r.attrs[ATTR_BAGI]=5;AttrRecheck(r)
local rate=math.floor(65+5*Aspd_agi_rad[8])
eq(r.attrs[ATTR_BASPD],math.floor(100000/rate),'below old cap unchanged')
r.attrs[ATTR_ITEMV_ASPD]=1000000000;AttrRecheck(r)
eq(r.attrs[ATTR_ASPD],1,'high speed never produces zero interval')
local r=character();r.player=false;SetCharaAttr(0,r,ATTR_ASPD);eq(r.attrs[ATTR_ASPD],0,'NPC write not rewritten')
local r=character();r.boat=true;SetCharaAttr(0,r,ATTR_ASPD);eq(r.attrs[ATTR_ASPD],0,'boat write not rewritten')
-- Read the actual serialized classic APPEND_LOOK message, not writer call names.
local function decode(packet)
 local bytes=packet.bytes;local position=1
 local function read(size)
  local v=0;local mul=1
  for n=1,size do v=v+string.byte(bytes,position)*mul;position=position+1;mul=mul*256 end
  return v
 end
 eq(read(2),547,'appearance opcode');local world=read(4);local ids={}
 for n=1,4 do ids[n]=read(2);if ids[n]~=0 then eq(read(1),1,'visible entry flag') end end
 eq(position,string.len(bytes)+1,'exact four-entry payload, no trailing bytes')
 return world,ids
end
for slot=0,47 do
 local r=character();r.bag[slot]=pet(11)
 if slot==1 then nativeeffect(r,r.bag[slot],1) end
 local before=table.getn(packets);cha_timer(r,1,1)
 if slot==1 then eq(table.getn(packets),before,'native fairy has no redundant override')
 else
  eq(table.getn(packets),before+1,'off-slot fairy sent')
  local world,ids=decode(packets[table.getn(packets)])
  eq(world,GetCharID(r),'real actor ID');eq(ids[2],681,'selected fairy visible')
 end
 eq(r.bag[slot].id,681,'appearance does not move pet')
 eq(OwnerFairyPolicy01.appearance_error,nil,'appearance succeeded')
end
local r=character(256);r.bag[255]=pet(11);r.bag[0]={id=456,kind=58,attrs={}}
cha_timer(r,1,1);local world,ids=decode(packets[table.getn(packets)])
eq(ids[1],456,'first-slot visual retained');eq(ids[2],681,'expanded slot visible')
local count=table.getn(packets)
local row=OwnerFairyPolicy01.timer_signatures[GetCharID(r)]
row.look_time=os.time()+100;cha_timer(r,1,1)
eq(table.getn(packets),count,'unchanged appearance throttled')
row=OwnerFairyPolicy01.timer_signatures[GetCharID(r)];row.look_time=0;cha_timer(r,1,1)
eq(table.getn(packets),count+1,'refresh for new observers')
r.bag[255]=nil;cha_timer(r,1,1);world,ids=decode(packets[table.getn(packets)])
eq(ids[2],0,'removed pet visual cleared');eq(ids[1],456,'other visual retained during clear')
local count=table.getn(packets);cha_timer(r,1,1)
eq(table.getn(packets),count,'clear sent once')
local r=character();r.bag[20]=pet(11);cha_timer(r,1,1)
local old=r.bag[20];r.bag[20]=nil;r.bag[1]=old;nativeeffect(r,old,1)
cha_timer(r,1,1);world,ids=decode(packets[table.getn(packets)])
eq(ids[2],681,'return to native slot keeps same fairy')
local count=table.getn(packets);cha_timer(r,1,1)
eq(table.getn(packets),count,'native slot returns to original appearance handling')
-- Permanent fruits: accepted +2, no AP duplication, no fairy displacement.
local attributes={[4283]=ATTR_BSTR,[4284]=ATTR_BAGI,[4285]=ATTR_BSTA,[4286]=ATTR_BDEX,[4287]=ATTR_BCON}
for id,key in pairs(attributes) do
 local r=character();local fairy=pet(12);r.bag[30]=fairy
 local fruit={id=id,kind=31,attrs={},count=3};r.bag[12]=fruit
 local ap=r.attrs[ATTR_AP];OwnerConsumeFruit04(r,fruit)
 eq(r.use_failed,nil,'fruit accepted');eq(r.attrs[key],7,'permanent base +2')
 eq(fruit.count,3,'script does not double-consume native item')
 eq(r.attrs[ATTR_AP],ap,'fruit does not also grant AP');eq(r.bag[30],fairy,'fairy stays in its slot')
 for pulse=1,5 do AttrRecheck(r);cha_timer(r,1,1) end
 eq(r.attrs[key],7,'fruit survives repeated recalculation')
 r.attrs[key]=898;OwnerConsumeFruit04(r,fruit);eq(r.attrs[key],900,'full +2 at limit')
 r.use_failed=nil;OwnerConsumeFruit04(r,fruit);eq(r.use_failed,true,'fruit at cap rejected');eq(r.attrs[key],900,'cap never overshot')
 r.attrs[key]=899;r.use_failed=nil;OwnerConsumeFruit04(r,fruit);eq(r.use_failed,true,'partial +1 not charged');eq(r.attrs[key],899,'899 left unchanged')
 local r=character();r.boat=true;r.bag[12]=fruit;OwnerConsumeFruit04(r,fruit);eq(r.use_failed,true,'sailing rejected')
 local r=character();OwnerConsumeFruit04(r,fruit);eq(r.use_failed,true,'non-owned fruit rejected')
end
-- Engine consumption order: one item removed only after successful callback.
local r=character();local f={id=4283,kind=31,attrs={},count=3};r.bag[10]=f
local function native_use(role,item)
 role.use_failed=false;OwnerConsumeFruit04(role,item)
 if not role.use_failed then item.count=item.count-1 end
end
native_use(r,f);eq(f.count,2,'native consumes once');eq(r.attrs[ATTR_BSTR],7,'native use one reward')
r.attrs[ATTR_BSTR]=900;native_use(r,f);eq(f.count,2,'rejection does not consume item')
local r=character();r.attrs[ATTR_BDEX]=900;AttrRecheck(r);eq(r.attrs[ATTR_HIT],500,'actual final HIT capped at 500')
-- New shop rows use existing native callbacks and preserve all old options.
rows={};OwnerEquipment();eq(table.getn(rows),9,'existing Talk, seven options and Close preserved')
for n=1,7 do eq(rows[n+1].args[2],n,'old stock callback preserved') end
eq(rows[8].args[2],7,'existing armour page index preserved');eq(rows[9].callback,CloseTalk,'close remains last')
eq(OwnerNativeShops.equipment.pages[7][2].count,50,'Chaos, DW55 and 38 chest gloves/boots')
eq(table.getn(OwnerNativeShops.equipment.pages),7,'no new stock pages')
local originalText=Text
local success=pcall(function()
 local old=rows;rows=nil;OwnerEquipment()
end)
eq(success,false,'old menu error propagated');eq(Text,originalText,'temporary UI hook always restored');rows={}
-- Independent kill rolls: all 100 outcomes, one uniformly indexed item family.
local nativeRandom=math.random
local killer=character();local dead=character();dead.player=false;dead.attrs[ATTR_HP]=0
local totals={}
for outcome=1,100 do
 math.random=function(lo,hi) if hi==100 then return outcome else return lo end end
 drops={};Owner56GroundGem(dead,killer)
 for _,d in ipairs(drops) do
  totals[d.id]=(totals[d.id] or 0)+1
  eq(d.role,dead,'items emitted at dead mob, not player')
  assert(d.id==1000 or d.id==684 or d.id==1092 or d.id==860 or d.id==4283)
 end
end
eq(totals[1000],100,'one Patchouli per qualifying kill');eq(totals[684],10,'NP ten percent')
eq(totals[1092],5,'SP five percent');eq(totals[860],3,'gem three percent');eq(totals[4283],nil,'legacy corpse helper never emits fruit')
local calls=0
math.random=function(lo,hi)
 if hi~=100 then return lo end
 calls=calls+1
 if calls==4 then return 1 end
 return 100
end
drops={};Owner56GroundGem(dead,killer);eq(table.getn(drops),1,'no corpse fruit path');eq(calls,3,'only legacy scroll and gem rolls remain')
calls=0
math.random=function(lo,hi)
 if hi~=100 then return lo end
 calls=calls+1
 if calls==3 then return 1 end
 return 100
end
drops={};Owner56GroundGem(dead,killer);eq(table.getn(drops),2,'fruit failure does not suppress gem');eq(drops[2].id,860,'independent gem')
math.random=function(lo,hi) return hi end
local ship=character();ship.player=false;ship.boat=true;ship.owner=killer
drops={};Owner56GroundGem(dead,ship);eq(table.getn(drops),1,'player-owned ship kill supported')
dead.attrs[ATTR_HP]=1;drops={};Owner56GroundGem(dead,killer);eq(table.getn(drops),0,'living mob gets no loot')
dead.attrs[ATTR_HP]=0;drops={};Owner56GroundGem(dead,dead);eq(table.getn(drops),0,'NPC kill gets no player bonus')
math.random=nativeRandom

-- Exercise the REAL original SDK row storage, not a dynamically growing mock.
local savedText,savedTalk=Text,Talk
function LG(...) end
dofile(fixture..'native-menu-sdk.lua')
InitPage();OwnerEquipment()
eq(Page[1].count,9,'real SDK keeps original menu row count')
eq(Page[1][8].p2,7,'real SDK stock page preserved')
eq(Page[1][8].func,OwnerOpenTrade,'real callback preserved')
eq(Page[1][9].func,CloseTalk,'real SDK Close remains reachable')
Text,Talk=savedText,savedTalk
-- Actual native-shop adapter: all twenty new items purchased through SafeBuy.
local testdir=string.gsub(arg[0],"[^/\\]+$","")
OwnerNativeSelection={};OwnerFreshFairies={};OwnerBasicGems={}
function TradePage(role,npc,stock,mode,zero) role.opened_stock=stock end
local chestPrices={[1935]=50000,[1939]=50000,[1947]=50000,[1951]=50000,[1962]=50000,[1969]=50000,[1980]=50000,[1984]=50000,[1936]=200000,[1940]=200000,[1948]=200000,[1952]=200000,[1963]=200000,[1966]=200000,[1970]=200000,[1973]=200000,[1981]=200000,[1985]=200000,[1937]=450000,[1941]=450000,[1949]=450000,[1953]=450000,[1964]=450000,[1967]=450000,[1971]=450000,[1974]=450000,[1982]=450000,[1986]=450000,[1938]=900000,[1942]=900000,[1950]=900000,[1954]=900000,[1965]=900000,[1968]=900000,[1972]=900000,[1975]=900000,[1983]=900000,[1987]=900000}
local paid_calls=0
function SafeBuy(role,id,target,count)
 paid_calls=paid_calls+1
 local price=chestPrices[id] or 450000
 if role.gold<price*count then return 0 end
 role.gold=role.gold-price*count
 role.bought=id
 return 1
end
dofile(testdir..'legacy_native_trade.lua')
local native_shop=OwnerNativeShops.equipment.pages[7]
for index=3,50 do
 local id=native_shop[2].item[index];local role=character();role.gold=2000000;local npc={}
 eq(OwnerOpenTrade(role,npc,"equipment",7),1,'open unchanged stock page')
 eq(role.opened_stock,native_shop,'actual stock selected')
 local calls=paid_calls
 eq(OwnerNativeBuy(role,npc,native_shop,1,index-1,0,1),1,'paid chest equipment purchase')
 eq(paid_calls,calls+1,'exactly one native purchase')
 eq(role.bought,id,'requested item bought');eq(role.gold,2000000-(chestPrices[id] or 450000),'native price retained')
end
local role=character();role.gold=1;local npc={};OwnerOpenTrade(role,npc,"equipment",7)
eq(OwnerNativeBuy(role,npc,native_shop,1,2,0,1),0,'unaffordable purchase rejected');eq(role.gold,1,'no free item or gold debit')
local calls=paid_calls
eq(OwnerNativeBuy(role,{},native_shop,1,2,0,1),0,'different NPC cannot reuse selection');eq(paid_calls,calls,'invalid trade never reaches native purchase')


-- Reproduce the actual native ItemCount callback signature and selected-slot lookup.
-- The rates are installed CharacterInfo cells, not multiplied by loot rates.
local originalRandom=math.random
local rates={1,1,1,1,1,0,0,0,0,0}
local killed=character();killed.player=false;killed.attrs[ATTR_HP]=0
local winner=character()
local selectedIDs={4283,4284,4285,4286,4287}
local selections=0
for selectedSlot=1,5 do
 for outcome=1,100 do
  math.random=function(lo,hi) if hi==100 then return outcome else return selectedSlot end end
  nativeSelected={count=99,slots={99}}
  local fb=nativeFallback
  Check_Baoliao(winner,killed,unpack(rates))
  eq(nativeFallback,fb,'known native fruit table bypasses old MF/rate filters')
  if outcome<=3 then
   eq(nativeSelected.count,1,'one fruit selected');eq(nativeSelected.slots[1],selectedSlot,'native slot')
   eq(selectedIDs[nativeSelected.slots[1]],4282+selectedSlot,'actual selected item ID');selections=selections+1
  else eq(nativeSelected.count,0,'failed roll clears previous native selection') end
 end
end
eq(selections,15,'3 percent independently for each controlled slot experiment')
math.random=function(lo,hi) return lo end
Check_Baoliao(winner,killed,1,1,1,1,1)
eq(nativeSelected.count,1,'five-entry TXT native callback also accepted')
local fb=nativeFallback
Check_Baoliao(winner,killed,10,20,30)
eq(nativeFallback,fb+1,'unrelated callback delegated intact')
local npc=character();npc.player=false
Check_Baoliao(npc,killed,unpack(rates));eq(nativeSelected.count,0,'NPC kill cannot keep stale fruit selection')
local ship=character();ship.player=false;ship.boat=true;ship.owner=winner
Check_Baoliao(ship,killed,unpack(rates));eq(nativeSelected.count,1,'player-owned ship native drop supported')
math.random=originalRandom

print('PASS '..checks..' Lua 5.0 assertions; original functions with simulated native API, not a live GameServer test')

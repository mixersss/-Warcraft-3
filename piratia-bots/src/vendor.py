"""Sell broad audited ordinary loot to real NPCs; quest/valuable items stay protected."""
import json,math,struct
from pathlib import Path
from town import Town,trade_page
from adventure import talk_request
from owner_shops import npc_near
from coral_supplies import spent_basic
from world_drops import NPC_TROPHY_PRICES

def sell_request(npc,slot,count):
 if not 0<=slot<256 or not 1<=count<=99:raise ValueError('Invalid NPC sale')
 return struct.pack('>IHBBB',npc,309,0,slot,count)

class Vendor(Town):
 def __init__(self,world,life,gear,role,rng,home,assets):
  super().__init__(world,life,gear,role,rng,home)
  self.junk={int(k):v for k,v in json.loads((Path(assets)/'junk-items.json').read_text())['items'].items()}
  expansion=(getattr(life,'owner_shops',None) or {}).get('world_expansion')
  self.trophy_buyback=NPC_TROPHY_PRICES if expansion else {}
  self.junk.update({identity:{} for identity in self.trophy_buyback})
  self.sell_patchouli=False
  self.batch_farming=False;self.stock_since=None
  self.patchouli_buyback=2000 if getattr(life,'owner_shops',None) and life.owner_shops.get('catalog_revision',0)>=56 else 1500
  self.last_confirmed_sale=None;self.price_warning=''
  self.sell_surplus_loot=False
  source=json.loads((Path(assets)/'world-mobs.json').read_text(encoding='utf-8'))['monsters']
  self.mob_loot={i for row in source.values() for i in row['drops']}
  self.next_sale=0;self.sales=self.confirmed_sales=self.sale_timeouts=0;self.batch=0;self.sale_target=None;self.sale_slot=None;self.sale_goals=[];self.failed_shops=set()
 def choices(self,policy):
  w=self.world
  if not w.bag_ready or w.bag_disabled:return []
  protected=policy.market.protected(policy) if policy.market else set()
  if self.sell_surplus_loot:
   from pet_care import PROTECTED
   protected.update(PROTECTED)
   from recovery import HP_FOOD,SP_FOOD
   protected.update(set(HP_FOOD)|set(SP_FOOD)|{885,886,3094,3095,3844,3879,3880})
   if policy.market:protected.update(policy.market.gem_ids())
  # These are explicitly NPC income goods, not stall/treasure/craft stock.
  # Actual active mission requirements are re-added below and still protected.
  if self.sell_surplus_loot:protected.difference_update({1000,684,1092})
  for feature in (policy.career,policy.story):
   if feature:
    protected.update(feature.needed_items())
    # A filled objective still needs its complete stack for delivery.
    quest=getattr(feature,'quest',None)
    if isinstance(quest,dict) and feature.active():
     protected.update(n['id'] for n in quest.get('needs',[]) if n['kind']==1)
  if policy.adventure:
   task=policy.adventure.farm()
   if task and task[1]:protected.add(task[1])
   for identity in policy.adventure.journal:
    objective=policy.adventure.grind.get(identity)
    if objective and objective[1]:protected.add(objective[1])
  choices=[]
  mechanics=getattr(policy,'mechanics',None)
  reserved=dict(mechanics.craft_reservations(w)) if mechanics else {}
  for slot,item in sorted(w.bag.items()):
   curated=bool(policy.market and getattr(policy.market.catalog,'curated_mode',False))
   spent=spent_basic(w,item)
   if curated and not self.sell_surplus_loot and item.identity in policy.market.catalog.items and item.identity!=4915 and not (self.sell_patchouli and item.identity==1000) and not spent:continue
   gear=self.gear.gear.get(item.identity,{})
   spare=(self.sell_surplus_loot and item.identity in self.mob_loot and str(item.identity) not in (getattr(self.life,'equipment_goals',None) or {}).get('items',{})
          and item.identity not in w.own.equipment.values() and not 5000<=item.identity<6000
          and (item.identity in self.junk or bool(gear and gear['kind'] in (1,2,3,4,7,9,11,20,22,23,24,27)
              and not self.gear.upgrade(w.own,item.identity,max(0,(w.bag_capacity or 0)-len(w.bag)),item)
              and not (w.own.model in gear['bodies'] and gear['level']<=w.own.values.get(0,0)+5
                       and (gear['jobs']==[-1] or w.own.values.get(4) in gear['jobs']) and gear['level']>w.own.values.get(0,0)))))
   novice=curated and bool(gear and 0<gear['level']<20 and not 5000<=item.identity<=5999 and item.identity not in w.own.equipment.values() and not self.gear.upgrade(w.own,item.identity,max(0,(w.bag_capacity or 0)-len(w.bag)),item))
   if (item.identity not in self.junk and not novice and not spare and not spent and not (self.sell_patchouli and item.identity==1000)) or item.identity in protected or not item.valid:continue
   safe_novice=(novice or spare and bool(gear)) and item.parameters[0] in (0,1000000000,2000000000,3000000000) and item.parameters[1]==0 and all((a==b==0) or (1<=a<=47 and 0<=b<=2000) for a,b in item.instance_attributes)
   if item.forge or (any(item.parameters) or any(a or b for a,b in item.instance_attributes)) and not safe_novice:continue
   keep=0 if item.identity in self.trophy_buyback or self.sell_patchouli and item.identity==1000 else min(item.count,reserved.get(item.identity,0));reserved[item.identity]=max(0,reserved.get(item.identity,0)-keep)
   count=min(99,item.count-keep)
   if count>0:choices.append((slot,item.identity,count))
  if self.sell_patchouli:choices.sort(key=lambda row:row[1]!=1000)
  return choices
 def finish_sale(self,now):
  self.context=None;self.pending=None;self.sale_target=None;self.sale_slot=None;self.batch=0;self.next_sale=now;self.sale_goals=[];self.failed_shops.clear()
 def observe(self,command,payload,now,send):
  if not self.context:return False
  npc,stage,deadline=self.context
  if command==802 and stage=='talk':
   result=super().observe(command,payload,now,send)
   if not self.context:
    refused=tuple(self.sale_target['position']) if self.sale_target else None
    previous=set(self.failed_shops)
    self.finish_sale(now)
    self.failed_shops.update(previous)
    if refused:self.failed_shops.add(refused)
   return result
  if command==805 and stage=='shop':
   source,_=trade_page(payload)
   if source==npc:self.context=npc,'ready',now+60
   return True
  return command in (801,802,803,805,806,807,808)
 def tick(self,now,policy,safe,dialogue_busy=False):
  w=self.world
  if self.pending:
   slot,identity,before,cash,deadline=self.pending
   item=w.bag.get(slot);after=item.count if item and item.identity==identity else 0
   if after<before and w.own.values.get(8,cash)>cash:
    units=before-after;received=w.own.values.get(8,cash)-cash
    self.last_confirmed_sale={'item_id':identity,'units':units,'gold_received':received,'unit_price':received//units if received%units==0 else None}
    if identity==1000 and self.sell_patchouli and received!=units*self.patchouli_buyback:self.price_warning='Выкуп Пачкули не совпадает с'+str(self.patchouli_buyback)+'G: проверь установленный серверный патч'
    if identity in self.trophy_buyback and received!=units*self.trophy_buyback[identity]:
     self.price_warning='Цена выкупа трофея '+str(identity)+' не совпала с установленной.'
    self.confirmed_sales+=1;self.pending=None;self.batch+=1
    self.context=self.context[0],'ready',now+60
   elif now>=deadline:self.sale_timeouts+=1;self.finish_sale(now)
   return True
  if self.context:
   npc,stage,deadline=self.context
   if now>=deadline:self.sale_timeouts+=1;self.finish_sale(now);return False
   if stage=='ready':
    choices=self.choices(policy)
    actor=w.entities.get(npc)
    if not choices or not actor or math.dist(actor.position,policy.position(now))>250:self.finish_sale(now);return False
    slot,identity,count=choices[0];item=w.bag[slot]
    policy.send(308,sell_request(npc,slot,count));self.sales+=1
    self.pending=slot,identity,item.count,w.own.values.get(8,0),now+12
    self.context=npc,'confirmation',now+12
   return True
  if not safe or dialogue_busy:
   self.reason='ожидает безопасного завершения боя или другого диалога';return False
  choices=self.choices(policy)
  if not choices:
   self.stock_since=None;self.reason='нет разрешённых простых трофеев для продажи';return False
  shops=self.life.services['shops'].get(w.map,[])
  if not shops:self.reason='нет известного торговца на текущей карте';return False
  component=getattr(policy.nav,'land_component',None)
  own_component=component(policy.position(now)) if component else None
  if own_component:
   shops=[s for s in shops if any(component((s['position'][0]+dx,s['position'][1]+dy))==own_component
             for dx,dy in ((0,0),(-150,0),(0,-150),(150,0),(0,150)))]
  if not shops:self.reason='нет торговца на доступной части карты';return False
  if self.batch_farming and not self.sale_target:
   if self.stock_since is None:self.stock_since=now
   count=sum(n for _,identity,n in choices if identity in (1000,4915) or identity in self.trophy_buyback)
   nearby=any(math.dist(policy.position(now),s['position'])<=350 for s in shops)
   urgent=(w.bag_capacity or 0)-len(w.bag)<=4 or w.own.values.get(8,0)<500 or bool(getattr(policy,'supply_funding_goal',0))
   if not nearby and not urgent and count<30 and now-self.stock_since<300:
    self.reason='копит партию добычи; продолжает охоту';return False
  if not self.sale_target:
   available=[s for s in shops if tuple(s['position']) not in self.failed_shops]
   if not available:
    self.failed_shops.clear();self.reason='ищет доступный путь к другому торговцу';return False
   self.sale_target=min(available,key=lambda s:math.dist(policy.position(now),s['position']))
   point=self.sale_target['position'];goals=[]
   # Stop beside the merchant within interaction range, rather than its centre.
   for dx,dy in ((-150,0),(0,-150),(150,0),(0,150),(-100,-100),(100,-100),(-100,100),(100,100),(0,0)):
    g=policy.nav.nearest((point[0]+dx,point[1]+dy),1)
    if isinstance(g,(tuple,list)) and len(g)==2 and math.dist(g,point)<=220 and tuple(g) not in goals:goals.append(tuple(g))
   goals.sort(key=lambda g:math.dist(policy.position(now),g))
   self.sale_goals=goals
  point=self.sale_target['position']
  self.reason='продаёт лишние обычные трофеи торговцу'
  npc=npc_near(w,point)
  if npc and math.dist(policy.position(now),npc.position)<=220:
   policy.send(301,talk_request(npc.identity));self.context=npc.identity,'talk',now+8;return True
  while self.sale_goals:
   if policy.move_to(self.sale_goals[0],now):return True
   self.sale_goals.pop(0)
  self.failed_shops.add(tuple(point));self.sale_target=None
  self.reason='ищет доступный путь к другому торговцу';return False
 def summary(self):return {'last_confirmed_sale':self.last_confirmed_sale,'price_warning':self.price_warning,'merchant':self.sale_target.get('name') if self.sale_target else None,'merchant_region':self.sale_target.get('region') if self.sale_target else None,'destination':self.sale_target['position'] if self.sale_target else None,'route_goal':list(self.sale_goals[0]) if self.sale_goals else None,'sale_requests':self.sales,'confirmed_sales':self.confirmed_sales,'confirmation_timeouts':self.sale_timeouts,'state':self.reason or 'ожидание лишних трофеев','pending_sale':bool(self.pending),'free_bag_slots':max(0,(self.world.bag_capacity or 0)-len(self.world.bag)), 'bag_capacity':self.world.bag_capacity,'bag_used':len(self.world.bag),'bag_items':[{'slot':slot,'id':item.identity,'count':item.count,'energy':item.energy,'max_energy':item.max_energy,'valid':item.valid,'plain':not(item.forge or any(item.parameters) or any(a or b for a,b in item.instance_attributes)),'junk_whitelisted':item.identity in self.junk} for slot,item in sorted(self.world.bag.items())]}

"""Normal NPC purchases and occasional city breaks; money/inventory are server-owned."""
import math,struct,time
from classic_wire import Reader,ProtocolError
from adventure import talk_request
from owner_shops import npc_near
from coral_supplies import damage_ready,required_links

def function_request(npc,page,index):return struct.pack('>IHBB',npc,303,page,index)
def buy_request(npc,page,index,count):
    if not 0<=page<4 or not 0<=index<128 or not 1<=count<=20:raise ValueError('Invalid purchase')
    return struct.pack('>IHBBBBB',npc,309,1,page,index,0,count)

def trade_page(payload):
    r=Reader(payload);npc,kind,param,count=r.long(),r.byte(),r.long(),r.byte()
    if kind!=1 or count>4:raise ProtocolError('Unsupported NPC shop type')
    offers=[]
    for _ in range(count):
        page,n=r.byte(),r.byte()
        if page>=4 or n>128:raise ProtocolError('Unsupported shop page')
        for index in range(n):offers.append((r.short(),page,index))
    r.end();return npc,offers

class Town:
    def __init__(self,world,life,gear,role,rng,home,rest_directory=None,owner=None):
        self.world,self.life,self.gear,self.role,self.rng=world,life,gear,role,rng
        self.home=home;self.next_break=None;self.rest_until=0;self.rest_arrived=None
        self.next_shop=0;self.context=None;self.pending=None
        self.requests=self.confirmed=self.timeouts=self.breaks=0
        self.target_shop=None;self.wanted=None;self.reason=''
        self.rest_directory=rest_directory;self.owner=owner or str(world.own_id)
        self.work_kills=self.work_quests=0;self.work_baseline=None;self.last_rest=0;self.rest_due=False
        self.rest_goal=None;self.rest_pause_until=0;self.walk_stops=0
        self.npcs=getattr(life,'npcs',None);self.supply_plan=None;self.failed_suppliers={};self.next_supply_check=0;self.knowledge_plans=0
        self.petcare=None
        self.food_visit_requested=False
        self.professions=None
        self.treasure=None
        self.crafting=None
        self.xp_boosters=None
        self.hunt_travel=None
        self.last_purchase_failure=None
        self.visit_started=None;self.visit_deadline=0;self.visit_key=None;self.approach_timeouts=0
        self.progression_visit=False
        self.local_maintenance=None;self.next_maintenance=0
        self.trip_purchase=False
        self.hunt_local_only=False
        self.missing_shop_npc_since=None
        from service_budget import ServiceBudget
        self.service_budget=ServiceBudget()
        self.optional_purchase=False
        self.approach_progress=None
        self.equipment_choices_key=None;self.equipment_choices=()
        self.equipment_goal_scans=0;self.equipment_goal_cache_hits=0
        from progression_funding import ProgressionFunding
        self.development=ProgressionFunding(world,self)

    def optional_allowed(self,now):
        return self.service_budget.allowed(now,self.world.own)

    def development_ready(self):
        return bool(self.development.item() and self.world.own.values.get(8,0)>=self.development.funding_target())

    def required_purchase(self,identity):
        return identity in self.required_purchases()

    def required_purchases(self):
        """Keep real recovery/class/travel purchases possible during hunting debt."""
        from recovery import HP_FOOD,SP_FOOD
        from pet_care import PET_IDS
        # A committed remote supplier can provide a weapon unavailable in the
        # current map's offers; keep that essential choice while still unarmed.
        committed=set(getattr(self,'combat_items',())) if self.combat_supply_required() else set()
        self.critical_items()
        self.combat_items.update(committed)
        trip={i for i,_,_ in self.hunt_travel.purchase_goals()} if self.hunt_travel else set()
        result=self.combat_items|committed|set(HP_FOOD)|set(SP_FOOD)|trip
        if self.petcare and not self.petcare.any_fairy():result.update(PET_IDS)
        if self.petcare and (self.petcare.needs_food_visit() or
                self.petcare.any_fairy() and self.petcare.count(2312)<getattr(self.petcare,'food_stock_target',lambda:6)()):result.add(2312)
        if self.emergency_ticket and not self.count(self.emergency_ticket):result.add(self.emergency_ticket)
        if self.development.item():result.add(self.development.item())
        if self.crafting:
            goals=getattr(self.crafting,'urgent_purchase_goals',lambda now:[])(time.monotonic())
            result.update(i for i,_,_ in goals)
        sword=self.crusader_sword_goal()
        if sword:result.add(sword)
        fruit=getattr(self.petcare,'ripe_fruit',lambda:None)()
        if fruit and not self.count(fruit):result.add(fruit)
        return result
    def urgent_coral(self):
        return self.world.own.values.get(4) in (4,16) and not damage_ready(self.world,self.gear)
    def combat_supply_required(self):
        w=self.world;job=w.own.values.get(4)
        if job in (4,16):return self.urgent_coral()
        if job in (1,8,9):
            detail=w.own.equipment_details.get(9,{})
            primary=w.own.equipment.get(9)
            broken=(primary and detail.get('identity')==primary and
                    (detail.get('valid') is False or
                     (detail.get('max_endurance',0)>0 and detail.get('endurance',0)<=0)))
            observed_unarmed=(not primary and w.default_skill_updates>0 and not w.default_skill)
            if not broken and not observed_unarmed:return False
        kinds=(9,) if job in (5,13,14) else (3,4) if job in (2,12) else (1,2) if job in (1,8,9) else ()
        if not kinds:return False
        for link in ((9,) if job in (1,8,9) or 9 in kinds else (6,9)):
            identity=w.own.equipment.get(link);detail=w.own.equipment_details.get(link,{})
            if (self.gear.types.get(identity) in kinds and detail.get('valid',True)
                    and (detail.get('max_endurance',0)<=0 or detail.get('endurance',0)>0)):return False
        return not any(self.gear.types.get(i.identity) in kinds and self.gear.compatible(w.own,i.identity,i) and i.valid
                       and (i.max_endurance<=0 or i.endurance>0) for i in w.bag.values())
    def note_progress(self,kills,quests):
        if self.work_baseline is None:self.work_baseline=(kills,quests)
        self.work_kills=max(0,kills-self.work_baseline[0]);self.work_quests=max(0,quests-self.work_baseline[1])
        if self.work_kills>=12 or self.work_quests>=2:self.rest_due=True
    def end_rest(self,now):
        if self.rest_directory:self.rest_directory.release(self.owner)
        self.rest_until=0;self.rest_arrived=None;self.rest_due=False;self.last_rest=now
        self.work_baseline=None;self.work_kills=self.work_quests=0
        self.next_break=now+600
        self.rest_goal=None;self.rest_pause_until=0
    def choose_walk_stop(self,now,policy):
        for _ in range(12):
            angle=self.rng.uniform(0,math.tau);radius=self.rng.uniform(600,1600)
            raw=(round(self.home[0]+radius*math.cos(angle)),round(self.home[1]+radius*math.sin(angle)))
            goal=policy.nav.nearest(raw,3)
            if not goal or math.dist(goal,policy.position(now))<350:continue
            if any(e.identity!=self.world.own_id and e.control in (1,2,3) and math.dist(e.position,goal)<250 for e in self.world.entities.values()):continue
            if policy.nav.path(policy.position(now),goal):return goal
        return None
    def equipment_goal(self):
        data=getattr(self.life,'equipment_goals',None);owner=getattr(self.life,'owner_shops',None);w=self.world
        if not data or not owner or owner.get('catalog_revision',0)<55:return None
        free=max(0,(w.bag_capacity or 0)-len(w.bag));owned=frozenset(i.identity for i in w.bag.values())
        # Catalogs are loaded once for a run. Native changes invalidate this
        # per-actor result; cash changes only re-rank the same real candidates.
        # Do not rescore every item from every nested funding/shop predicate.
        from equipment import loadout_signature
        stock=tuple(sorted((i.identity,i.count) for i in w.bag.values()))
        signature=(id(data),id(self.life.prices),id(self.gear),free,owned,stock,loadout_signature(w.own))
        if signature!=self.equipment_choices_key:
            choices=[]
            candidates=dict(data['items'])
            for shops in getattr(self.life,'services',{}).get('shops',{}).values():
                for shop in shops:
                    for identity in shop['offers']:
                        meta=getattr(self.gear,'gear',{}).get(identity,{})
                        if meta.get('links') in ([3],[4]):candidates.setdefault(str(identity),{'level':meta['level']})
            for key,row in candidates.items():
                identity=int(key)
                quantity=max(0,self.gear_stock_target(identity)-self.count(identity))
                if not quantity or not self.gear.compatible(w.own,identity):continue
                if self.gear_stock_target(identity)==2 and free<quantity+1:continue
                upgrade=self.gear.upgrade(w.own,identity,free) or getattr(self.gear,'offhand_upgrade',lambda *a:None)(w.own,identity,free)
                pair=getattr(self.gear,'pair_purchase_gain',lambda *a:None)(w.own,identity)
                if pair and free>=quantity+1:upgrade=upgrade or (pair,[9,6])
                price=self.life.prices.get(identity,0)*quantity
                if upgrade and price>0:choices.append((row['level'],price,-upgrade[0],identity))
            self.equipment_choices=tuple(choices);self.equipment_choices_key=signature
            self.equipment_goal_scans+=1
        else:self.equipment_goal_cache_hits+=1
        choices=self.equipment_choices
        if choices and w.own.values.get(0,0)>=40:
            affordable=[row for row in choices if row[1]<=max(0,w.own.values.get(8,0)-5000)]
            # Replace novice gloves/boots before another expensive higher-tier
            # accessory. Candidates still require real compatibility and gain.
            basics=[]
            for row in affordable:
                links=getattr(self.gear,'gear',{}).get(row[3],{}).get('links',[])
                if links not in ([3],[4]):continue
                worn=getattr(self.gear,'gear',{}).get(w.own.equipment.get(links[0]),{})
                if worn.get('level',0)<=10 and row[0]>=20:basics.append(row)
            if basics:return min(basics,key=lambda row:(-row[0],row[2],row[1],row[3]))[3]
            return min(affordable or choices,key=lambda row:(-row[0],row[1],row[2],row[3]))[3]
        return min(choices)[3] if choices else None
    def equipment_savings(self):
        goal=self.equipment_goal()
        return self.life.prices.get(goal,0)*max(0,self.gear_stock_target(goal)-self.count(goal)) if goal else 0

    def gear_stock_target(self,identity):
        if self.world.own.values.get(4)!=9:return 1
        return 2 if getattr(self.gear,'pair_purchase_gain',lambda *a:None)(self.world.own,identity) else 1

    def crusader_sword_goal(self):
        if self.world.own.values.get(4)!=9:return None
        identity=self.equipment_goal()
        if (identity and getattr(self.gear,'types',{}).get(identity)==1 and self.world.own.values.get(8,0)>=
                self.life.prices.get(identity,0)*max(0,self.gear_stock_target(identity)-self.count(identity))+5000):return identity
        return None
    def healing_supply_goal(self):
        from recovery import HP_FOOD,SP_FOOD
        w=self.world
        if not w.own or w.own.values.get(0,0)<20:return None
        offered={i for shop in self.life.services['shops'].get(w.map,[]) for i in shop['offers']}
        for attribute,foods in ((31,HP_FOOD),(32,SP_FOOD)):
            maximum=w.own.values.get(attribute,1)
            stock=sum(foods.get(i.identity,0)*i.count for i in w.bag.values() if i.valid)
            if stock>=max(100,maximum):continue
            affordable=[i for i in foods if i in offered and 0<self.life.prices.get(i,0)<=max(0,w.own.values.get(8,0)-100)]
            if not affordable:continue
            identity=max(affordable,key=lambda i:(min(foods[i],maximum*.4),-self.life.prices[i]/foods[i]))
            count=min(20,max(2,(maximum*2-stock+foods[identity]-1)//foods[identity]))
            count=min(count,max(0,(w.own.values.get(8,0)-100)//self.life.prices[identity]))
            if count:return identity,int(count)
        return None
    def critical_items(self,map_name=None):
        w=self.world;job=w.own.values.get(4);result=[];shop_map=map_name or w.map
        w.own.required_coral_links=required_links(w)
        if job in (1,8,9) and self.combat_supply_required():
            swords=[i for shop in self.life.services['shops'].get(shop_map,[]) for i in shop['offers']
                    if self.gear.types.get(i) in (1,2) and self.gear.compatible(w.own,i)
                    and self.life.prices.get(i,0)>0]
            if swords:result.append(min(swords,key=lambda i:(self.life.prices[i],i)))
        if job in (5,13,14) and not (self.gear.types.get(w.own.equipment.get(9))==9 and w.own.equipment_details.get(9,{}).get('valid',True)):
            if not any(self.gear.types.get(i.identity)==9 and self.gear.compatible(w.own,i.identity) and i.valid for i in w.bag.values()):
                staves=[i for shop in self.life.services['shops'].get(shop_map,[]) for i in shop['offers'] if self.gear.types.get(i)==9 and self.gear.compatible(w.own,i)]
                if staves:result.append(min(staves,key=lambda i:(self.life.prices.get(i,10**9),i)))
        if job in (2,12) and not any(self.gear.types.get(w.own.equipment.get(link)) in (3,4) and w.own.equipment_details.get(link,{}).get('valid',True) for link in (6,9)):
            if not any(self.gear.types.get(i.identity) in (3,4) and self.gear.compatible(w.own,i.identity) and i.valid for i in w.bag.values()):
                bows=[i for shop in self.life.services['shops'].get(shop_map,[]) for i in shop['offers'] if self.gear.types.get(i) in (3,4) and self.gear.compatible(w.own,i)]
                if bows:result.append(min(bows,key=lambda i:(self.life.prices.get(i,10**9),i)))
        from skill_plan import SkillPlan
        books=[]
        primary_books=set()
        if self.role:
            plan=SkillPlan(w,self.role,self.life)
            books=plan.missing_books()
            primary={4:214,16:214,5:99,13:99,14:99}.get(job)
            if primary and not w.skills.get(primary,{}).get('level'):
                primary_books={step['book'] for step in plan.last_steps
                               if step.get('goal_skill')==primary and step['blocker']=='нужна книга'}
                books=list(dict.fromkeys([*sorted(primary_books),*books]))
        if job in (4,16):
            for link in sorted(required_links(w),key=lambda n:(n!=7,n)):
                current=w.own.equipment.get(link,0);details=w.own.equipment_details.get(link,{})
                cost=max(1,w.skills.get({5:213,6:216,7:214}[link],{}).get('energy',1))
                if self.gear.types.get(current)==29 and details.get('valid') and details.get('energy',0)>=cost:continue
                if any(self.gear.gear.get(i.identity,{}).get('kind')==29 and link in self.gear.gear[i.identity]['links'] and i.energy>=cost for i in w.bag.values()):continue
                options=[i for shop in self.life.services['shops'].get(shop_map,[]) for i in shop['offers']
                         if self.gear.gear.get(i,{}).get('kind')==29 and link in self.gear.gear[i]['links'] and self.gear.compatible(w.own,i)]
                if options:result.append(min(options,key=lambda i:(self.life.prices.get(i,10**9),i)))
        self.combat_items=set(result)
        self.combat_items.update(primary_books)
        for identity in books:
            skill=self.life.books.get(identity,{}).get('skill')
            if (skill==99 and job in (5,13,14) or skill==214 and job in (4,16)) and not w.skills.get(skill,{}).get('level'):
                self.combat_items.add(identity)
        result.extend(books)
        heal=self.healing_supply_goal()
        if heal:result.append(heal[0])
        level=w.own.values.get(0,0)
        ticket=4602 if level>=20 else {'garner':4602,'magicsea':4603,'darkblue':4604}.get(w.map)
        target=2 if level>=20 and not self.progression_visit else 1
        self.emergency_ticket_quantity=max(0,target-self.count(ticket)) if ticket else 0
        self.emergency_ticket=ticket if ticket and job and level>=10 and self.emergency_ticket_quantity else None
        if self.emergency_ticket:result.append(self.emergency_ticket)
        if (job and not w.skills.get(241,{}).get('level',0) and w.own.values.get(13,0)>0
                and not any(i.identity==3296 for i in w.bag.values())):
            result.append(3296)
        if self.petcare:result.extend(identity for identity,_,_ in self.petcare.purchase_goals())
        if self.professions:result.extend(identity for identity,_,_ in self.professions.purchase_goals())
        if self.treasure:result.extend(identity for identity,_,_ in self.treasure.purchase_goals())
        if self.crafting:result.extend(identity for identity,_,_ in self.crafting.purchase_goals())
        if self.xp_boosters:
            result.extend(identity for identity,_,_ in self.xp_boosters.purchase_goals())
            offered={i for shop in self.life.services['shops'].get(shop_map,[]) for i in shop['offers']}
            result.extend(identity for identity,_,_ in self.xp_boosters.purchase_goals(offers=offered))
        if self.hunt_travel:result.extend(identity for identity,_,_ in self.hunt_travel.purchase_goals())
        goal=self.equipment_goal()
        if goal:result.append(goal)
        if self.development.item():result.append(self.development.item())
        if self.petcare and self.petcare.needs_food_visit() and 2312 in result:
            result=[2312]+[i for i in result if i!=2312]
        return result
    def spend_limit(self,identity):
        cash=self.world.own.values.get(8,0)
        reserve=100+(self.supply_plan.get('reserved_travel_gold',0)//2 if self.supply_plan else 0)
        if identity==self.development.item():reserve=max(5000,reserve)
        if identity in (817,867,635) and self.life.prices.get(identity)==1:
            reserve=self.supply_plan.get('reserved_travel_gold',0)//2 if self.supply_plan else 0
        from pet_care import PET_IDS
        if self.petcare and identity in PET_IDS:reserve+=max(0,2-self.petcare.count(2312))*self.life.prices.get(2312,0)
        critical=self.critical_items()
        if self.supply_plan and self.supply_plan.get('critical') and self.supply_plan['item']==identity:critical.append(identity)
        from recovery import HP_FOOD,SP_FOOD
        essential=identity in self.combat_items or identity in PET_IDS|set(HP_FOOD)|set(SP_FOOD)|{2312,227,4602,4603,4604}
        if self.hunt_travel and self.hunt_travel.plan and identity in {i for i,n,r in self.hunt_travel.purchase_goals()}:essential=True
        if self.supply_plan and self.supply_plan.get('critical') and self.supply_plan['item']==identity and self.gear.types.get(identity) in (3,4,9,29):essential=True
        if self.petcare and not essential:reserve+=min(max(0,cash-reserve),self.petcare.savings())
        goal=self.equipment_goal()
        if goal and identity not in critical:reserve+=min(max(0,cash-reserve),self.equipment_savings())
        return max(0,cash-reserve) if identity in critical else min(cash//4,max(0,cash-reserve))
    def essential_funding_target(self,repair_cost=0):
        w=self.world
        prices=self.life.prices
        weapons=[]
        if self.combat_supply_required():
            self.critical_items()
            weapons=[prices[i]+(0 if i in (817,867,635) and prices[i]==1 else 100)
                     for i in self.combat_items if prices.get(i,0)>0]
        if repair_cost:weapons.append(repair_cost)
        costs=[min(weapons)] if weapons else []
        if w.own.values.get(1,0)<w.own.values.get(31,1)*.85 and not self.count(1847) and prices.get(1847,0)>0:
            costs.append(max(100+prices[1847],4*prices[1847]))
        if self.petcare and self.petcare.urgent_hunger() and self.petcare.needs_food_visit() and prices.get(2312,0)>0:
            costs.append(100+prices[2312])
        if w.own.values.get(0,1)>=20:
            from recovery import HP_FOOD,SP_FOOD
            offered={i for shop in self.life.services['shops'].get(w.map,[]) for i in shop['offers']}
            for foods in (HP_FOOD,SP_FOOD) if w.own.values.get(4) in (4,5,13,14,16) else (HP_FOOD,):
                available=[prices[i] for i in offered&set(foods) if prices.get(i,0)>0]
                if available and not any(i.valid and i.identity in foods for i in w.bag.values()):costs.append(100+4*min(available))
        costs.append(self.development.funding_target())
        if self.crafting:costs.append(getattr(self.crafting,'funding_target',lambda now:0)(time.monotonic()))
        fruit=getattr(self.petcare,'ripe_fruit',lambda:None)()
        if fruit and not self.count(fruit) and prices.get(fruit,0)>0:costs.append(prices[fruit]+100)
        return max(costs,default=0)

    def choose_want(self):
        w=self.world;cash=w.own.values.get(8,0)
        if not w.bag_ready or w.bag_disabled or cash<1:return None
        free=(w.bag_capacity or 0)-len(w.bag)
        if free<2:return None
        if self.petcare and self.petcare.needs_food_visit() and not self.combat_supply_required() and w.own.values.get(1,0)>w.own.values.get(31,1)*.55:
            goal=next(((i,n) for i,n,_ in self.petcare.purchase_goals() if i==2312),None)
            price=self.life.prices.get(2312,0)
            if goal and price>0 and price<=self.spend_limit(2312):return 2312,min(goal[1],self.spend_limit(2312)//price)
        food=sum(item.count for item in w.bag.values() if item.identity==1847)
        critical=self.critical_items()
        if self.urgent_coral() and (food>=2 or any(self.life.prices.get(i)==1 for i in critical)) and w.own.values.get(1,0)>w.own.values.get(31,1)*.55:
            for identity in critical:
                if self.gear.types.get(identity)==29 and 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,1
        healing=self.healing_supply_goal()
        if healing:return healing
        if (self.hunt_travel and self.hunt_travel.plan and not self.combat_supply_required()
                and w.own.values.get(1,0)>=w.own.values.get(31,1)*.85):
            for identity,count,_ in self.hunt_travel.purchase_goals():
                price=self.life.prices.get(identity,0)
                if 0<price<=self.spend_limit(identity):return identity,min(count,self.spend_limit(identity)//price)
        from recovery import HP_FOOD
        if food<5 and not any(i.identity in HP_FOOD and i.identity!=1847 and i.valid for i in w.bag.values()) and 0<self.life.prices.get(1847,0)<=self.spend_limit(1847):return 1847,min(10,15-food)
        if cash<120:return None
        for identity in critical:
            if identity in self.combat_items and 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,1
        ticket=getattr(self,'emergency_ticket',None)
        if ticket and not self.count(ticket) and 0<self.life.prices.get(ticket,0)<=self.spend_limit(ticket):return ticket,1
        if self.hunt_travel and self.hunt_travel.plan:
            for identity,count,_ in self.hunt_travel.purchase_goals():
                price=self.life.prices.get(identity,0)
                if 0<price<=self.spend_limit(identity):return identity,min(count,self.spend_limit(identity)//price)
        for identity in (getattr(self.petcare,'ripe_fruit',lambda:None)(),self.development.item()):
            if identity and not self.count(identity) and 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,1
        if getattr(self,'hunting_debt',False):
            if self.petcare and not self.petcare.any_fairy():
                identity=self.petcare.purchase_identity()
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,1
            return None
        if getattr(self,'local_boost_item',None):return self.local_boost_item,1
        if getattr(self,'local_fruit_item',None):return self.local_fruit_item,1
        if self.local_maintenance:return self.local_maintenance
        offered={i for shop in self.life.services['shops'].get(w.map,[]) for i in shop['offers']}
        # A second return ticket must not replace the planned camp ticket or a
        # nearby development purchase. Stock it only where it is actually sold.
        if (not self.progression_visit and ticket in offered and self.count(ticket)
                and 0<self.life.prices.get(ticket,0)<=self.spend_limit(ticket)):
            return ticket,min(self.emergency_ticket_quantity,self.spend_limit(ticket)//self.life.prices[ticket])
        if self.progression_visit:return None
        if self.petcare:
            for identity,count,_ in self.petcare.purchase_goals():
                price=self.life.prices.get(identity,0)
                if 0<price<=self.spend_limit(identity):return identity,min(count,max(1,self.spend_limit(identity)//price))
        if self.professions:
            for identity,count,_ in self.professions.purchase_goals():
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,count
        if self.crafting:
            for identity,count,_ in self.crafting.purchase_goals():
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,min(20,count)
        for identity in self.critical_items():
            if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,1
        for identity,book in self.life.books.items():
            if (self.life.can_learn(w,book) and w.own.values.get(7,0)>=book['cost']
                    and not w.skills.get(book['skill'],{}).get('level',0)
                    and not any(i.identity==identity for i in w.bag.values())
                    and 0<self.life.prices.get(identity,0)<=self.spend_limit(identity)):return identity,1
        if self.xp_boosters:
            for identity,count,_ in self.xp_boosters.purchase_goals():
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,count
        if self.hunt_travel:
            for identity,count,_ in self.hunt_travel.purchase_goals():
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity):return identity,count
        owned={i.identity for i in w.bag.values()}
        for shop in self.life.services['shops'].get(w.map,[]):
            for identity in shop['offers']:
                quantity=max(0,self.gear_stock_target(identity)-self.count(identity))
                upgrade=(self.gear.upgrade(w.own,identity,free)
                         or getattr(self.gear,'offhand_upgrade',lambda *a:None)(w.own,identity,free)
                         or getattr(self.gear,'pair_purchase_gain',lambda *a:None)(w.own,identity))
                if not quantity or not upgrade:continue
                if 0<self.life.prices.get(identity,0)*quantity<=self.spend_limit(identity):return identity,quantity
        return None
    def plan_supplies(self,now,policy):
        """Use all known city sellers; a source record never bypasses live menus."""
        if not self.npcs or now<self.next_supply_check or self.world.own.values.get(4,0)==0:return None
        self.next_supply_check=now+60
        w=self.world;own=w.own;cash=own.values.get(8,0);free=(w.bag_capacity or 0)-len(w.bag)
        if not w.bag_ready or w.bag_disabled or free<2:return None
        attack_blocked=self.combat_supply_required()
        healing=self.healing_supply_goal()
        food=sum(i.count for i in w.bag.values() if i.identity==1847)
        # Missing apples must not prohibit discovery of the only usable staff
        # in another city. Without that staff a caster cannot earn more food.
        staff_blocked=(own.values.get(4) in (5,13,14) and self.combat_supply_required()
                       and own.values.get(1,0)>own.values.get(31,1)*.55)
        trip_items={i for i,n,r in self.hunt_travel.purchase_goals()} if self.hunt_travel and self.hunt_travel.plan else set()
        coral_only=food<5 and not staff_blocked and not trip_items and not self.development.item()
        if coral_only and not ((food>=2 or self.life.prices.get(867)==1) and self.urgent_coral() and own.values.get(1,0)>own.values.get(31,1)*.55):return None
        portals=getattr(getattr(policy,'travel',None),'portals',None)
        if not isinstance(portals,dict):portals=None
        owned={i.identity for i in w.bag.values()};options=[]
        required=self.required_purchases() if not self.optional_allowed(now) else None
        trip_items={i for i,n,r in self.hunt_travel.purchase_goals()} if self.hunt_travel and self.hunt_travel.plan else set()
        repeated={}
        sword_goal=self.crusader_sword_goal()
        if sword_goal:repeated[sword_goal]=max(1,self.gear_stock_target(sword_goal)-self.count(sword_goal))
        if healing:repeated[healing[0]]=min(20,healing[1])
        for feature in (self.crafting,self.xp_boosters,self.hunt_travel):
            if feature:
                for identity,count,_ in feature.purchase_goals():
                    if count>0:repeated[identity]=min(20,count)
        for map_name in ('garner','magicsea','darkblue'):
            if self.hunt_local_only and map_name!=w.map:continue
            fee=0;approach=0
            if map_name!=w.map:
                edges=[(n,e) for n in (portals or {}).get('nodes',[]) if n['map']==w.map
                       and self.supplier_on_current_land(policy,n['position'],now)
                       for e in n['routes'] if e['map']==map_name]
                if not edges:continue
                node,edge=min(edges,key=lambda ne:math.dist(own.position,ne[0]['position']))
                fee=0 if own.values.get(0,0)<=edge['free_through_level'] else edge['fare']
                # Reserve the paid return journey as well as the next100G of supplies.
                reserve=2*fee+100;approach=math.dist(own.position,node['position'])+9600
                arrival=edge['arrival_cm']
            else:reserve=100;arrival=own.position
            essentials=set(self.critical_items(map_name))
            combat_items=set(self.combat_items)
            for shop in self.npcs.shops(map_name):
                if self.failed_suppliers.get(self.supplier_key(shop),0)>now:continue
                if self.hunt_local_only and math.dist(own.position,shop['position'])>4500:continue
                if map_name==w.map and not self.supplier_on_current_land(policy,shop['position'],now):continue
                for identity in shop['offers']:
                    if required is not None and identity not in required:continue
                    if identity in owned and identity not in combat_items and identity not in repeated:continue
                    if coral_only and not (identity in combat_items and self.gear.types.get(identity)==29):continue
                    price=self.life.prices.get(identity,0)
                    if self.gear_stock_target(identity)==2 and free<max(0,2-self.count(identity))+1:continue
                    from pet_care import PET_IDS
                    food_reserve=max(0,2-self.petcare.count(2312))*self.life.prices.get(2312,0) if self.petcare and identity in PET_IDS else 0
                    purchase_reserve=0 if map_name==w.map and identity in (817,867,635) and price==1 else reserve
                    if identity==self.development.item():purchase_reserve=max(5000,purchase_reserve)
                    if price<=0 or price+purchase_reserve+food_reserve>cash:continue
                    if self.petcare and identity not in PET_IDS|{1847,227,2312,4602,4603,4604}|trip_items and identity not in self.combat_items and price>max(0,cash-reserve-self.petcare.savings()):continue
                    critical=identity in essentials
                    # Owning enough gold for Revival or a secondary upgrade is
                    # not a reason to leave the hunting map before earning XP.
                    # This applies before a camp has been committed as well.
                    if map_name!=w.map and getattr(policy,'fast_progression',False) is True:
                        earned=getattr(getattr(policy,'learning',None),'session_gain',0)>0
                        survival=(healing and identity==healing[0] and
                                  (own.values.get(1,0)<own.values.get(31,1)*.85 or getattr(policy,'mana_resting',False)))
                        pet_food=(identity==2312 and self.petcare and self.petcare.needs_food_visit())
                        book=self.life.books.get(identity,{})
                        # A paid survival-skill goal must not require winning
                        # fights without that same missing heal/shield first.
                        safety_book=(identity==self.development.item() and self.development_ready()
                                     and book.get('skill') in (97,103,106)
                                     and not w.skills.get(book['skill'],{}).get('level')
                                     and own.values.get(7,0)>=book.get('cost',1)
                                     and self.life.can_learn(w,book))
                        last=getattr(getattr(policy,'learning',None),'last_progress_at',None)
                        recovery_gear=(identity==self.development.item() and self.development_ready()
                                       and own.values.get(0,0)>=35 and last is not None and now-last>=180
                                       and (self.gear.upgrade(own,identity,free)
                                            or getattr(self.gear,'offhand_upgrade',lambda *a:None)(own,identity,free)))
                        forge_supply=bool(self.crafting and identity in {i for i,_,_ in getattr(self.crafting,'urgent_purchase_goals',lambda n:[])(now)})
                        if not (earned or identity in combat_items or identity in trip_items or survival or pet_food or safety_book or identity==sword_goal or recovery_gear or forge_supply):continue
                    urgent=(identity in combat_items or identity==self.emergency_ticket or identity in trip_items
                            or identity==self.development.item()
                            or self.local_maintenance and identity==self.local_maintenance[0]
                            or identity==2312 and self.petcare and self.petcare.needs_food_visit())
                    if self.progression_visit and not urgent:continue
                    if not critical and price>cash//4:continue
                    upgrade=self.gear.upgrade(own,identity,free) or getattr(self.gear,'offhand_upgrade',lambda *a:None)(own,identity,free)
                    if not critical and not upgrade:continue
                    if not critical:
                        change=self.gear.transition(own,identity,free)
                        # A ring or necklace cannot evict a coral required for spells.
                        if change and any(link in getattr(own,'required_coral_links',(5,6,7)) and self.gear.types.get(own.equipment.get(link,0))==29
                                and self.gear.types.get(identity)!=29 for link in own.equipment
                                if own.equipment.get(link)!=change[0].get(link)):
                            continue
                    kind=self.gear.types.get(identity);empty_accessory=False
                    if kind in (25,26):
                        empty_accessory=any(not own.equipment.get(link) for link in self.gear.gear[identity]['links'])
                    gain=upgrade[0] if upgrade else 1
                    priority=-1 if identity==2312 and self.petcare and self.petcare.needs_food_visit() else 0 if critical else 1 if empty_accessory else 2
                    if self.petcare and identity in PET_IDS and not self.petcare.fairy():priority=-1
                    job=own.values.get(4)
                    caster_blocked=(job in (5,13,14) and (not w.skills.get(99,{}).get('level') or self.gear.types.get(own.equipment.get(9))!=9)
                                    or self.urgent_coral())
                    if (caster_blocked or attack_blocked) and identity in combat_items:priority=-3
                    if identity in trip_items:priority=-2
                    # Do not let cheap generic ticket stock outrank the paid
                    # development goal that brought this actor to the shops.
                    # Native survival/coral and explicit journey supplies retain
                    # priority; an ordinary future return ticket is lower.
                    if identity==self.development.item():priority=min(priority,-1)
                    if identity==self.emergency_ticket and identity not in trip_items:priority=max(priority,1)
                    if (identity==2312 and self.petcare and getattr(self.petcare,'urgent_hunger',lambda:False)()
                            or healing and identity==healing[0] and
                            (own.values.get(1,0)<own.values.get(31,1)*.85 or getattr(policy,'mana_resting',False))):priority=-4
                    travel=approach+math.dist(arrival,shop['position'])
                    score=gain/max(1,price)/(1+travel/12000)
                    options.append(((priority,-score,travel,price,shop['key'],identity),
                        {'map':map_name,'shop':shop,'item':identity,'critical':critical,'reserved_travel_gold':2*fee,
                         'started':now,'price':price,'quantity':repeated.get(identity),'reason':'основное снабжение' if critical else 'заполняет слот украшения' if empty_accessory else 'улучшает экипировку'}))
        self.critical_items() # Remote shop scans must not overwrite current-map essentials.
        if not options:return None
        self.knowledge_plans+=1;return min(options,key=lambda row:row[0])[1]

    def supplier_on_current_land(self,policy,point,now):
        nav=getattr(policy,'nav',None);component=getattr(nav,'land_component',None)
        nearest=getattr(nav,'nearest',None)
        if not component or not nearest:return True
        own=component(policy.position(now))
        if not own:return False
        blocked=getattr(getattr(nav,'local',None),'blocked_cells',())
        blockers=tuple(sorted(blocked)) if isinstance(blocked,(dict,set,list,tuple)) else None
        key=(id(nav),self.world.map,own,tuple(point),blockers)
        cache=getattr(self,'supplier_land_cache',None)
        if cache is None:cache=self.supplier_land_cache={}
        if blockers is not None and key in cache:return cache[key]
        reachable=False
        for dx,dy in ((-150,0),(150,0),(0,-150),(0,150),(-100,-100),(100,-100),(-100,100),(100,100),(0,0)):
            goal=nearest((point[0]+dx,point[1]+dy),1)
            if goal and math.dist(goal,point)<=220 and component(goal)==own:
                reachable=True;break
        if blockers is not None:
            cache[key]=reachable
            while len(cache)>256:cache.pop(next(iter(cache)))
        return reachable

    def nearby_fairy_fruit(self,policy,now):
        fruit=getattr(self.petcare,'ripe_fruit',lambda:None)()
        if not fruit or self.petcare.count(fruit) or self.combat_supply_required():return None
        w=self.world
        if (not w.bag_ready or w.bag_disabled or (w.bag_capacity or 0)-len(w.bag)<2
                or now<self.next_shop or not 0<self.life.prices.get(fruit,0)<=w.own.values.get(8,0)-100):
            return None
        return fruit if self.nearby_supplier(policy,fruit,now) else None

    def nearby_maintenance(self,policy,now):
        """Nearby essential fairy food or a bounded paid development purchase."""
        w=self.world
        if (now<self.next_shop or not w.bag_ready or w.bag_disabled
                or (w.bag_capacity or 0)-len(w.bag)<2 or not w.own.values.get(4)
                or self.combat_supply_required()):return None
        # Refill a real fairy while already near her food seller. This must
        # never create a new long-distance town trip from a productive camp.
        if self.petcare and self.petcare.any_fairy():
            count=getattr(self.petcare,'food_stock_target',lambda:6)()-self.petcare.count(2312)
            price=self.life.prices.get(2312,0)
            if count>0 and 0<price<=self.spend_limit(2312) and self.nearby_supplier(policy,2312,now):
                return 2312,min(count,20,self.spend_limit(2312)//price)
        goal=self.development.item()
        if (goal and 0<self.life.prices.get(goal,0)<=self.spend_limit(goal)
                and self.nearby_supplier(policy,goal,now)):return goal,1
        if not self.optional_allowed(now) or now<self.next_maintenance:return None
        from skill_plan import SkillPlan
        books=SkillPlan(w,self.role,self.life).missing_books() if self.role else []
        if w.own.values.get(7,0)>0:
            for identity in books:
                if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity) and self.nearby_supplier(policy,identity,now):return identity,1
        if self.petcare and not self.petcare.fairy():
            identity=self.petcare.purchase_identity()
            if 0<self.life.prices.get(identity,0)<=self.spend_limit(identity) and self.nearby_supplier(policy,identity,now):return identity,1
        goal=self.equipment_goal()
        if goal and 0<self.life.prices.get(goal,0)<=self.spend_limit(goal) and self.nearby_supplier(policy,goal,now):
            return goal,1
        return None

    def nearby_supplier(self,policy,identity,now):
        origin=policy.position(now)
        component=policy.nav.land_component(origin)
        for shop in self.life.services['shops'].get(self.world.map,[]):
            if (identity in shop['offers'] and math.dist(origin,shop['position'])<=4500
                    and (not component or any(policy.nav.land_component((shop['position'][0]+dx,shop['position'][1]+dy))==component
                         for dx,dy in ((0,0),(-150,0),(150,0),(0,-150),(0,150))))):
                return True
        return False

    def nearby_xp_boost(self,policy,now):
        if not self.optional_allowed(now):return None
        from xp_boosters import STRIVE_AMPLIFIERS
        w=self.world
        if (not self.xp_boosters or now<self.next_shop or not w.bag_ready or w.bag_disabled
                or (w.bag_capacity or 0)-len(w.bag)<2 or self.combat_supply_required()
                or getattr(policy,'mandatory_work',lambda:False)() is True):
            return None
        for identity,_,_ in self.xp_boosters.purchase_goals(offers={i for shop in self.life.services['shops'].get(w.map,[]) for i in shop['offers']}):
            if (identity in STRIVE_AMPLIFIERS and self.nearby_supplier(policy,identity,now)
                    and self.life.prices[identity]<=self.spend_limit(identity)):
                return identity
        return None

    def on_map(self,now,was_dead=False):
        plan=self.supply_plan
        self.finish(now,0)
        if plan and not was_dead and plan['map']==self.world.map:
            self.supply_plan=plan;self.next_shop=now

    def count(self,identity):return sum(i.count for i in self.world.bag.values() if i.identity==identity)
    def observe(self,command,payload,now,send):
        if not self.context:return False
        npc,stage,deadline=self.context
        if command==802 and stage=='talk':
            r=Reader(payload);source,page=r.long(),r.byte();r.string_bytes();count=r.byte()
            if count>64:raise ProtocolError('Too many shop functions')
            labels=[r.string() for _ in range(count)]
            if source!=npc:return True
            desired=(self.target_shop or {}).get('menu_pages',{}).get(str(self.wanted[0]),1) if self.wanted else 1
            label=(self.target_shop or {}).get('menu_labels',{}).get(str(desired))
            accepted={label.casefold()} if label else ({'trade','торговля','купить'} if desired==1 else {'trade - part '+str(desired)})
            index=next((i for i,label in enumerate(labels) if label.casefold() in accepted),None)
            if index is None:self.finish(now,180);return True
            send(301,function_request(npc,page,index));self.context=npc,'shop',now+8
            return True
        if command==805 and stage=='shop':
            source,offers=trade_page(payload)
            if source!=npc:return True
            identity,count=self.wanted
            offer=next(((page,index) for model,page,index in offers if model==identity),None)
            price=self.life.prices.get(identity,0);cash=self.world.own.values.get(8,0)
            if price>0:count=min(count,max(0,self.spend_limit(identity)//price))
            reserve=0 if identity in (817,867,635) and price==1 else 100
            if offer and count>0 and price>0 and price*count<=max(0,cash-reserve) and price*count<=self.spend_limit(identity):
                send(308,buy_request(npc,*offer,count));self.requests+=1
                self.pending=identity,self.count(identity),cash,now+12
                self.context=npc,'confirmation',now+12
            else:self.finish(now,180)
            return True
        return command in (801,802,803,805,806,807,808)
    def supplier_key(self,shop):
        return shop.get('map',self.world.map),tuple(shop['position'])

    def finish(self,now,delay=120):
        failed=self.supply_plan['shop'] if self.supply_plan else self.target_shop
        if failed and delay>=180:
            self.failed_suppliers[self.supplier_key(failed)]=now+300
            if len(self.failed_suppliers)>128:self.failed_suppliers.pop(next(iter(self.failed_suppliers)))
        self.supply_plan=None
        self.missing_shop_npc_since=None
        self.trip_purchase=False
        self.visit_started=None;self.visit_deadline=0;self.visit_key=None
        self.approach_progress=None
        self.context=None;self.pending=None;self.target_shop=None;self.wanted=None;self.next_shop=now+delay

    def expire_visit(self,now,transition_busy=False):
        # This runs before obstacle recovery too. Repeated recovery must not
        # prevent an overdue shopping approach from ever reaching its deadline.
        if self.context or self.pending or transition_busy:return False
        overdue_plan=bool(self.supply_plan and now-self.supply_plan['started']>300)
        overdue_approach=self.visit_started is not None and now>=self.visit_deadline
        stalled=False
        if self.visit_started is not None or self.supply_plan:
            key=(self.world.map,self.visit_key,self.supply_plan['started'] if self.supply_plan else None)
            point=self.world.own.position;old=self.approach_progress
            if old is None or old[0]!=key:old=(key,point,now)
            elif math.dist(point,old[1])>=100:old=(key,point,now)
            self.approach_progress=old;stalled=now-old[2]>=35
        if not (overdue_plan or overdue_approach or stalled):return False
        self.approach_timeouts+=1;self.finish(now,180)
        self.reason='Срок визита истёк; продолжает охоту до следующей попытки'
        return True
    def tick(self,now,policy,safe,dialogue_busy=False,medical=False):
        if self.next_break is None:self.next_break=now+600
        w=self.world
        if self.pending:
            identity,before,cash,deadline=self.pending
            if self.count(identity)>before and w.own.values.get(8,cash)<cash:
                if self.optional_purchase:self.service_budget.complete()
                if self.local_maintenance and identity==self.local_maintenance[0]:self.next_maintenance=now+120
                from xp_boosters import STRIVE_AMPLIFIERS
                purchases=getattr(self.xp_boosters,'purchased_items',None)
                if purchases is not None and identity in STRIVE_AMPLIFIERS:
                    purchases[identity]=purchases.get(identity,0)+self.count(identity)-before
                essential=self.progression_visit or identity in getattr(self,'combat_items',()) or (self.petcare and identity==2312)
                self.confirmed+=1;self.finish(now,2 if essential else 60)
            elif now>deadline:
                self.last_purchase_failure={'stage':'confirmation','item':identity,'bag_before':before,'bag_after':self.count(identity),'gold_before':cash,'gold_after':w.own.values.get(8),'time':now}
                self.timeouts+=1;self.finish(now,300)
            return True
        if self.context:
            if now>self.context[2]:
                self.last_purchase_failure={'stage':self.context[1],'item':self.wanted[0] if self.wanted else None,'time':now}
                self.timeouts+=1;self.finish(now,300)
            return True
        if not safe or dialogue_busy:return False
        optional_allowed=self.optional_allowed(now)
        self.hunting_debt=not optional_allowed
        activity=getattr(policy,'activity',None)
        self.progression_visit=bool(activity and activity.hunting(now) is True)
        self.local_maintenance=self.nearby_maintenance(policy,now) if not medical else None
        self.local_fruit_item=self.nearby_fairy_fruit(policy,now) if not medical else None
        self.local_boost_item=self.nearby_xp_boost(policy,now) if not medical else None
        planned=self.supply_plan['item'] if self.supply_plan else self.wanted[0] if self.wanted else None
        if not optional_allowed and planned is not None and not self.required_purchase(planned):
            self.finish(now,0)
        food_needed=bool(self.petcare and not self.combat_supply_required() and self.petcare.needs_food_visit())
        trip_items={i for i,_,_ in self.hunt_travel.purchase_goals()} if self.hunt_travel else set()
        if self.progression_visit or self.trip_purchase:
            # Revalidate walking goals after a trip ends. Native menus and
            # payments in flight have already been handled above.
            self.critical_items()
            required=self.combat_items|trip_items|{self.emergency_ticket,1847}
            required.add(self.development.item())
            required.add(self.crusader_sword_goal())
            if self.local_maintenance:required.add(self.local_maintenance[0])
            healing=self.healing_supply_goal()
            if healing:required.add(healing[0])
            if food_needed:required.add(2312)
            if self.local_fruit_item:required.add(self.local_fruit_item)
            if self.local_boost_item:required.add(self.local_boost_item)
            planned=self.supply_plan['item'] if self.supply_plan else self.wanted[0] if self.wanted else None
            if planned is not None and planned not in required:self.finish(now,0)
        if food_needed and not self.food_visit_requested:
            self.next_shop=min(self.next_shop,now);self.next_supply_check=min(self.next_supply_check,now)
            if self.rest_until:self.end_rest(now)
            if self.wanted and self.wanted[0]!=2312:
                self.wanted=self.target_shop=self.supply_plan=None
        self.food_visit_requested=food_needed
        business=bool(getattr(policy,'economy',None) and policy.economy.business(w,now) is True)
        if (business or self.progression_visit) and self.rest_until:self.end_rest(now)
        if self.rest_until and not medical and not business:
            if self.rest_directory and not self.rest_directory.acquire(self.owner,now):self.end_rest(now);return False
            if now>=self.rest_until:self.end_rest(now);return False
            self.reason='идёт на короткую прогулку по городу'
            if math.dist(policy.position(now),self.home)>1800:
                goal=policy.nav.nearest(self.home,6)
                if not goal or not policy.move_to(goal,now):self.end_rest(now);return False
                return True
            if self.rest_arrived is None:self.rest_arrived=now;self.rest_until=now+self.rng.uniform(40,100);self.breaks+=1
            if now<self.rest_pause_until:
                self.reason='короткая остановка во время прогулки';return True
            if self.rest_goal and math.dist(policy.position(now),self.rest_goal)<200:
                self.walk_stops+=1;self.rest_goal=None;self.rest_pause_until=now+self.rng.uniform(3,8);return True
            if not self.rest_goal:self.rest_goal=self.choose_walk_stop(now,policy)
            if self.rest_goal and policy.move_to(self.rest_goal,now):return True
            self.end_rest(now);return False
        if self.rest_due and not medical and not business and not self.progression_visit and now>=self.next_break:
            if self.rest_directory and not self.rest_directory.acquire(self.owner,now):return False
            self.rest_until=now+180;return True
        goals=tuple((i,n) for i,n,_ in self.hunt_travel.purchase_goals()) if self.hunt_travel and self.hunt_travel.plan else ()
        if goals and goals!=getattr(self,'ticket_goal_signature',None):
            # A new required trip is not a continuation of an optional-shop
            # cooldown. Repeated failures for the same goal retain backoff.
            self.next_shop=min(self.next_shop,now);self.next_supply_check=min(self.next_supply_check,now)
        self.ticket_goal_signature=goals
        if now<self.next_shop:return False
        committed=self.supply_plan['shop'] if self.supply_plan else self.target_shop
        if (self.hunt_local_only and committed and
                (self.supply_plan and self.supply_plan['map']!=w.map
                 or math.dist(policy.position(now),committed['position'])>4500)):
            self.finish(now,0);return False
        if self.supply_plan and now-self.supply_plan['started']>300:self.finish(now,180);return False
        if not self.supply_plan and not self.wanted and not medical and not (self.local_fruit_item or self.local_boost_item):
            self.supply_plan=self.plan_supplies(now,policy)
        if self.supply_plan:
            plan=self.supply_plan
            if plan['map']!=w.map:
                travel=getattr(policy,'travel',None)
                self.reason='ищет покупку в другом городе: '+plan['shop']['name']
                if travel and travel.tick(now,policy,safe,dialogue_busy):return True
                return False # No fare/route: keep productive hunting.
            quantity=next((n for i,n,_ in self.petcare.purchase_goals() if i==plan['item']),1) if self.petcare else 1
            quantity=plan.get('quantity') or quantity
            self.wanted=(plan['item'],quantity);self.target_shop=plan['shop']
        if not self.wanted:
            # Healthy beginners must first earn something, not all shop on login.
            hp=w.own.values.get(1,0);maximum=max(1,w.own.values.get(31,1))
            earned=(self.work_kills>=2 or self.work_quests>0 or w.own.values.get(0,1)>=4)
            if not earned and hp>=maximum*.85:return False
            self.wanted=self.choose_want()
            if not self.wanted:self.next_shop=now+120;return False
            shops=[s for s in self.life.services['shops'].get(w.map,[]) if self.wanted[0] in s['offers']
                   and self.failed_suppliers.get(self.supplier_key(s),0)<=now
                   and (not self.hunt_local_only or math.dist(policy.position(now),s['position'])<=4500)
                   and self.supplier_on_current_land(policy,s['position'],now)]
            if not shops:self.finish(now,300);return False
            self.target_shop=min(shops,key=lambda s:math.dist(policy.position(now),s['position']))
        self.trip_purchase=self.wanted[0] in trip_items
        self.optional_purchase=not self.required_purchase(self.wanted[0])
        if self.optional_purchase:
            if not self.optional_allowed(now):
                self.finish(now,0);return False
            self.service_budget.begin(now,w.own)
        point=self.target_shop['position']
        key=(w.map,self.wanted[0],tuple(point))
        if self.visit_key!=key:
            self.visit_key=key
            self.visit_started=now
            permitted=120
            if self.wanted[0] in (self.local_fruit_item,self.local_boost_item):permitted=30
            if self.wanted[0] in getattr(self,'combat_items',()) and self.combat_supply_required():
                speed=max(100,w.own.values.get(44,480))
                permitted=max(120,min(420,30+2*math.dist(policy.position(now),point)/speed))
            self.visit_deadline=now+permitted
        elif now>=self.visit_deadline:
            self.approach_timeouts+=1;self.finish(now,180)
            self.reason='Не дошёл до продавца в срок; откладывает визит и продолжает охоту'
            return False
        self.reason='покупки у городского торговца'
        returner=getattr(policy,'stuck_return',None)
        # Do not consume a reserved return ticket en route to the ticket shop.
        if self.trip_purchase:returner=None
        city_center=self.life.services.get('city_centres',{}).get(w.map,self.home)
        if (returner and math.dist(policy.position(now),point)>8000 and math.dist(point,city_center)<5000
                and returner.tick(now,policy,destination=w.map) is True):
            self.reason=returner.reason;return True
        npc=npc_near(w,point)
        if not npc and math.dist(w.own.position,point)<=220:
            if self.missing_shop_npc_since is None:self.missing_shop_npc_since=now
            if now-self.missing_shop_npc_since>=8:
                self.finish(now,300)
                self.reason='Торговец не появился у проверенной точки; откладывает этот магазин и продолжает охоту'
                return False
            self.reason='у точки магазина; ждёт появления НПС от сервера'
            return True
        self.missing_shop_npc_since=None
        if npc and math.dist(policy.position(now),npc.position)<=220:
            policy.send(301,talk_request(npc.identity));self.context=npc.identity,'talk',now+8;return True
        centre=npc.position if npc else point
        goals=[]
        for dx,dy in ((-150,0),(150,0),(0,-150),(0,150),(-100,-100),(100,-100),(-100,100),(100,100),(0,0)):
            goal=policy.nav.nearest((centre[0]+dx,centre[1]+dy),1)
            if goal and math.dist(goal,centre)<=220 and goal not in goals:goals.append(goal)
        # Stable different approaches within the same short interaction ring.
        # Every candidate still goes through native pathfinding and range checks.
        preferred=self.world.own_id%max(1,len(goals))
        order={goal:(index-preferred)%max(1,len(goals)) for index,goal in enumerate(goals)}
        goals.sort(key=lambda goal:(int(math.dist(policy.position(now),goal)//600),order[goal]))
        for goal in goals:
            if policy.move_to(goal,now):return True
        self.finish(now,300);return False
    def summary(self):return {'equipment_goal_scans':self.equipment_goal_scans,'equipment_goal_cache_hits':self.equipment_goal_cache_hits,'service_budget':self.service_budget.summary(),'development_funding':self.development.summary(),'wanted_item':self.wanted[0] if self.wanted else None,'visit_stage':self.context[1] if self.context else 'approach' if self.wanted else None,'approach_timeouts':self.approach_timeouts,'urgent_coral_supply':self.urgent_coral(),'last_purchase_failure':self.last_purchase_failure,'knowledge_purchase_plans':self.knowledge_plans,'shopping_destination':self.supply_plan['map'] if self.supply_plan else None,'planned_item':self.supply_plan['item'] if self.supply_plan else None,'shopping_goal':self.supply_plan['reason'] if self.supply_plan else None,'purchase_requests':self.requests,'confirmed_purchases':self.confirmed,'timeouts':self.timeouts,'city_breaks':self.breaks,'city_walk_stops':self.walk_stops,'state':self.reason,'rest_due_after_tasks':self.rest_due,'kills_since_break':self.work_kills,'quests_since_break':self.work_quests,'bench_sitting_implemented':False}

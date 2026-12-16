"""One paid-in-gems step at OwnerForge, with bag and worn-item recovery."""
import dataclasses
import hashlib
import math
import struct
from pathlib import Path
from classic_wire import Reader
from forge_inventory import ForgeInventory,token
from mechanics import forge_parts
from weapon_recovery import fingerprint
from adventure import talk_request
from town import function_request
from owner_shops import npc_near


class StepForge:
    def __init__(self,craft,path=None):
        self.craft=craft;self.world=craft.world
        self.inventory=ForgeInventory(self.world,path)
        self.stage='restore' if self.inventory.busy else None
        self.plan=None;self.deadline=0;self.retry=0;self.reason=''
        self.confirmed=self.transferred=self.failed=0;self.demands={}
        self.visit_until=0;self.moves_started=0;self.required_levels={};self.reserve_units={};self.delivery_waits=0;self.response=None

    @property
    def enabled(self):
        overlay=self.craft.life.owner_shops or {}
        return bool(overlay.get('gem_rules92',{}).get('all_wearables') and
                    any(n['script_function']=='OwnerForge' for n in overlay.get('npcs',[])))

    @property
    def busy(self):return self.stage is not None or self.inventory.busy

    def choices(self,item):
        c=self.craft;g=c.gear.effective(item.identity,item) or {};kind=g.get('kind')
        if g.get('links')==[2] or kind in (11,22,27):return (862,866,865)
        job=self.world.own.values.get(4)
        if kind in (1,2,3,4,7,9):
            return (1012,862,866) if job in (4,5,13,14,16) else (861,864,860) if job in (2,12) else (863,864,860)
        # Survivability on accessories when the current build has suffered losses.
        loss=getattr(self.craft,'recent_loss',False)
        return (862,866,865) if loss else (1012,862,866) if job in (4,5,13,14,16) else (861,860,862) if job in (2,12) else (863,860,862)

    def propose(self):
        c=self.craft;w=self.world;self.demands={};self.required_levels={};self.reserve_units={}
        worn=c.worn()
        # Transfer before ordinary equipment can sell or replace the forged source.
        for link,old in worn:
            if forge_parts(old.parameters[0])['total_level']<=0:continue
            meta=c.gear.effective(old.identity,old)
            if meta['links']==[2] and any(s['stone_type'] not in (0,11,14,15) for s in forge_parts(old.parameters[0])['slots']):continue
            for slot,new in w.bag.items():
                if (not new.valid or new.parameters[0]
                        or not c.gear.compatible(w.own,new.identity,new)):continue
                m=c.gear.effective(new.identity,new)
                if not m or (m['kind']!=meta['kind'] and {m['kind'],meta['kind']}!={22,27}) or m['links']!=meta['links'] or m['level']<=meta['level']:continue
                projected=dataclasses.replace(new,parameters=(old.parameters[0],new.parameters[1]))
                # Compare the resulting native loadout, not just the un-forged purchase.
                if not c.gear.upgrade(w.own,new.identity,10,projected):continue
                return {'kind':'transfer','link':link,'item':old,'new_slot':slot,'new':new,
                        'source_item':old,'expected':old.parameters[0]}
        # The normal equipment controller may already have put the new item on.
        for link,current in worn:
            if current.parameters[0]:continue
            meta=c.gear.effective(current.identity,current)
            for slot,old in w.bag.items():
                if not old.valid or forge_parts(old.parameters[0])['total_level']<=0:continue
                source=c.gear.effective(old.identity,old)
                if meta['links']==[2] and any(s['stone_type'] not in (0,11,14,15) for s in forge_parts(old.parameters[0])['slots']):continue
                if not source or (source['kind']!=meta['kind'] and {source['kind'],meta['kind']}!={22,27}) or source['links']!=meta['links'] or source['level']>=meta['level']:continue
                projected=dataclasses.replace(current,parameters=(old.parameters[0],current.parameters[1]))
                if not c.gear.upgrade(w.own,current.identity,10,projected):continue
                return {'kind':'transfer','link':link,'item':current,'source_item':old,
                        'new_slot':None,'new':current,'expected':old.parameters[0]}
        plans=[];missing=[]
        for link,item in worn:
            state=forge_parts(item.parameters[0]);choices=self.choices(item)
            for socket,stone in enumerate(state['slots']):
                if stone['level']>=9:continue
                base=next((i for i in choices if c.knowledge.stone_items.get(i,{}).get('stone_type')==stone['stone_type']),None)
                if stone['stone_type'] and base is None:continue # Never overwrite another gem.
                base=base or choices[socket%len(choices)]
                if base not in c.knowledge.stone_items:continue
                required=max(1,stone['level']);cost=2**(required-1)
                matching=[(s,i) for s,i in w.bag.items() if i.identity==base and i.valid and i.max_energy==1]
                exact=[(s,i) for s,i in w.bag.items() if i.identity==base and i.valid and i.max_energy==required]
                if exact:
                    gem_slot,gem=exact[0];payment=1;raw=False
                elif (cost<=2 and len(matching)>=cost and all(i.count==1 and i.max_energy==1 for i in w.bag.values() if i.identity==base)):
                    gem_slot,gem=matching[0];payment=cost;raw=True
                else:
                    missing.append((stone['level'],0 if link==2 else 1,link,socket,base,required,cost,max(0,cost-sum(i.count for _,i in matching))))
                    continue
                types=[s['stone_type'] for s in state['slots']];ranks=[s['level'] for s in state['slots']]
                types[socket]=c.knowledge.stone_items[base]['stone_type'];ranks[socket]+=1
                expected=max(state['sockets'],socket+1)*1000000000+sum(t*10**p+r*10**(p-1) for t,r,p in zip(types,ranks,(7,4,1)))
                plans.append((stone['level'],0 if link==2 else 1,link,
                    {'kind':'insert','link':link,'item':item,'gem_slot':gem_slot,'gem':gem,
                     'base':base,'socket':socket,'payment':payment,'raw':raw,'expected':expected,
                     'materials':[i for _,i in matching[:cost]] if raw else [gem]}))
        if plans:
            plan=min(plans,key=lambda row:row[:3])[-1]
            self.reserve_units={plan['base']:2**max(0,plan['gem'].max_energy-1)*plan['payment']}
            return plan
        if missing:
            _,_,_,_,base,rank,cost,deficit=min(missing)
            self.demands={base:deficit};self.required_levels={base:rank};self.reserve_units={base:cost}
        return None

    def fail(self,now,reason):
        self.failed+=1;self.reason=reason;self.stage='restore';self.retry=now+180
        if self.inventory.data:self.inventory.data['restoring']=True;self.inventory.save()
        else:self.stage=None

    def observe(self,command,payload,now):
        if command!=802 or self.stage not in ('menu','socket_menu','confirm'):return False
        r=Reader(payload);npc,page=r.long(),r.byte();r.string_bytes();n=r.byte()
        if n>64:return False
        labels=[r.string() for _ in range(n)]
        if npc!=self.npc:return False
        wanted=('Перенести ВСЕ самоцветы и гнёзда' if self.plan['kind']=='transfer'
                else 'Одинаковые гемы: выбрать гнездо 1/2/3') if self.stage=='menu' else (
                'Гнездо '+str(self.plan['socket']+1)+': гем из ячейки 3' if self.stage=='socket_menu' else 'Подтвердить')
        if wanted not in labels:self.fail(now,'У обычного кузнеца нет проверенного пункта операции');return True
        if self.stage=='confirm':
            self.inventory.data['server_op']=self.serial_plan();self.inventory.save()
        receipt=self.craft.send(301,function_request(npc,page,labels.index(wanted)))
        from hunt_travel import HuntTravel
        self.response=HuntTravel.response_window(self,now,20,receipt=receipt)
        self.stage=('confirm' if self.plan['kind']=='transfer' else 'socket_menu') if self.stage=='menu' else 'confirm' if self.stage=='socket_menu' else 'result'
        self.deadline=now+20;return True

    def serial_plan(self):
        p=self.plan
        return {'kind':p['kind'],'expected':p['expected'],'old':list(p.get('source_item',p['item']).parameters),
                'base':p.get('base'),'payment':p.get('payment',0),
                'before_count':sum(i.count for slot,i in self.world.bag.items() if slot in (2,3) and i.identity==p.get('base')),
                'source_id':p.get('source_item',p['item']).identity,
                'source_fusion':p.get('source_item',p['item']).parameters[1],
                'target_fusion':p['new'].parameters[1] if p['kind']=='transfer' else p['item'].parameters[1],
                'new_id':p['new'].identity if p['kind']=='transfer' else p['item'].identity}

    def verified_result(self,op):
        w=self.world
        target=w.bag.get(1 if op['kind']=='transfer' else 0)
        if (not target or target.identity!=op['new_id'] or target.parameters[0]!=op['expected']
                or target.parameters[1]!=op['target_fusion']):return False
        if op['kind']=='transfer':
            source=w.bag.get(0)
            return bool(source and source.identity==op['source_id'] and source.parameters==(0,op['source_fusion']))
        return sum(i.count for slot,i in w.bag.items() if slot in (2,3) and i.identity==op['base'])==op['before_count']-op['payment']

    def accept_result(self,op):
        lease=self.inventory;w=self.world
        for slot in (0,1,2,3):lease.moved_item_changed(slot)
        worn=lease.data.get('worn')
        if worn:
            target=w.bag[1 if op['kind']=='transfer' else 0]
            worn.update(id=target.identity,token=token(target))
        lease.data.pop('server_op',None);lease.save()
        self.confirmed+=1;self.transferred+=int(op['kind']=='transfer')

    def response_expired(self,now,policy):
        from hunt_travel import HuntTravel
        return HuntTravel.response_expired(self,self.response,now,policy) if self.response else now>=self.deadline

    def tick(self,now,policy,safe=True,dialogue_busy=False):
        w=self.world;lease=self.inventory
        if self.stage=='restore':
            if lease.data and lease.data.get('server_op'):
                op=lease.data['server_op']
                if self.verified_result(op):self.accept_result(op)
                else:
                    lease.data.pop('server_op',None);lease.save()
            if lease.restore(now,policy):
                if lease.error:
                    self.reason='Сверяет серверную сумку для возврата феи: '+lease.error
                    if not hasattr(self,'restore_blocked_at'):self.restore_blocked_at=now
                    escape=getattr(policy,'escape_plan',None)
                    directory=getattr(escape,'directory',None)
                    if (directory and now-self.restore_blocked_at>=30
                            and directory.claim(self.craft.name,w.map,w.own.position,now)):
                        from escape_plan import RecoveryResync
                        lease.save()
                        raise RecoveryResync('Неоднозначная сумка ковки: повторный вход с сохранённым журналом возврата феи')
                return True
            worn=lease.data.get('worn') if lease.data else None
            if worn and w.own.equipment.get(worn['link'])!=worn['id']:
                candidate=next((s for s,i in w.bag.items() if i.identity==worn['id'] and token(i)==worn['token']),None)
                if now<getattr(self,'equip_wait_until',0):return True
                attempts=getattr(self,'equip_attempts',0)
                if attempts>=3 or candidate is None:
                    # All bag moves have been restored, including fairy slot1.
                    # Hand a still-owned unequipped item to normal Equipment recovery.
                    self.failed+=1;self.retry=now+180;lease.close();self.stage=None;self.plan=None
                    self.reason='Фея возвращена; штатный подбор экипировки повторит надевание'
                    return False
                if not getattr(policy,'pending_action',None):
                    from hunter import action_header
                    policy.emit(action_header(w.own_id,policy.sequence,11)+struct.pack('>hh',candidate,-1))
                    self.equip_attempts=attempts+1;self.equip_wait_until=now+20
                    self.reason='Возвращает снаряжение после ковки; фея уже на исходном месте';return True
                self.reason='Проверяет подтверждение возврата снаряжения';return True
            lease.close();self.stage=None;self.plan=None;self.visit_until=0;self.retry=max(self.retry,now+180);return False
        if self.stage and not lease.settle(now,policy):return True
        if self.stage and lease.data and lease.data.get('restoring'):
            self.stage='restore';return True
        if self.stage=='result':
            op=lease.data['server_op']
            if self.verified_result(op):
                self.accept_result(op);self.retry=now+180
                self.stage='restore';self.reason='Шаг ковки подтверждён сумкой; возвращает фею и вещи';return True
            if self.response_expired(now,policy):self.fail(now,'Нет подтверждённого результата; возврат вещей без повторной оплаты')
            return True
        if self.stage in ('menu','socket_menu','confirm'):
            if self.response_expired(now,policy):self.fail(now,'Обычный кузнец не ответил вовремя; возвращает вещи')
            return True
        if self.stage=='unfix':
            p=self.plan;slot=p['unfix_slot'];item=w.bag.get(slot)
            if item and fingerprint(item)==fingerprint(p['item']) and not w.own.equipment.get(p['link']):
                if p.get('source_item') is p['item']:p['source_item']=item
                if p.get('new') is p['item']:p['new']=item
                p['item']=item
                lease.data['worn']={'link':p['link'],'id':item.identity,'token':token(item)};lease.save()
                p['source_slot']=slot;self.stage='clear'
            elif self.response_expired(now,policy):self.fail(now,'Снятие вещи не подтверждено')
            return True
        if self.stage=='clear':
            if lease.empty_top(now,policy):return True
            if any(s in w.bag for s in range(4)):self.fail(now,'Недостаточно места для безопасных ячеек ковки');return True
            self.stage='place'
        if self.stage=='place':
            p=self.plan
            # Find by full fingerprint after clearing the original bag cells.
            entries=[(p.get('source_item',p['item']),0)]
            if p['kind']=='transfer':entries.append((p['new'],1))
            else:
                entries.extend((i,2+n) for n,i in enumerate(p['materials']))
            for expected,slot in entries:
                if token(w.bag.get(slot))==token(expected):continue
                source=next((s for s,i in w.bag.items() if s not in range(4) and token(i)==token(expected)),None)
                if source is None or slot in w.bag:self.fail(now,'Предметы изменились при подготовке ковки');return True
                lease.move(source,slot,now,policy);return True
            receipt=self.craft.send(301,talk_request(self.npc));self.stage='menu';self.deadline=now+20
            from hunt_travel import HuntTravel
            self.response=HuntTravel.response_window(self,now,20,receipt=receipt)
            self.reason='Обычный кузнец: один шаг ковки или перенос';return True
        if self.stage:return True
        if not self.enabled or now<self.retry or not safe or dialogue_busy or not w.bag_ready or w.bag_disabled:return False
        if w.map!='garner' or (w.bag_capacity or 0)-len(w.bag)<6:return False
        shop=next(n for n in self.craft.life.owner_shops['npcs'] if n['script_function']=='OwnerForge')
        self.plan=self.propose()
        if not self.plan:return False
        npc=npc_near(w,shop['position']);point=npc.position if npc else shop['position']
        if not self.visit_until:self.visit_until=now+90
        if now>=self.visit_until:self.retry=now+180;self.visit_until=0;return False
        admit=getattr(policy,'allow_visit',None)
        if admit and admit(point,now,False) is False:
            self.retry=now+15;self.visit_until=0;self.reason='Кузнец занят; продолжает охоту до следующей попытки'
            return False
        if not npc or math.dist(policy.position(now),point)>220:
            offsets=((-150,0),(150,0),(0,-150),(0,150),(-100,-100),(100,-100),(-100,100),(100,100))
            index=int.from_bytes(hashlib.sha256(self.craft.name.encode()).digest()[:2],'big')%len(offsets)
            self.reason='Идёт к обычному кузнецу для одного улучшения'
            for n in range(len(offsets)):
                dx,dy=offsets[(index+n)%len(offsets)]
                goal=policy.nav.nearest((point[0]+dx,point[1]+dy),1)
                if goal and math.dist(goal,point)<=220 and policy.move_to(goal,now):return True
            return False
        self.npc=npc.identity;lease.begin();self.equip_attempts=0;self.equip_wait_until=0
        p=self.plan;slot=next(s for s in range(4,w.bag_capacity) if s not in w.bag)
        p['unfix_slot']=slot
        lease.data['worn']={'link':p['link'],'id':p['item'].identity,'token':token(p['item'])};lease.save()
        from crafting import unfix
        from hunt_travel import HuntTravel
        self.response=HuntTravel.response_window(self,now,20,policy=policy,sequence=policy.sequence)
        policy.emit(unfix(w.own_id,policy.sequence,p['link'],slot));self.stage='unfix';self.deadline=now+20
        return True

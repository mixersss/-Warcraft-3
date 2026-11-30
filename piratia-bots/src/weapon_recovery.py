"""Recover a working primary sword using owned items and native confirmations."""
import struct


def fingerprint(item):
    get=item.get if isinstance(item,dict) else lambda k,d=None:getattr(item,k,d)
    return (get('identity'),tuple(get('parameters',())),get('forge',0),
            tuple(tuple(p) for p in get('instance_attributes',())),get('max_endurance',0))


class WeaponRecovery:
    def __init__(self,world,catalog):
        self.world,self.catalog=world,catalog
        self.op=None;self.next_try=0;self.reason=''
        self.requests=self.confirmed=self.timeouts=0

    @property
    def busy(self):return self.op is not None

    def end(self,now,reason,failed=False):
        self.op=None;self.reason=reason;self.next_try=now+(60 if failed else 1)

    def usable(self,detail,identity):
        return (detail.get('identity')==identity and detail.get('valid') is True
                and detail.get('endurance',0)>50)

    def candidate(self):
        w=self.world;own=w.own
        if not own or own.values.get(4) not in (1,8,9):return None
        primary=own.equipment.get(9,0);left=own.equipment.get(6,0)
        detail=own.equipment_details.get(6,{})
        if not left or left==9999 or self.catalog.types.get(left)!=1 or not self.usable(detail,left):return None
        meta=self.catalog.effective(left,detail)
        if (not meta or not meta['links'] or meta['links'][0]!=9 or {6,9}<=set(meta.get('requires_links',()))
                or not self.catalog.compatible(own,left,detail)):return None
        broken=own.equipment_details.get(9,{})
        if primary:
            if (primary==9999 or self.catalog.types.get(primary)!=1
                    or broken.get('identity')!=primary or self.usable(broken,primary)):return None
            if broken.get('valid') is not False and broken.get('endurance',0)>50:return None
        return primary,broken,left,detail

    def emit(self,policy,body):
        policy.emit(body);self.requests+=1

    def tick(self,now,policy):
        w=self.world;own=w.own
        if not own or not own.alive:
            if self.op:self.end(now,'перекладка отменена после смерти',True)
            return False
        if policy.transaction_busy():return False
        if not w.bag_ready or w.bag_disabled:
            if self.op and now>=self.op['deadline']:
                self.timeouts+=1;self.end(now,'нет подтверждённого рюкзака для перекладки',True)
            return self.busy
        from crafting import unfix
        from hunter import action_header
        if self.op:
            op=self.op
            if now>=op['deadline']:
                self.timeouts+=1;self.end(now,'сервер не подтвердил перекладку меча; вещи сохранены',True)
                return False
            if getattr(policy,'pending_action',None):
                policy.flush_action(now)
                return True
            if op['stage']=='primary':
                item=w.bag.get(op['broken_slot'])
                if own.equipment.get(9):return True
                if not item or fingerprint(item)!=op['broken']:return True
                current=own.equipment_details.get(6,{})
                if (not self.usable(current,op['good_id']) or fingerprint(current)!=op['good']
                        or op['good_slot'] in w.bag):
                    self.end(now,'вещи изменились до снятия исправного меча',True);return False
                self.emit(policy,unfix(own.identity,policy.sequence,6,op['good_slot']))
                op['stage']='left';op['deadline']=now+20
            elif op['stage']=='left':
                item=w.bag.get(op['good_slot'])
                if own.equipment.get(6) or not item or fingerprint(item)!=op['good']:return True
                if own.equipment.get(9) or not item.valid or item.endurance<=50:
                    self.end(now,'основная рука или исправный меч изменились',True);return False
                self.emit(policy,action_header(own.identity,policy.sequence,11)+struct.pack('>hh',op['good_slot'],-1))
                op['stage']='equip';op['deadline']=now+20
            else:
                current=own.equipment_details.get(9,{})
                if (own.equipment.get(9)==op['good_id'] and self.usable(current,op['good_id'])
                        and fingerprint(current)==op['good'] and op['good_slot'] not in w.bag
                        and w.default_skill):
                    self.confirmed+=1;self.end(now,'исправный меч в основной руке и обычная атака подтверждены')
            return True
        if (now<self.next_try or w.default_skill or own.values.get(1,0)<=own.values.get(31,1)*.55
                or getattr(policy,'pending_action',None)):return False
        candidate=self.candidate()
        if not candidate:return False
        primary,broken,left,detail=candidate
        empty=[slot for slot in range(w.bag_capacity or 0) if slot not in w.bag]
        if len(empty)<(2 if primary else 1):
            self.reason='нужно свободное место для безопасной перекладки мечей';return False
        policy.drop_target();policy.clear_zone()
        self.op={'stage':'primary' if primary else 'left','broken':fingerprint(broken) if primary else None,
                 'broken_slot':empty[0] if primary else None,'good_slot':empty[1] if primary else empty[0],
                 'good':fingerprint(detail),'good_id':left,'deadline':now+20}
        self.reason='перекладывает исправный меч в основную руку; сломанный сохраняет'
        self.emit(policy,unfix(own.identity,policy.sequence,9 if primary else 6,empty[0]))
        return True

    def summary(self):
        return {'stage':self.op['stage'] if self.op else None,'state':self.reason,
                'requests':self.requests,'confirmed':self.confirmed,'timeouts':self.timeouts}

"""Durable, confirmed bag moves for the public step forge. Never drop items."""
import json
import struct
from pathlib import Path
from weapon_recovery import fingerprint
from diagnostic_io import write_snapshot


def token(item):
    if item is None:return None
    # JSON-normalized, includes native forge and instance stats, not just item ID.
    return json.loads(json.dumps((fingerprint(item),item.count,item.max_energy)))


class ForgeInventory:
    def __init__(self,world,path=None):
        self.world=world;self.path=Path(path) if path else None
        self.data=None;self.pending=None;self.error='';self.moves=0;self.delivery_waits=0;self.delivery_window=None
        if self.path and self.path.exists():
            value=json.loads(self.path.read_text())
            if value.get('version')!=1:raise ValueError('Unsupported forge inventory journal')
            if value.get('done'):return
            self.data=value;self.pending=value.get('pending')
            # Never repeat a server confirmation after reconnect. Restore first.
            self.data['restoring']=True

    @property
    def busy(self):return self.data is not None

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            if not write_snapshot(self.path,self.data or {'version':1,'done':True}):
                raise OSError('Cannot persist forge inventory recovery journal')

    def begin(self):
        if self.data and self.data.get('done'):self.data=None
        if self.data:return False
        self.data={'version':1,'moves':[],'pending':None,'restoring':False,'worn':None}
        self.save();return True

    def move(self,source,destination,now,policy,restoring=False):
        w=self.world
        if self.pending or source==destination or destination in w.bag or source not in w.bag:return False
        p={'source':source,'destination':destination,'token':token(w.bag[source]),'restore':restoring,
           'deadline':now+25,'sequence':policy.sequence}
        self.pending=p;self.data['pending']=p;self.save()
        from hunter import action_header
        from hunt_travel import HuntTravel
        self.delivery_window=HuntTravel.response_window(self,now,25,policy=policy,sequence=policy.sequence)
        policy.emit(action_header(w.own_id,policy.sequence,12)+struct.pack('>hhh',source,0,destination))
        self.moves+=1;return True

    def settle(self,now,policy):
        p=self.pending
        if not p:return True
        w=self.world
        # Observe before any timeout. Old replies are not a reason to repeat a move.
        if token(w.bag.get(p['destination']))==p['token'] and p['source'] not in w.bag:
            if p['restore']:self.data['moves'].pop()
            else:self.data['moves'].append({k:p[k] for k in ('source','destination','token')})
            self.pending=None;self.data['pending']=None;self.save();return True
        from hunt_travel import HuntTravel
        expired=(HuntTravel.response_expired(self,self.delivery_window,now,policy) if self.delivery_window else now>=p['deadline'])
        if not expired:return False
        # A failed move which demonstrably left the bag unchanged can be abandoned.
        if token(w.bag.get(p['source']))==p['token'] and p['destination'] not in w.bag:
            queued=getattr(policy,'pending_action',None)
            if queued and int.from_bytes(queued[0][4:8],'big')==p['sequence']:policy.pending_action=None
            self.pending=None;self.data['pending']=None;self.data['restoring']=True;self.save();return True
        self.error='Нет однозначного подтверждения перемещения; сверяет журнал с серверной сумкой'
        self.data['restoring']=True;self.save();return False

    def moved_item_changed(self,slot):
        """Only call after verified native forge/consumption results."""
        current=token(self.world.bag.get(slot))
        destination=slot
        for row in reversed(self.data['moves']):
            if row['destination']==destination:
                row['token']=current;destination=row['source']
        self.save()

    def empty_top(self,now,policy):
        for slot in range(4):
            if slot in self.world.bag:
                empty=next((s for s in range(4,self.world.bag_capacity or 0) if s not in self.world.bag),None)
                return bool(empty is not None and self.move(slot,empty,now,policy))
        return False

    def restore(self,now,policy):
        if not self.data:return False
        self.data['restoring']=True
        if not self.settle(now,policy):return True
        w=self.world
        while self.data['moves']:
            row=self.data['moves'][-1];a,b=row['source'],row['destination']
            if row['token'] is None and b not in w.bag:
                self.data['moves'].pop();self.save();continue # Verified consumed material.
            if token(w.bag.get(a))==row['token'] and b not in w.bag:
                self.data['moves'].pop();self.save();continue # Completed before restart.
            if a not in w.bag and token(w.bag.get(b))==row['token']:
                self.move(b,a,now,policy,restoring=True);return True
            self.error='Возврат предметов требует свежей сумки; чужие ячейки не перезаписываются'
            return True
        return False

    def close(self):
        if self.pending or self.data and self.data['moves']:return False
        self.data=None;self.save();return True

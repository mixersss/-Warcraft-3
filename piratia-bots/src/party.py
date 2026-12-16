"""Native opt-in bot parties; never invite or accept unknown human characters."""
import struct,threading,math,random,queue
from classic_wire import Reader,string,ProtocolError

class BotDirectory:
    def __init__(self):
        self.lock=threading.Lock();self.rows={};self.invites={};self.update_deferrals=0
        self.annotations=queue.SimpleQueue();self.last_known={}
    def update(self,name,index,map_name,position,level,now):
        # A periodic presence heartbeat must not park a combat worker behind
        # hundreds of other heartbeats. Retry next pulse; party events below
        # still commit under the lock. Published rows are replaced, not edited.
        if not self.lock.acquire(blocking=False):
            self.update_deferrals+=1;return False
        try:
            while True:
                try:who,fields=self.annotations.get_nowait()
                except queue.Empty:break
                if who in self.rows:self.rows[who]=dict(self.rows[who],**fields)
            old=self.rows.get(name,{})
            self.rows[name]=dict(old,index=index,map=map_name,position=position,level=level,until=now+15)
            self.last_known[name]={'index':index,'map':map_name,'position':tuple(position),'level':level,'seen_at':now,'connected':True}
            return True
        finally:self.lock.release()
    def world_snapshot(self,now):
        # Knowledge has no distance/map cutoff. Stale knowledge is explicitly labelled.
        return {name:dict(row,age_seconds=max(0,now-row['seen_at']),
                          fresh=row['connected'] and now-row['seen_at']<=15)
                for name,row in list(self.last_known.items())}

    def knowledge_summary(self,now):
        rows=list(self.last_known.values())
        return {'known_bots':len(rows),'fresh_bots':sum(r['connected'] and now-r['seen_at']<=15 for r in rows),
                'maps':len({r['map'] for r in rows}),'geographic_cutoff':None,
                'stale_positions_are_not_live_entities':True}

    def active_count(self,now):
        return sum(row['until']>now for row in list(self.rows.values()))
    def annotate(self,name,**fields):
        if not self.lock.acquire(blocking=False):
            self.annotations.put((name,fields));return
        try:
            while True:
                try:who,previous=self.annotations.get_nowait()
                except queue.Empty:break
                if who in self.rows:self.rows[who]=dict(self.rows[who],**previous)
            if name in self.rows:self.rows[name]=dict(self.rows[name],**fields)
        finally:self.lock.release()
    def lookup(self,name,now):
        row=self.rows.get(name)
        return dict(row) if row and row['until']>now else None
    def claim_recruit(self,leader,name,now):
        with self.lock:
            row=self.rows.get(leader,{})
            if row.get('offer_until',0)<=now:return False
            claims={n:t for n,t in row.get('recruits',{}).items() if t>now}
            if name not in claims and len(claims)>=4:return False
            claims[name]=now+90;self.rows[leader]=dict(row,recruits=claims);return True
    def reserve_invite(self,leader,recipient,now):
        with self.lock:
            self.invites={n:v for n,v in self.invites.items() if v[1]>now}
            if leader not in self.rows or recipient not in self.rows:return False
            if recipient in self.invites and self.invites[recipient][0]!=leader:return False
            if self.rows[recipient].get('team'):return False
            self.invites[recipient]=(leader,now+12)
            return True
    def release_invite(self,leader,recipient):
        with self.lock:
            if self.invites.get(recipient,(None,))[0]==leader:self.invites.pop(recipient,None)
    def clear_team(self,name):
        with self.lock:
            for key,row in list(self.rows.items()):
                if name in row.get('team',()):self.rows[key]=dict(row,team=())
    def remove(self,name):
        self.clear_team(name)
        with self.lock:
            self.rows.pop(name,None)
            if name in self.last_known:self.last_known[name]=dict(self.last_known[name],connected=False)
            self.invites={n:v for n,v in self.invites.items() if n!=name and v[0]!=name}
    def peers(self,name,now):
        return {k:dict(v) for k,v in list(self.rows.items()) if v['until']>now and k!=name}
    def team(self,names):
        with self.lock:
            if not all(n in self.rows for n in names):return False
            for n in names:
                self.rows[n]=dict(self.rows[n],team=tuple(names))
                self.invites.pop(n,None)
            return True

class Party:
    def __init__(self,world,send,name,index,directory):
        self.world,self.send,self.name,self.index,self.directory=world,send,name,index,directory
        self.next_invite=0;self.pending=None;self.pending_name=None;self.members=();self.invites=self.accepts=self.refreshes=0
        self.rng=random.Random(name+':party')
        self.session_until=None;self.leave_pending=None;self.next_leave=0;self.leave_requests=0
        self.personality=None;self.humans=set();self.human_requests=0
        self.recruitment=None;self.auto_groups_enabled=True
    def request_bot(self,name,now):
        peer=self.directory.lookup(name,now)
        if (not peer or name in self.members or self.pending or now<self.next_invite or len(self.members)>=5 or
                (self.members and self.members[0]!=self.name) or
                not self.directory.reserve_invite(self.name,name,now)):return False
        self.send(6001,string(name));self.invites+=1;self.pending_name=name;self.pending=now+12;self.next_invite=now+3
        return True
    def request_name(self,name,now):
        if (not name or len(name.encode('cp1251',errors='replace'))>32 or name.lower().startswith('bot')):return 'Не могу пригласить это имя.'
        if len(self.members)>=5:return 'У нас уже полная группа.'
        if self.members and self.members[0]!=self.name:return 'Я не лидер группы. Нужно приглашение от лидера.'
        if self.pending:return 'Сейчас жду ответ на предыдущее приглашение.'
        if not self.world.own.alive:return 'Сначала вернусь после гибели, потом соберёмся.'
        self.send(6001,string(name));self.invites+=1;self.human_requests+=1
        self.humans.add(name);self.pending_name=name;self.pending=now+12
        if len(self.humans)>128:
            old=next((n for n in self.humans if n not in self.members and n!=name),None)
            if old:self.humans.discard(old)
        return 'Приглашение в пати отправлено. Подтверди его в игре.'
    def request_human(self,source,now):
        person=self.world.entities.get(source)
        return self.request_name(person.name,now) if person else 'Не вижу тебя рядом. Напиши в ЛС.'
    def observe(self,command,payload,now):
        r=Reader(payload)
        if command==5001:
            name,identity=r.string(),r.long();r.short();r.end()
            peer=self.directory.peers(self.name,now).get(name)
            if not peer and self.personality and name and not name.lower().startswith('bot'):
                if not self.members and self.world.own.alive:
                    self.humans.add(name);self.send(6002,struct.pack('>I',identity));self.accepts+=1
                else:self.send(6003,struct.pack('>I',identity))
                return
            # Both endpoints must be running known bots, on the same map nearby.
            recruited=bool(self.recruitment and self.recruitment.accepts(name,now))
            if (peer and (recruited or (self.auto_groups_enabled and not self.recruitment and peer['index']%5==1 and self.index%3)) and peer['map']==self.world.map
                    and abs(peer['level']-self.world.own.values.get(0,1))<=5 and not self.members
                    and math.dist(peer['position'],self.world.position(now))<3000):
                self.send(6002,struct.pack('>I',identity));self.accepts+=1
            else:self.send(6003,struct.pack('>I',identity))
        elif command==5002:
            kind,count=r.byte(),r.byte()
            if count>5:raise ProtocolError('Unsupported party size')
            names=[]
            for _ in range(count):
                r.long();names.append(r.string());r.string_bytes();r.short()
            r.end()
            old_size=len(self.members)
            self.directory.clear_team(self.name)
            bot_names=[n for n in names if n not in self.humans]
            if self.name in names and self.directory.team(bot_names):
                self.members=tuple(names);self.refreshes+=1;self.pending=None
                if any(n in self.humans for n in names):self.session_until=None
                elif old_size<2 and len(names)>=2:self.session_until=now+self.rng.uniform(600,1200)
            else:self.members=();self.pending=None
            if len(self.members)<2:
                self.session_until=None;self.leave_pending=None
                self.next_invite=max(self.next_invite,now+(3 if self.recruitment else self.rng.uniform(120,240)))
        elif command==5003:
            if self.pending_name:self.directory.release_invite(self.name,self.pending_name)
            self.pending_name=None
            self.pending=None;self.next_invite=now+60
    def tick(self,now,index,safe=True):
        w=self.world
        self.directory.update(self.name,index,w.map,w.position(now),w.own.values.get(0,1),now)
        if self.pending and now>self.pending:self.pending=None
        if self.leave_pending and now>self.leave_pending:self.leave_pending=None
        if self.members and self.session_until is not None and now>=self.session_until:
            if safe and not self.leave_pending and now>=self.next_leave:
                self.send(6004,b'');self.leave_requests+=1
                self.leave_pending=now+15;self.next_leave=now+300
            return
        if not self.auto_groups_enabled or self.recruitment:return # Echo/PM rendezvous owns invitations in the runtime.
        if index%5!=1 or index%3==0 or now<self.next_invite or self.pending or not w.own.alive:return
        peers=self.directory.peers(self.name,now)
        if self.members and self.members[0]!=self.name:return
        if len(self.members)>=3:return
        for name,peer in sorted(peers.items(),key=lambda kv:kv[1]['index']):
            if (peer['index']%3 and peer['index']%5!=1 and not peer.get('team') and peer['map']==w.map
                    and abs(peer['level']-w.own.values.get(0,1))<=5
                    and math.dist(peer['position'],w.position(now))<2500
                    and self.directory.reserve_invite(self.name,name,now)):
                self.send(6001,string(name));self.invites+=1;self.pending=now+12;self.pending_name=name;self.next_invite=now+60
                break
    def summary(self):return {'invite_requests':self.invites,'accept_requests':self.accepts,'confirmed_size':len(self.members),'refreshes':self.refreshes,'leave_requests':self.leave_requests,'awaiting_leave_confirmation':bool(self.leave_pending),'human_invite_requests':self.human_requests}

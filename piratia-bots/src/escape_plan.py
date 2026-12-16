"""One minute without an exit: owned ticket first, bounded native-position resync."""
import threading,math

class RecoveryResync(ConnectionError):pass

class RescueDirectory:
    def __init__(self):self.lock=threading.Lock();self.rows={}
    def claim(self,name,map_name,point,now):
        with self.lock:
            old=self.rows.get(name)
            if old and old[0]==map_name and math.dist(old[1],point)<1000:return False
            self.rows[name]=(map_name,tuple(point),now)
            if len(self.rows)>1024:
                oldest=min(self.rows,key=lambda n:self.rows[n][2]);self.rows.pop(oldest,None)
            return True

class EscapePlan:
    def __init__(self,name,directory):
        self.name,self.directory=name,directory;self.resyncs=0;self.reason='';self.trigger_seconds=60
    def tick(self,now,policy):
        since=policy.offmesh_since
        if since is None or now-since<self.trigger_seconds:return False
        if policy.stuck_return.tick(now,policy):self.reason=policy.stuck_return.reason;return True
        if policy.stuck_return.reason=='билет требует полные HP и SP':
            policy.sitting.tick(now,policy,True);self.reason='запасной план: восстанавливает HP/SP для билета'
            if now-since<120:return True
        if policy.stuck_return.reason=='нет собственного билета для возврата' or now-since>=120:
            w=policy.world
            if self.directory.claim(self.name,w.map,w.own.position,now):
                self.resyncs+=1;self.reason='выход или возврат не подтверждён: повторный вход для свежих координат сервера'
                raise RecoveryResync(self.reason)
            self.reason='билет отсутствует; повторный вход здесь уже проверен, ищет физический выход; нужен доступный проход'
        else:self.reason=policy.stuck_return.reason or 'ожидает подтверждение запасного возврата'
        return False
    def summary(self):return {'trigger_after_seconds':60,'native_position_resyncs':self.resyncs,'same_area_resync_requires_native_location_change':True,'state':self.reason,'uses_only_owned_tickets':True,'local_position_not_changed':True}

    def tick_idle(self,now,policy):
        """Escalate repeated same-area failures, never interrupt paid transactions."""
        w=policy.world;own=w.own
        if not own or not own.alive:return False
        progress=(w.map,own.values.get(0,1),own.values.get(15,0))
        point=own.position
        old=getattr(self,'idle_progress',None)
        anchor=getattr(self,'idle_anchor',None)
        if old is None or progress!=old or anchor is None or math.dist(anchor,point)>=1500:
            self.idle_progress=progress;self.idle_anchor=point;self.idle_started=now
            self.idle_recovery_baseline=policy.progress_monitor.recoveries
            return False
        if now-self.idle_started<180 or now<getattr(self,'idle_retry',0):return False
        if policy.progress_monitor.recoveries-self.idle_recovery_baseline<3:return False
        market=getattr(policy,'market',None)
        if (policy.transaction_busy() or market and getattr(market,'active_confirmed',False)
                or own.values.get(1,0)<own.values.get(31,1)*.85):return False
        target=w.entities.get(policy.target)
        hit=w.own_hits.get(policy.target)
        if target and target.alive and hit and now-hit[0]<10:return False
        if policy.progress_monitor.protecting_native_walk:return False
        self.idle_retry=now+60
        # First use source-backed physical waypoints on the same piece of land.
        nav=policy.nav;component=getattr(nav,'land_component',lambda p:None)
        current=component(point);candidates=getattr(nav,'waypoints',())
        blocked=getattr(self,'idle_tried',set())
        rows=[tuple(p) for p in candidates if 500<=math.dist(point,p)<=3000
              and tuple(p) not in blocked and (not current or component(p)==current)]
        rows.sort(key=lambda p:math.dist(point,p))
        for goal in rows[:4]:
            if not policy.combat_allowed(goal):continue
            self.idle_tried=blocked|{goal}
            if len(self.idle_tried)>16:self.idle_tried={goal}
            if policy.move_to(goal,now,use_portals=False):
                self.reason='запасной выход из повторного застревания по проверенному маршруту'
                return True
        if policy.stuck_return.tick(now,policy):
            self.reason=policy.stuck_return.reason;return True
        if self.directory.claim(self.name,w.map,point,now):
            self.resyncs+=1
            self.reason='повторные простои в одной области: штатный повторный вход для сверки координат'
            raise RecoveryResync(self.reason)
        self.reason='повторный вход уже проверен; ищет другой доступный маршрут или собственный билет'
        if policy.hunt_travel and not policy.hunt_travel.busy:
            policy.hunt_travel.next_check=min(now,policy.hunt_travel.next_check)
        return False

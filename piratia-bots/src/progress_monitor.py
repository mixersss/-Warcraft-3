"""Observe native progress, not packet counts or changing console labels."""
import math

class ProgressMonitor:
    def __init__(self):
        self.signature=None;self.anchor=None;self.since=None;self.next_recovery=0
        self.recoveries=0;self.reason='';self.idle_seconds=0
        self.work_signature=None;self.work_since=None;self.last_target=None;self.last_target_hp=None
        self.farm_search=None;self.farm_search_advanced_at=None
        self.earned_signature=None;self.earned_since=None;self.earned_idle_seconds=0
        self.route_goal=None;self.route_distance=None;self.route_progress_at=None
        self.arrival_grace_until=0
        self.native_move_map=None;self.native_move_anchor=None;self.native_move_at=None
        self.move_request_stamp=None;self.move_series_since=None
        self.movement_window_started=None;self.movement_window_seconds=180
        self.movement_window_expired=False;self.protecting_native_walk=False
        self.completed_native_leg=False
        self.last_own_hit=None
        self.transit_without_xp_since=None

    def native_walk_progress(self,now,policy,earned_progress=False):
        """Protect real accepted transit, without treating it as earned XP."""
        w=policy.world;own=w.own;point=own.position
        if self.native_move_map!=w.map:
            self.native_move_map=w.map;self.native_move_anchor=point;self.native_move_at=now
            self.transit_without_xp_since=None
            self.move_request_stamp=self.move_series_since=None
            self.movement_window_started=None
        if math.dist(point,self.native_move_anchor)>=100:
            self.native_move_anchor=point;self.native_move_at=now
        if earned_progress:
            self.movement_window_started=None;self.transit_without_xp_since=None
        stamp=getattr(policy,'move_sent',None)
        if type(stamp) in (int,float) and stamp!=self.move_request_stamp:
            if self.move_request_stamp is None or stamp-self.move_request_stamp>30:
                self.move_series_since=now
                self.movement_window_started=None
            self.move_request_stamp=stamp
        self.protecting_native_walk=False
        self.completed_native_leg=False
        self.movement_window_expired=bool(self.movement_window_started is not None
            and now-self.movement_window_started>=self.movement_window_seconds)
        goal=getattr(policy,'move_goal',None)
        if (not goal or policy.last_sent_kind!=1
                or getattr(policy,'move_map',None)!=w.map
                or w.move_packet_number!=policy.move_packet
                or policy.cancelled_move_packet==policy.move_packet):return False
        endpoint=getattr(policy,'move_endpoint',None)
        arrived=bool(w.move_state and endpoint and math.dist(point,endpoint)<=150
            and self.native_move_at is not None and now-self.native_move_at<15)
        active=bool(w.move_state==0 and policy.action_open
            and now<policy.acknowledged_move_deadline()+1)
        if not (active or arrived):return False
        if self.transit_without_xp_since is None:self.transit_without_xp_since=now
        if now-self.transit_without_xp_since>=900:
            self.movement_window_expired=True
            return False
        if self.movement_window_started is None:
            length=math.dist(point,goal)
            estimate=getattr(getattr(policy.nav,'local',None),'route_estimate',None)
            if (isinstance(estimate,(tuple,list)) and len(estimate)==2
                    and estimate[0]==policy.nav.cell(goal) and type(estimate[1]) in (int,float)):
                length=max(length,estimate[1])
            speed=max(100,min(own.values.get(44,480),3000))
            self.movement_window_started=now
            self.movement_window_seconds=max(180,min(900,length/speed*1.5+30))
            self.movement_window_expired=False
        fresh=(now-self.native_move_at<15 or
               self.move_series_since is not None and now-self.move_series_since<10)
        self.protecting_native_walk=bool(fresh and not self.movement_window_expired)
        self.completed_native_leg=bool(arrived and self.protecting_native_walk)
        return self.protecting_native_walk

    def fast_tick(self,now,policy):
        w=policy.world;own=w.own;target=w.entities.get(policy.target)
        intent=getattr(policy,'hunt_intent',None)
        if intent:intent.observe(w,now)
        earned=(own.values.get(0,1),own.values.get(15,0))
        earned_progress=self.earned_signature is None or earned>self.earned_signature
        if earned_progress:
            self.earned_since=now
        self.earned_signature=earned
        self.earned_idle_seconds=max(0,now-self.earned_since)
        missing_xp=self.earned_idle_seconds>=180
        travel=getattr(policy,'hunt_travel',None)
        signature=(w.map,getattr(travel,'confirmed',0),tuple(own.values.get(i) for i in (0,15,4,7,8,13)),
                   tuple(sorted((i,s.get('level')) for i,s in w.skills.items())),
                   tuple(sorted(own.equipment.items())),
                   tuple((s,i.identity,i.count) for s,i in sorted(w.bag.items())))
        key=(target.identity,target.handle) if target else None
        hp=target.values.get(1) if target else None
        hit=w.own_hits.get(target.identity) if target else None
        own_hit=(key,hit[0]) if hit and hit[0]>=policy.target_since else None
        damage=own_hit is not None and own_hit!=self.last_own_hit
        self.last_own_hit=own_hit
        self.last_target,self.last_target_hp=key,hp
        if self.work_signature is not None and signature[:2]!=self.work_signature[:2]:
            self.arrival_grace_until=now+45
        if signature!=self.work_signature or damage or self.work_since is None:
            self.work_signature=signature;self.work_since=now;self.since=now
        point=own.position
        if self.anchor is None or math.dist(point,self.anchor)>=100:
            self.anchor=point;self.since=now
        self.idle_seconds=max(0,now-(self.since if self.since is not None else now))
        native_walk=self.native_walk_progress(now,policy,earned_progress)
        if policy.transaction_busy():self.reason='ждёт штатное подтверждение операции';return
        if now<self.arrival_grace_until:
            self.reason='прибытие подтверждено; выходит к мобам на новой карте';return
        ticket=getattr(travel,'ticket_recovery',None)
        if policy.resting and ticket and now-ticket[1]<300 and now-ticket[3]<45:
            self.reason='подтверждённо восстанавливает полные HP/SP перед билетом';return
        goal=policy.search_goal
        started=policy.search_started
        deadline=policy.search_deadline
        travel=getattr(policy,'hunt_travel',None)
        approach=(getattr(travel,'plan',None) or {}).get('position') if travel else None
        if travel and approach and getattr(travel,'mine_approach',lambda:False)() and travel.approach_clock:
            goal=policy.nav.nearest(approach,3)
            started=travel.target_started
            deadline=travel.approach_clock[1]
        route_key=(w.map,tuple(goal)) if goal else None
        remaining=math.dist(point,goal) if goal else None
        if self.route_progress_at is None:self.route_progress_at=now
        if route_key!=self.route_goal:
            # Changing the goal is not evidence that the route advanced.
            self.route_goal=route_key;self.route_distance=remaining
        elif remaining is not None and remaining<=self.route_distance-200:
            self.route_distance=remaining;self.route_progress_at=now
        pending=policy.nav.pending_farm_search(goal) if goal and hasattr(policy.nav,'pending_farm_search') else None
        if pending!=self.farm_search:
            self.farm_search=pending;self.farm_search_advanced_at=now
        if (self.idle_seconds<60 and now-self.work_since<180 and not missing_xp) or now<self.next_recovery:return
        if target and target.alive and now-self.work_since<30:
            self.reason='бой продолжается с подтверждённым изменением цели';return
        if native_walk:
            self.reason=('сервер подтвердил прибытие; продолжает следующий отрезок пути' if self.completed_native_leg else
                         'сервер подтверждает движение; даёт закончить подход, не сбрасывая счётчик XP');return
        if goal and now<deadline:
            from route_atlas import RouteAtlas
            maximum_wait=60 if isinstance(getattr(policy.nav,'route_atlas',None),RouteAtlas) else 300
            if pending and now-started<maximum_wait and now-self.farm_search_advanced_at<15:
                self.reason='поиск пути к лагерю продолжает продвигаться';return
            if (policy.move_goal==goal and self.idle_seconds<15 and not self.movement_window_expired
                    and (not missing_xp or now-self.route_progress_at<60)):
                self.reason='движется к лагерю по подтверждённому пути';return
        if any(getattr(f,'context',None) or getattr(f,'pending',None) for f in
               (policy.town,policy.vendor,policy.career,policy.story,policy.adventure) if f):
            self.reason='ожидает ограниченную операцию НПС';return
        if policy.resting and now-self.work_since<120:
            self.reason='восстанавливает HP/SP перед аварийной охотой';return
        self.recoveries+=1;self.next_recovery=now+60
        self.transit_without_xp_since=None
        self.movement_window_started=None
        if hasattr(policy.nav,'needs_recovery') and policy.nav.needs_recovery(point):
            policy.offmesh_next=min(policy.offmesh_next,now)
            self.reason='аварийный план: выход на сушу, затем охота';return
        if policy.action_open and policy.last_sent_kind in (1,2):policy.stop_action()
        if policy.search_goal:
            policy.goal_blacklist[policy.search_goal]=now+60
            if intent and missing_xp and now-self.route_progress_at>=60:
                intent.reject(w.map,policy.search_goal,now,'лагерь без XP и подтверждённого продвижения')
        policy.pending_action=None;policy.move_goal=None
        policy.drop_target(now,avoid=True);policy.clear_zone()
        if hasattr(policy.nav,'cancel_pending'):policy.nav.cancel_pending()
        policy.stuck=5;policy.next_recovery=now;policy.next_action=now
        policy.learning.until=0;policy.learning.next_idle_probe=now
        policy.resting=False;policy.mana_resting=False
        if policy.economy:policy.economy.emergency_until=now+120
        budget=getattr(getattr(policy,'town',None),'service_budget',None)
        if budget:budget.defer(now,own)
        for key in ('market','career','story','adventure'):policy.task_budget.paused[key]=now+60
        self.since=self.work_since=now
        self.reason='аварийная охота: прерывает бесполезный маршрут и заново выбирает доступную цель'
    def tick(self,now,policy):
        w=policy.world;own=w.own
        if not own or not own.alive:self.since=now;return
        if getattr(policy,'fast_progression',False):self.fast_tick(now,policy);return
        target=w.entities.get(policy.target)
        signature=(own.values.get(0),own.values.get(15),own.values.get(1),own.values.get(2),
                   tuple(own.values.get(i) for i in (4,7,8,13)),tuple(sorted((i,s.get('level')) for i,s in w.skills.items())),
                   tuple(sorted(own.equipment.items())),tuple((s,i.identity,i.count,i.energy) for s,i in sorted(w.bag.items())),
                   target.identity if target else None,target.values.get(1) if target else None)
        point=own.position
        moved=self.anchor is None or math.dist(point,self.anchor)>=100
        if self.signature!=signature or moved or self.since is None:
            self.signature=signature;self.since=now
            if moved:self.anchor=point
        self.idle_seconds=max(0,now-self.since)
        if policy.transaction_busy():self.reason='подтверждённая торговля/обмен';return
        if self.idle_seconds<45 or now<self.next_recovery:return
        self.next_recovery=now+45;self.recoveries+=1
        if hasattr(policy.nav,'needs_recovery') and policy.nav.needs_recovery(point):
            policy.offmesh_next=min(policy.offmesh_next,now)
            self.reason='застрял на кромке; проверяет короткий выход и собственный билет';return
        if policy.resting:
            policy.resting=False;policy.mana_resting=False
            self.reason='нет восстановления HP/SP; завершает бесполезный отдых';return
        if target and target.alive:
            self.reason='цель без прогресса; штатный контроль боя сменит её';return
        # Do not discard an in-flight NPC/item/paid operation. Its controller
        # owns the deadline and the inventory confirmation.
        if any(getattr(f,'context',None) or getattr(f,'pending',None) for f in
               (policy.town,policy.vendor,policy.career,policy.story,policy.adventure) if f):
            self.reason='ожидает ограниченный обмен с НПС';return
        if policy.search_goal:policy.goal_blacklist[policy.search_goal]=now+120
        policy.move_goal=None;policy.stuck=5;policy.next_recovery=now;policy.next_action=now
        policy.learning.until=0;policy.learning.next_idle_probe=now
        self.reason='45секунд без результата: меняет маршрут и переоценивает охоту'
    def summary(self):return {'seconds_without_native_progress':round(self.idle_seconds,1),'seconds_without_earned_xp':round(self.earned_idle_seconds,1),'recovery_decisions':self.recoveries,'reason':self.reason,'chat_never_pauses_play':True,'accepted_native_walk_protected':self.protecting_native_walk,'native_walk_window_seconds':round(self.movement_window_seconds,1),'native_walk_window_expired':self.movement_window_expired}

"""Bounded multi-leg hunt routes over verified land components and native exits."""
import heapq
import math
import time
from functools import lru_cache


class HuntItinerary:
    def __init__(self,regions):
        self.regions=regions
        data=regions.hunting_travel_data or {}
        self.edges=[];self.searches={}
        for e in data.get('entrances',()):
            self.edges.append(dict(e,kind='event',event_model=e['model'],fare=0))
        for node in data.get('island_nodes',()):
            for route in node['routes']:
                self.edges.append(dict(route,kind='portal',map=node['map'],position=node['position'],
                                       to_map=route['map'],name=node['name'],island=True))

    @lru_cache(maxsize=2048)
    def component(self,name,point):
        nav=self.regions.nav(name)
        component=nav.land_component(point)
        return component or 0

    @lru_cache(maxsize=256)
    def departures(self,name,component):
        return tuple(e for e in self.edges if e['map']==name and
                     self.component(name,tuple(e['position']))==component)

    @lru_cache(maxsize=256)
    def camps(self,name,component,level,floor=None):
        region=self.regions.get(name)
        if not region:return ()
        result=[]
        for key,farm in region['farms'].items():
            if farm.get('conditional_only') or not (level-5 if floor is None else floor)<=farm['level']<=level+3:continue
            points=tuple(tuple(p) for p in farm['points'] if self.component(name,tuple(p))==component
                         and getattr(self.regions.nav(name),'combat_allowed',lambda p:True)(p))
            if points:result.append((int(key),points))
        return tuple(result)

    def release(self,name):
        old=self.searches.pop(name,None)
        if old:old[2].close()

    def find(self,travel,policy,now):
        if travel.world.own.values.get(0,1)<40:return None
        budgeted=getattr(getattr(policy,'nav',None),'incremental',False) is True
        if not budgeted:
            task=self.find_steps(travel,policy,now,False)
            try:
                while True:next(task)
            except StopIteration as result:return result.value
        own=travel.world.own;target=getattr(travel,'journey',None)
        signature=(id(travel.world),travel.world.map,self.component(travel.world.map,tuple(policy.position(now))),
                   tuple(own.values.get(k) for k in (0,4,29,31,32,33,34,35,42,44)),
                   tuple(sorted(own.equipment.items())),
                   (target.get('map'),target.get('model')) if target else None)
        previous=self.searches.get(travel.name)
        if not previous or previous[0]!=signature or own.values.get(8,0)<previous[1]:
            task=self.find_steps(travel,policy,now,True)
            self.searches[travel.name]=(signature,own.values.get(8,0),task)
        else:task=previous[2]
        try:next(task)
        except StopIteration as result:
            self.searches.pop(travel.name,None);return result.value
        from route_search import RoutePending
        raise RoutePending()

    def find_steps(self,travel,policy,now,budgeted):
        own=travel.world.own;level=own.values.get(0,1)
        if level<40:return None
        speed=max(100,own.values.get(44,480));cash=own.values.get(8,0)
        floor=min(max(1,level-5),getattr(policy,'minimum_xp_mob_level',lambda n:max(1,level-5))(now))
        origin=policy.position(now);origin_component=self.component(travel.world.map,tuple(origin))
        target=getattr(travel,'journey',None)
        if target and now>=target['expires']:travel.journey=None;target=None
        first=travel.routes(now,policy)
        queue=[];serial=0;best={};rates={};winner=None
        for route in first:
            if route['to_map'] not in self.regions.map_catalog:continue
            if (route['kind']!='ticket' and route['map']==route['to_map'] and
                    self.component(route['map'],tuple(route['position']))==
                    self.component(route['to_map'],tuple(route['arrival_cm']))):continue
            serial+=1
            cost=(math.dist(policy.position(now),route.get('position',policy.position(now)))+
                  route.get('shopping_distance',0))/speed+30
            heapq.heappush(queue,(cost,serial,[route],route.get('fare',0)))
        visits=0;batch=0;cpu=time.thread_time();wall=time.monotonic()
        while queue:
            if budgeted and batch and (batch>=8 or time.thread_time()-cpu>=.003 or time.monotonic()-wall>=.008):
                yield None
                batch=0;cpu=time.thread_time();wall=time.monotonic()
            cost,_,legs,paid=heapq.heappop(queue);leg=legs[-1]
            name=leg['to_map'];arrival=tuple(leg['arrival_cm'])
            component=self.component(name,arrival)
            if not component:continue
            # Two arrivals on the same continent can have very different final
            # walking costs. Evaluate each real arrival, not just the first one.
            state=name,component,arrival
            if best.get(state,math.inf)<=cost:continue
            best[state]=cost;visits+=1;batch+=1
            if self.regions.get(name):
                for key,source_points in self.camps(name,component,level,floor):
                    if budgeted and (time.thread_time()-cpu>=.003 or time.monotonic()-wall>=.008):
                        yield None
                        batch=0;cpu=time.thread_time();wall=time.monotonic()
                    if target and (name,key)!=(target['map'],target['model']):continue
                    if key not in rates:rates[key]=travel.rate(key,policy,now)
                    rate=rates[key]
                    if not rate:continue
                    points=sorted(source_points,key=lambda p:math.dist(arrival,p))
                    if not points:continue
                    duration=cost+math.dist(arrival,points[0])/speed
                    if (name==travel.world.map and component==origin_component
                            and duration+10>=math.dist(origin,points[0])/speed):continue
                    score=rate*600/(600+duration+paid/400)
                    if winner is None or score>winner[0]:winner=score,legs,name,key,points
            for edge in self.departures(name,component):
                if edge['to_map'] not in self.regions.map_catalog:continue
                if travel.blocked.get(travel.route_key(edge),0)>now:continue
                total_paid=paid+edge.get('fare',0)
                if total_paid>max(0,cash-2000):continue
                walk=math.dist(arrival,edge['position'])
                serial+=1
                heapq.heappush(queue,(cost+walk/speed+30,serial,legs+[edge],total_paid))
        if winner is None:return None
        _,legs,name,model,points=winner
        if target is None:travel.journey={'map':name,'model':model,'expires':now+1800}
        travel.preferred_model=model if len(legs)==1 else None
        plan=dict(legs[0],returning=False,walking_alternative=False,onward_hunt=True,
                  model=model if len(legs)==1 else None,
                  remaining_transitions=len(legs),ultimate_map=name,ultimate_model=model)
        if len(legs)==1:plan['landing_camps']=[(plan['arrival_cm'],points)]
        return plan

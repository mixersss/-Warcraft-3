"""Per-actor outcome memory: retries are not evidence of productive hunting."""
import math

class HuntIntent:
    def __init__(self):
        self.failed={};self.native_xp=None;self.failures=0;self.successes=0
        self.last_reason='';self.clock=0;self.cells={}

    def observe(self,world,now):
        self.clock=now
        if not world.own:return
        value=(world.own.values.get(0,1),world.own.values.get(15,0))
        if self.native_xp is not None and value>self.native_xp:
            self.successes+=1
            # Only actual earned experience rehabilitates the nearby patch.
            point=world.own.position
            self.failed={k:v for k,v in self.failed.items()
                         if k[0]!=world.map or math.dist(k[1:],point)>1500}
            self.index()
        self.native_xp=value

    def index(self):
        self.cells={}
        for key in self.failed:
            self.cells.setdefault((key[0],key[1]//1500,key[2]//1500),[]).append(key)

    def neighbours(self,map_name,point):
        x,y=point[0]//1500,point[1]//1500
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                yield from self.cells.get((map_name,x+dx,y+dy),())

    def reject(self,map_name,point,now,reason):
        if not point:return
        # Remember a small physical patch, rather than treating neighbouring
        # coordinates as entirely new attempts at the same blocked destination.
        match=next((k for k in self.neighbours(map_name,point) if math.dist(k[1:],point)<=1500),None)
        key=match or (map_name,*tuple(point));old=self.failed.get(key)
        attempts=old['attempts']+1 if old else 1
        self.failed[key]={'attempts':attempts,'retry_at':now+min(900,180*2**min(3,attempts-1)),
                          'reason':reason}
        self.failures+=1;self.last_reason=reason;self.clock=now
        while len(self.failed)>64:self.failed.pop(next(iter(self.failed)))
        self.index()

    def available(self,map_name,point,now):
        self.clock=now
        return not any(self.failed[k]['retry_at']>now and math.dist(k[1:],point)<=1500
                       for k in self.neighbours(map_name,point))

    def summary(self):
        return {'failed_camp_attempts':self.failures,'native_xp_observations':self.successes,
                'last_failure':self.last_reason,'patch_radius_cm':1500,
                'failed_patches':[{'map':k[0],'position_cm':list(k[1:]),'attempts':v['attempts'],
                                  'retry_in_seconds':round(max(0,v['retry_at']-self.clock),1),'reason':v['reason']}
                                 for k,v in self.failed.items()],
                'no_simulated_xp_or_movement':True}

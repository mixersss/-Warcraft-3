"""Bound a whole maintenance visit, including successful successive purchases."""


class ServiceBudget:
    def __init__(self):
        self.started=None;self.purchases=0;self.deferred_until=0
        self.debt=None;self.yields=0
        self.last_progress=None;self.earned_steps=0;self.last_native_xp=None

    @staticmethod
    def progress(own):return own.values.get(0,1),own.values.get(15,0)

    def observe(self,own,native_xp=None):
        value=self.progress(own)
        if native_xp is not None:
            if (self.last_native_xp is not None and native_xp>self.last_native_xp
                    or self.last_progress is not None and value[0]>self.last_progress[0]):self.earned_steps+=1
            self.last_native_xp=native_xp
        elif self.last_progress is not None and value>self.last_progress:self.earned_steps+=1
        self.last_progress=value

    def defer(self,now,own):
        if self.debt is None:self.yields+=1
        self.observe(own)
        self.debt=self.earned_steps;self.deferred_until=max(self.deferred_until,now+120)
        self.started=None;self.purchases=0

    def allowed(self,now,own):
        self.observe(own)
        if self.debt is not None:
            if now<self.deferred_until or self.earned_steps<=self.debt:return False
            self.debt=None
        if self.started is not None and (now-self.started>=90 or self.purchases>=3):
            self.defer(now,own);return False
        return True

    def begin(self,now,own):
        self.observe(own)
        if self.started is None:self.started=now

    def complete(self):self.purchases+=1

    def summary(self):
        return {'optional_visit_seconds':90,'optional_purchase_limit':3,
                'minimum_level':1,
                'purchases_in_visit':self.purchases,'yielded_visits':self.yields,
                'awaiting_earned_xp':self.debt is not None,
                'essential_supplies_remain_allowed':True}

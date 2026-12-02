"""Bound a whole maintenance visit, including successful successive purchases."""


class ServiceBudget:
    def __init__(self):
        self.started=None;self.purchases=0;self.deferred_until=0
        self.debt=None;self.yields=0

    @staticmethod
    def progress(own):return own.values.get(0,1),own.values.get(15,0)

    def defer(self,now,own):
        if self.debt is None:self.yields+=1
        self.debt=self.progress(own);self.deferred_until=max(self.deferred_until,now+120)
        self.started=None;self.purchases=0

    def allowed(self,now,own):
        if own.values.get(0,1)<40:return True
        if self.debt is not None:
            if now<self.deferred_until or self.progress(own)<=self.debt:return False
            self.debt=None
        if self.started is not None and (now-self.started>=90 or self.purchases>=3):
            self.defer(now,own);return False
        return True

    def begin(self,now,own):
        if own.values.get(0,1)>=40 and self.started is None:self.started=now

    def complete(self):self.purchases+=1

    def summary(self):
        return {'optional_visit_seconds':90,'optional_purchase_limit':3,
                'purchases_in_visit':self.purchases,'yielded_visits':self.yields,
                'awaiting_earned_xp':self.debt is not None,
                'essential_supplies_remain_allowed':True}

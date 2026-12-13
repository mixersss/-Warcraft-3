"""A durable paid development goal; all income and items remain server-owned."""
import json
from pathlib import Path


class ProgressionFunding:
    def __init__(self,world,town):
        self.world,self.town=world,town
        self.goal=None;self.path=None;self.next_check=0;self.next_activation=0
        self.completed=0;self.save_errors=0

    def load(self,path):
        self.path=Path(path)
        try:
            data=json.loads(self.path.read_text(encoding='utf-8'))
            item=data.get('item');kind=data.get('kind')
            if data.get('version')==1 and type(item) is int and item>0 and kind in ('gear','book'):
                self.goal={'item':item,'kind':kind}
        except (OSError,ValueError,TypeError,AttributeError):pass

    def save(self):
        if self.path is None:return
        from diagnostic_io import write_snapshot
        data=dict(self.goal or {},version=1)
        if not write_snapshot(self.path,data):self.save_errors+=1

    def owned(self):
        if not self.goal:return False
        target=getattr(self.town,'gear_stock_target',lambda i:1)(self.goal['item']) if self.goal['kind']=='gear' else 1
        return self.town.count(self.goal['item'])>=target

    def item(self):
        return self.goal['item'] if self.goal and not self.owned() else None

    def funding_target(self):
        identity=self.item()
        if identity is None:return 0
        # Keep a paid reserve for actual food/repair/travel handled by Town.
        target=getattr(self.town,'gear_stock_target',lambda i:1)(identity) if self.goal['kind']=='gear' else 1
        missing=max(1,target-self.town.count(identity))
        return self.town.life.prices.get(identity,0)*missing+5000

    def tick(self,now,learning):
        w=self.world;t=self.town
        if not w.bag_ready or w.bag_disabled:return
        if self.goal:
            identity=self.goal['item'];kind=self.goal['kind']
            if kind=='gear':
                ordinary=t.gear.upgrade(w.own,identity)
                offhand=getattr(t.gear,'offhand_upgrade',lambda *a:None)(w.own,identity)
                pair=getattr(t.gear,'pair_purchase_gain',lambda *a:None)(w.own,identity)
                dual=w.own.values.get(4)==9 and getattr(t.gear,'types',{}).get(identity)==1
                done=(all(t.gear.types.get(w.own.equipment.get(k))==1 for k in (6,9))
                      and not ordinary and not offhand) if dual else identity in w.own.equipment.values()
                obsolete=not self.owned() and not (ordinary or offhand or pair)
            else:
                skill=t.life.books.get(identity,{}).get('skill')
                done=bool(skill and w.skills.get(skill,{}).get('level',0))
                obsolete=identity not in t.life.books
            if done or obsolete or t.life.prices.get(identity,0)<=0:
                self.completed+=int(done);self.goal=None;self.next_activation=now+120;self.save()
            return
        if now<self.next_check or now<self.next_activation or w.own.values.get(0,1)<9:return
        self.next_check=now+15
        if getattr(learning,'last_progress_at',None) is None or now-learning.last_progress_at<180:return
        identity=None;kind='gear'
        if t.role and w.own.values.get(7,0)>0:
            from skill_plan import SkillPlan
            books=SkillPlan(w,t.role,t.life).missing_books()
            identity=next((i for i in books if t.life.prices.get(i,0)>0 and not t.count(i)),None)
            if identity:kind='book'
        if identity is None:identity=t.equipment_goal()
        if identity is not None:
            self.goal={'item':identity,'kind':kind};self.save()

    def summary(self):
        target=self.funding_target()
        return {'goal':dict(self.goal) if self.goal else None,'goal_gold':target,
                'missing_gold':max(0,target-self.world.own.values.get(8,0)),
                'owned_waiting_for_use':self.owned(),'completed':self.completed,
                'save_errors':self.save_errors,'income_requires_native_loot_sales':True}

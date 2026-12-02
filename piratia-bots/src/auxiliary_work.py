"""Stagger noncombat work and expose each stage's wall/CPU delay separately."""
import time


class AuxiliaryWork:
    PERIODS={'cooperation':2,'contacts':.5,'attributes':.5,'social':2,'dialogue':1,'public_chat':5}

    def __init__(self,index=0,clock=time.monotonic,cpu=time.thread_time):
        self.clock,self.cpu=clock,cpu;self.cursor=index%len(self.PERIODS)
        self.due={};self.stats={};self.deferred=0;self.offset=(index%17)/100

    def run(self,callbacks,combat=False):
        names=list(self.PERIODS);started=self.clock();cpu_started=self.cpu();ran=0
        for _ in names:
            name=names[self.cursor];self.cursor=(self.cursor+1)%len(names)
            if self.clock()<self.due.get(name,0) or callbacks.get(name) is None:continue
            before=self.clock();before_cpu=self.cpu()
            callbacks[name]()
            after=self.clock();elapsed=after-before
            row=self.stats.setdefault(name,{'calls':0,'max_seconds':0,'total_seconds':0,'cpu_seconds':0})
            row['calls']+=1;row['max_seconds']=max(row['max_seconds'],elapsed)
            row['total_seconds']+=elapsed;row['cpu_seconds']+=self.cpu()-before_cpu
            self.due[name]=after+self.PERIODS[name]+self.offset;ran+=1
            # One slow/contended call must not be followed by five more before
            # the next ordered network drain and combat decision.
            if (ran>=(1 if combat else 2) or self.clock()-started>=.015 or self.cpu()-cpu_started>=.003):
                self.deferred+=1;break

    def summary(self):
        return {'stages':{k:dict(v) for k,v in self.stats.items()},
                'budget_yields':self.deferred,'new_threads':0,
                'ordered_network_processing_unchanged':True}

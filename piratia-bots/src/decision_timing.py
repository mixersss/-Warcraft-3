"""Per-actor decision phases; no locks, I/O, packet handling or extra threads."""
import time


class DecisionTiming:
    def __init__(self):
        self.rows={};self.current=None;self.wall=0;self.cpu=0

    def mark(self,name):
        wall=time.monotonic();cpu=time.thread_time()
        if self.current is not None:
            row=self.rows.setdefault(self.current,{'calls':0,'wall_seconds':0,'cpu_seconds':0,'max_seconds':0})
            elapsed=wall-self.wall
            row['calls']+=1;row['wall_seconds']+=elapsed;row['cpu_seconds']+=cpu-self.cpu
            row['max_seconds']=max(row['max_seconds'],elapsed)
        self.current=name;self.wall=wall;self.cpu=cpu

    def summary(self):return {name:dict(row) for name,row in self.rows.items()}

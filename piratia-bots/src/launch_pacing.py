"""Absolute launch slots with bounded catch-up; never create a login burst."""
import time


class LaunchPacer:
    def __init__(self,interval=1.0,minimum_gap=.5,clock=time.monotonic):
        if interval<=0 or not 0<minimum_gap<=interval:raise ValueError('Invalid launch pacing')
        self.interval,self.minimum_gap,self.clock=interval,minimum_gap,clock
        self.started=clock();self.last=None;self.count=0

    def wait(self,stop):
        if stop.is_set():return False
        if self.last is not None:
            now=self.clock()
            due=max(self.started+self.count*self.interval,self.last+self.minimum_gap)
            if due>now and stop.wait(due-now):return False
        return not stop.is_set()

    def submitted(self):
        self.last=self.clock();self.count+=1

    def summary(self):
        now=self.clock()
        return {'interval_seconds':self.interval,'minimum_gap_seconds':self.minimum_gap,
                'scheduling':'absolute_slots_bounded_catchup','submitted':self.count,
                'elapsed_seconds':round(now-self.started,1),
                'launch_lag_seconds':round(max(0,now-self.started-max(0,self.count-1)*self.interval),1)}


def prewarm_workers(pool,count,stop):
    """Create the full bounded worker pool before hundreds of AI loops contend.

    ThreadPoolExecutor.submit starts lazy threads synchronously. Doing so while
    400+ actors and reader threads are running can stall the launch thread.
    No account, socket, game state or packet is touched by these placeholders.
    """
    import threading
    release=threading.Event();started=time.monotonic();submitted=0
    try:
        for _ in range(count):
            if stop.is_set():break
            pool.submit(release.wait);submitted+=1
    finally:release.set()
    return {'prestarted_workers':submitted,'elapsed_seconds':round(time.monotonic()-started,3),
            'native_logins_started_by_warmup':0}

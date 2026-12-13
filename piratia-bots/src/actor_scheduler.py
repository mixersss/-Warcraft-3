"""Bounded cooperative actor turns; a world's generator never runs concurrently."""
import concurrent.futures
import contextvars
import heapq
import threading
import time
from types import SimpleNamespace


class ActorLocal:
    """Navigation search state follows the actor context across worker threads."""
    def __init__(self):object.__setattr__(self,'_value',contextvars.ContextVar('actor_navigation',default=None))
    def _data(self):
        value=self._value.get()
        if value is None:value=SimpleNamespace();self._value.set(value)
        return value
    def __getattr__(self,name):return getattr(self._data(),name)
    def __setattr__(self,name,value):setattr(self._data(),name,value)


class Job:
    def __init__(self,steps,source,stop):
        self.steps=steps;self.source=source;self.stop=stop
        self.context=contextvars.Context();self.future=concurrent.futures.Future()
        self.started=False;self.running=False;self.deadline=0;self.revision=0
        self.scheduled_at=None
        self.woken=False;self.turns=0;self.maximum_turn=0;self.maximum_ready_wait=0


class ActorScheduler:
    def __init__(self,workers=8):
        self.cv=threading.Condition();self.jobs=set();self.heap=[];self.pending={};self.serial=0
        self.stopping=False;self.active=0;self.peak_active=0
        self.next_stop_check=0
        self.threads=[threading.Thread(target=self.run,name='piratia-actor',daemon=True) for _ in range(workers)]
        for thread in self.threads:thread.start()

    def schedule(self,job,when):
        job.scheduled_at=when
        job.revision+=1;self.serial+=1
        heapq.heappush(self.heap,(when,self.serial,job.revision,job))
        # Wakes replace deadlines. Discard stale generations before they grow
        # with every movement broadcast during a long session.
        if len(self.heap)>max(128,len(self.jobs)*4):
            self.heap=[row for row in self.heap if row[3] in self.jobs and row[2]==row[3].revision]
            heapq.heapify(self.heap)

    def wake(self,job):
        # Reader threads never wait behind a running actor or scheduler lock.
        self.pending[job]=True
        if not self.cv.acquire(blocking=False):return
        try:self.cv.notify()
        finally:self.cv.release()

    def submit(self,steps,source,stop):
        job=Job(steps,source,stop)
        with self.cv:
            if self.stopping:raise RuntimeError('Actor scheduler stopping')
            source.actor_wake=lambda:self.wake(job)
            source.actor_status=lambda:{'workers':len(self.threads),'maximum_parallel_turns':self.peak_active,
                'turns':job.turns,'maximum_turn_seconds':round(job.maximum_turn,6),
                'maximum_ready_wait_seconds':round(job.maximum_ready_wait,6),'world_has_one_turn_owner':True}
            self.jobs.add(job);self.schedule(job,time.monotonic());self.cv.notify()
        job.future.actor_job=job
        return job.future

    def run(self):
        while True:
            with self.cv:
                now=time.monotonic()
                for job in list(self.pending):
                    self.pending.pop(job,None)
                    if job not in self.jobs:continue
                    if job.running:job.woken=True
                    elif job.scheduled_at is None or job.scheduled_at>now:self.schedule(job,now)
                if now>=self.next_stop_check:
                    self.next_stop_check=now+.05
                    for job in self.jobs:
                        if job.stop.is_set() and not job.running and job.deadline>now:self.schedule(job,now)
                job=None
                while self.heap:
                    due,_,revision,candidate=self.heap[0]
                    if candidate not in self.jobs or revision!=candidate.revision or candidate.running:
                        heapq.heappop(self.heap);continue
                    if due>now:break
                    heapq.heappop(self.heap);job=candidate;job.running=True;job.scheduled_at=None
                    job.maximum_ready_wait=max(job.maximum_ready_wait,now-due)
                    self.active+=1;self.peak_active=max(self.peak_active,self.active);break
                if job is None:
                    if self.stopping and not self.jobs:return
                    wait=min(.02,max(0,self.heap[0][0]-now)) if self.heap else .02
                    self.cv.wait(wait);continue
            finished=False;error=None;value=None;started=time.monotonic()
            try:
                if not job.started:
                    job.started=True;job.deadline=job.context.run(next,job.steps)
                else:
                    try:packet=job.source.receive(time.monotonic())
                    except TimeoutError:
                        if time.monotonic()<job.deadline and not job.stop.is_set():packet=None
                        else:
                            job.deadline=job.context.run(job.steps.throw,TimeoutError('Actor receive deadline'))
                            packet=False
                    except Exception as exc:
                        job.deadline=job.context.run(job.steps.throw,exc);packet=False
                    if packet is not None and packet is not False:
                        job.deadline=job.context.run(job.steps.send,packet)
            except StopIteration as result:finished=True;value=result.value
            except BaseException as exc:finished=True;error=exc
            job.turns+=1;job.maximum_turn=max(job.maximum_turn,time.monotonic()-started)
            with self.cv:
                self.active-=1;job.running=False
                if finished:
                    self.jobs.discard(job);self.pending.pop(job,None);job.source.actor_wake=None;job.source.actor_status=None
                else:
                    immediate=job.woken or job.stop.is_set() or not job.source.queue.empty()
                    job.woken=False;self.schedule(job,time.monotonic() if immediate else job.deadline)
                self.cv.notify_all()
            if finished:
                if error is not None:job.future.set_exception(error)
                else:job.future.set_result(value)

    def close(self,timeout=5):
        with self.cv:
            self.stopping=True
            for job in self.jobs:job.stop.set()
            self.cv.notify_all()
        end=time.monotonic()+timeout
        for thread in self.threads:thread.join(max(0,end-time.monotonic()))
        return not any(thread.is_alive() for thread in self.threads)


_scheduler=None
_lock=threading.Lock()
def execute(steps,source,stop,report):
    global _scheduler
    with _lock:
        if _scheduler is None:_scheduler=ActorScheduler()
    future=_scheduler.submit(steps,source,stop)
    try:return future.result()
    finally:
        job=future.actor_job
        report.result['actor_scheduler']={'workers':len(_scheduler.threads),'maximum_parallel_turns':_scheduler.peak_active,
            'turns':job.turns,'maximum_turn_seconds':round(job.maximum_turn,6),
            'maximum_ready_wait_seconds':round(job.maximum_ready_wait,6),'world_has_one_turn_owner':True}

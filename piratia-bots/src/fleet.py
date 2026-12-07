"""Bounded, credential-free live population status shared by the worker threads."""
from collections import Counter
import json
import os
import threading
import time
from pathlib import Path


class Fleet:
    def __init__(self, requested, path):
        self.requested,self.path=requested,Path(path)
        self.rows={}
        self.lock=threading.Lock()
        self.peak=0;self.write_errors=0
        self.connected=0;self.pending={};self.update_deferrals=0
        self.last_snapshot={'requested':requested,'connected':0,'peak_connected':0,'bots':{},'cities':{}};self.snapshot_deferrals=0

    def update(self,index,**values):
        allowed={'gold','xp_per_minute','seconds_without_xp','session_xp_net','position','phase','tactic','connected','map','level','job','body','state','hp','max_hp','moves','attacks','equips','quests','target_job','experience','start_experience','start_level','hunt_style','farm_models'}
        if values.keys()-allowed:raise ValueError('Unsupported population field')
        if not self.lock.acquire(blocking=False):
            # One latest diagnostic row per actor; never wait in its AI/network
            # loop behind a population snapshot. No character state is stored here.
            self.pending[index]=dict(self.pending.get(index,{}),**values)
            self.update_deferrals+=1
            return
        try:
            self._drain()
            self._update(index,values)
        finally:self.lock.release()

    def _update(self,index,values):
        row=self.rows.setdefault(index,{})
        before=bool(row.get('connected'));row.update(values)
        self.connected+=int(bool(row.get('connected')))-int(before)
        self.peak=max(self.peak,self.connected)

    def _drain(self):
        for index in list(self.pending):
            values=self.pending.pop(index,None)
            if values is not None:self._update(index,values)

    def snapshot(self,nonblocking=False):
        if not self.lock.acquire(blocking=not nonblocking):
            self.snapshot_deferrals+=1
            return dict(self.last_snapshot,population_snapshot_deferred=True)
        try:
            self._drain()
            rows={str(i):dict(r) for i,r in self.rows.items()}
            peak=self.peak
        finally:self.lock.release()
        active=[r for r in rows.values() if r.get('connected')]
        result={'updated_unix':int(time.time()),'requested':self.requested,
                'population_update_deferrals':self.update_deferrals,
                'population_snapshot_deferred':False,
                'connected':len(active),'peak_connected':peak,
                'cities':dict(Counter(r.get('map','unknown') for r in active)),
                'phases':dict(Counter(r.get('phase','unknown') for r in active)),
                'tactics':dict(Counter(r.get('tactic','unknown') for r in active)),
                'bodies':dict(Counter(r.get('body',0) for r in active)),
                'levels':dict(Counter(r.get('level',0) for r in active)),
                'actual_professions':dict(Counter(r.get('job') for r in active)),
                'with_profession':sum(type(r.get('job')) is int and r['job']!=0 for r in active),
                'with_progress_this_session':sum((r.get('level') or 0)>(r.get('start_level') or 9999)
                    or (r.get('level')==r.get('start_level') and (r.get('experience') or 0)>(r.get('start_experience') or 0)) for r in active),
                'target_jobs':dict(Counter(r.get('target_job',0) for r in active)), 'bots':rows}
        self.last_snapshot=result
        return result

    def write(self,asynchronous=False):
        data=self.snapshot(nonblocking=asynchronous)
        from diagnostic_io import write_final_snapshot,diagnostic_writer
        data['diagnostic_write_failures']=self.write_errors
        if asynchronous:
            writer=diagnostic_writer(nonblocking=True)
            written=bool(writer and writer.submit(self.path,data,nonblocking=True))
        else:written=write_final_snapshot(self.path,data)
        if not written:self.write_errors+=1
        return data

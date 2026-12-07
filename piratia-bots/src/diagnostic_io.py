"""Best-effort atomic diagnostic snapshots; never suppress identity/state-store errors."""
import json,os,tempfile
from pathlib import Path

def write_snapshot(path,data):
    path=Path(path);temporary=None
    try:
        descriptor,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent);temporary=Path(name)
        with os.fdopen(descriptor,'w',encoding='utf8') as stream:
            # dumps uses the C encoder for compact JSON; dump(indent=2) walks
            # every token in Python and performs thousands of tiny writes.
            # Four hundred periodic reports must not delay world packet handling.
            stream.write(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
        os.replace(temporary,path)
        return True
    except OSError:return False
    finally:
        if temporary is not None:
            try:temporary.unlink(missing_ok=True)
            except OSError:pass


# Only disposable periodic reports use this queue. Identity, credentials,
# character state and learned observations keep their existing persistence.
import collections,threading,time


class DiagnosticWriter:
    def __init__(self,max_paths=1024,max_bytes=64*1024*1024,workers=4,write=write_snapshot):
        self.max_paths,self.max_bytes=max_paths,max_bytes
        self.write=write;self.cv=threading.Condition();self.pending=collections.OrderedDict()
        self.locks={};self.revisions={};self.bytes=0;self.active=0
        self.written=0;self.failures=0;self.coalesced=0;self.rejected=0;self.stopping=False
        self.contention_deferrals=0;self.last_summary={'status_deferred':True,'worker_limit':workers,'game_state_saved_here':False}
        self.threads=[threading.Thread(target=self.run,name='piratia-diagnostics',daemon=True) for _ in range(workers)]
        for thread in self.threads:thread.start()

    def submit(self,path,data,nonblocking=False):
        # Freeze on the AI thread; workers never traverse mutable World/Report
        # structures or inspect inventories while network events change them.
        frozen=json.dumps(data,ensure_ascii=False,separators=(',',':'))
        size=len(frozen.encode('utf8'));path=Path(path)
        if not self.cv.acquire(blocking=not nonblocking):
            self.contention_deferrals+=1;return False
        try:
            if self.stopping or (path not in self.locks and len(self.locks)>=self.max_paths):
                self.rejected+=1;return False
            previous=self.pending.get(path)
            if self.bytes-(previous[2] if previous else 0)+size>self.max_bytes:
                self.rejected+=1;return False
            self.locks.setdefault(path,threading.Lock())
            revision=self.revisions.get(path,0)+1;self.revisions[path]=revision
            if previous:self.bytes-=previous[2];self.coalesced+=1
            self.pending[path]=(revision,frozen,size);self.bytes+=size;self.cv.notify()
        finally:self.cv.release()
        return True

    def run(self):
        while True:
            with self.cv:
                while not self.pending and not self.stopping:self.cv.wait()
                if not self.pending:return
                path,(revision,frozen,size)=self.pending.popitem(last=False)
                self.bytes-=size;self.active+=1;lock=self.locks[path]
            try:
                with lock:
                    with self.cv:current=self.revisions[path]==revision
                    if current:
                        # Decoding is confined to this bounded I/O worker.
                        if self.write(path,json.loads(frozen)):
                            with self.cv:self.written+=1
                        else:
                            with self.cv:self.failures+=1
            except Exception:
                with self.cv:self.failures+=1
            finally:
                with self.cv:self.active-=1;self.cv.notify_all()

    def write_now(self,path,data):
        """Final synchronous report supersedes every older queued generation."""
        path=Path(path)
        with self.cv:
            lock=self.locks.get(path)
            if lock is not None:
                self.revisions[path]=self.revisions.get(path,0)+1
                previous=self.pending.pop(path,None)
                if previous:self.bytes-=previous[2]
        if lock is None:return self.write(path,data)
        with lock:return self.write(path,data)

    def flush(self,timeout=5):
        deadline=time.monotonic()+timeout
        with self.cv:
            while self.pending or self.active:
                remaining=deadline-time.monotonic()
                if remaining<=0:return False
                self.cv.wait(remaining)
        return True

    def close(self,timeout=5):
        with self.cv:self.stopping=True;self.cv.notify_all()
        deadline=time.monotonic()+timeout
        for thread in self.threads:thread.join(max(0,deadline-time.monotonic()))
        return not any(thread.is_alive() for thread in self.threads)

    def summary(self,nonblocking=False):
        if not self.cv.acquire(blocking=not nonblocking):return dict(self.last_summary,status_deferred=True)
        try:
            status={'queued_paths':len(self.pending),'queued_bytes':self.bytes,'active_writes':self.active,
            'written':self.written,'failures':self.failures,'coalesced':self.coalesced,'rejected':self.rejected,
            'contention_deferrals':self.contention_deferrals,
            'worker_limit':len(self.threads),'game_state_saved_here':False}
            self.last_summary=status
            return dict(status)
        finally:self.cv.release()


_writer=None
_writer_lock=threading.Lock()


def diagnostic_writer(nonblocking=False):
    global _writer
    if _writer is not None:return _writer
    if not _writer_lock.acquire(blocking=not nonblocking):return None
    try:
        if _writer is None:_writer=DiagnosticWriter()
        return _writer
    finally:_writer_lock.release()


def write_final_snapshot(path,data):
    if _writer is not None:return _writer.write_now(path,data)
    return write_snapshot(path,data)

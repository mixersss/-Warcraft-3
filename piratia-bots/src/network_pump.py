"""Independent native ping/receive pump; only the AI thread mutates the world.

Never drops or reorders world packets. A bounded overflow reconnects normally
and rebuilds authoritative state, rather than silently losing inventory updates.
"""
import queue,socket,threading,time

class NetworkPump:
    def __init__(self,client,max_packets=4096,max_bytes=2*1024*1024):
        self.client=client;self.queue=queue.Queue(max_packets);self.max_bytes=max_bytes
        self.lock=threading.Lock();self.bytes=0;self.peak_bytes=0;self.frames=0;self.pings=0
        self.error=None;self.stopping=threading.Event();self.thread=None;self.max_age=0
        self.catchup_skips=0
        self.transport=None;self.actor_wake=None;self.actor_status=None
    def start(self):
        self.client.wire.background_reader_active=True
        from classic_wire import Wire
        if isinstance(self.client.wire,Wire) and isinstance(self.client.wire.sock,socket.socket):
            from network_io import POOL
            POOL.attach(self)
            return self
        self.thread=threading.Thread(target=self.run,name='piratia-network',daemon=True);self.thread.start();return self
    def publish(self,command,payload,nonblocking=False,received_at=None):
        if command in (515,537):
            if self.stopping.is_set():return True
            wire=self.client.wire
            if nonblocking and not wire.send_lock.acquire(blocking=False):return False
            try:self.client.service(command,payload);self.pings+=1;self.frames+=1
            finally:
                if nonblocking:wire.send_lock.release()
            return True
        if nonblocking:
            # A suspended consumer must not park a reader serving127 peers.
            q=self.queue
            if not q.mutex.acquire(blocking=False):return False
            try:
                if not self.lock.acquire(blocking=False):return False
                try:
                    if self.bytes+len(payload)>self.max_bytes:raise ConnectionError('Native inbound byte limit exceeded')
                    if q.maxsize and q._qsize()>=q.maxsize:raise ConnectionError('Native inbound packet limit exceeded')
                    was_empty=q._qsize()==0
                    self.bytes+=len(payload);self.peak_bytes=max(self.peak_bytes,self.bytes)
                    q._put((command,payload,time.monotonic() if received_at is None else received_at))
                    q.unfinished_tasks+=1;q.not_empty.notify()
                finally:self.lock.release()
            finally:q.mutex.release()
            self.frames+=1
            if was_empty and self.actor_wake:self.actor_wake()
            return True
        if not self.lock.acquire(blocking=not nonblocking):return False
        try:
            if self.bytes+len(payload)>self.max_bytes:raise ConnectionError('Очередь сетевых событий переполнена; повторный вход для синхронизации')
            self.bytes+=len(payload);self.peak_bytes=max(self.peak_bytes,self.bytes)
        finally:self.lock.release()
        try:self.queue.put_nowait((command,payload,time.monotonic() if received_at is None else received_at))
        except queue.Full:raise ConnectionError('Слишком много необработанных сетевых событий; повторная синхронизация')
        self.frames+=1
        if self.actor_wake:self.actor_wake()
        return True
    def run(self):
        try:
            while not self.stopping.is_set():
                try:command,payload=self.client.wire.receive(time.monotonic()+.5)
                except TimeoutError:
                    if time.monotonic()-self.client.wire.last_send>2:self.client.wire.heartbeat()
                    continue
                self.publish(command,payload)
                if time.monotonic()-self.client.wire.last_send>2:self.client.wire.heartbeat()
        except Exception as error:
            if not self.stopping.is_set():self.error=error
    def receive(self,deadline):
        if self.error:raise self.error
        while True:
            now=time.monotonic()
            if self.transport and self.queue.empty():self.transport.service_if_late(now)
            try:
                command,payload,created=self.queue.get(timeout=max(0,min(.1 if self.transport else .5,deadline-now)))
                break
            except queue.Empty:
                if self.error:raise self.error
                if time.monotonic()>=deadline:raise TimeoutError('No queued game event')
        with self.lock:self.bytes-=len(payload)
        self.max_age=max(self.max_age,time.monotonic()-created)
        return command,payload
    def close(self):
        self.stopping.set()
        if self.transport:
            self.transport.close();return
        if self.thread:self.thread.join(.8)
        if self.thread and self.thread.is_alive():
            try:self.client.wire.sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            self.thread.join(.3)
        self.client.wire.background_reader_active=False
    def delivery_pending(self):
        t=self.transport
        return bool(t and not t.closed.is_set() and t.queued_bytes>0)
    def backlogged(self,now=None):
        now=time.monotonic() if now is None else now
        with self.queue.mutex:
            oldest=self.queue.queue[0][2] if self.queue.queue else now
            count=len(self.queue.queue)
        unpublished=self.transport.unpublished if self.transport else None
        if unpublished:oldest=min(oldest,unpublished[2])
        return count>=256 or now-oldest>=2 or self.buffered_input_ready()
    def buffered_input_ready(self):
        return bool(self.transport and not self.transport.closed.is_set() and
                    (self.transport.unpublished is not None or self.transport.buffered_frame_ready()))
    def decision_backlogged(self,now=None):
        # Ready young broadcasts warrant more draining, not an indefinite veto
        # on attacks/heals. Old ordered input must still catch up before policy.
        now=time.monotonic() if now is None else now
        with self.queue.mutex:
            if self.queue.queue and now-self.queue.queue[0][2]>=2:return True
        t=self.transport
        if t and t.unpublished and now-t.unpublished[2]>=2:return True
        return bool(t and t.buffered_frame_ready() and now-t.input_stamp(now)>=2)
    def summary(self):
        now=time.monotonic()
        with self.queue.mutex:
            oldest=self.queue.queue[0][2] if self.queue.queue else now
        return {'enabled':True,'actor_scheduler':self.actor_status() if self.actor_status else None,'transport':self.transport.summary() if self.transport else {'mode':'dedicated_reader'},'catchup_decisions_skipped':self.catchup_skips,'decision_input_backlogged':self.decision_backlogged(now),'received_frames':self.frames,'ping_answers':self.pings,'queued_events':self.queue.qsize(),
                'queued_bytes':self.bytes,'peak_queued_bytes':self.peak_bytes,'maximum_event_age_seconds':round(self.max_age,3),
                'oldest_queued_event_age_seconds':round(max(0,now-oldest),3),
                'error_type':type(self.error).__name__ if self.error else None,'world_modified_only_by_ai_thread':True}

def start_pump(client):
    previous=getattr(client,'_network_pump',None)
    if isinstance(previous,NetworkPump) and not previous.stopping.is_set():return previous
    if not isinstance(getattr(getattr(client,'wire',None),'sock',None),socket.socket):return None
    pump=NetworkPump(client).start();client._network_pump=pump
    return pump

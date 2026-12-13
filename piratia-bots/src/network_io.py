"""Bounded shared socket I/O for entered native clients; AI alone applies world packets.

At most128 sockets per selector keeps Windows select below FD_SETSIZE. Native
frames/ciphers remain per connection and ordered; partial encrypted writes are
never discarded or retried on the same stream after an error.
"""
from collections import deque
import queue
import selectors
import socket
import threading
import time

MAX_SOCKETS=128
MAX_OUT_BYTES=256*1024
MAX_OUT_FRAMES=256
WRITE_DEADLINE=10.0 # Actual socket backpressure without progress, not queue age.
CLOSE_DEADLINE=2.0
REGISTER_TIMEOUT=10.0
DECODE_FRAME_LIMIT=128
DECODE_CPU_QUANTUM=.004
DECODE_WALL_LIMIT=.008
READ_QUANTUM=.004
READER_FALLBACK_AFTER=.10


class DeliveryReceipt:
    def __init__(self):self.delivered_at=None


class Transport:
    def __init__(self,pump,group):
        self.pump=pump;self.wire=pump.client.wire;self.group=group
        self.clock=time.monotonic
        self.out=deque();self.current=None;self.offset=0;self.queued_bytes=0
        self.previous_timeout=self.wire.sock.gettimeout();self.mask=selectors.EVENT_READ
        self.closed=threading.Event();self.ready=threading.Event();self.closing=None;self.registration_wait=0
        self.writes=0;self.bytes_written=0;self.peak_queued_bytes=0;self.maximum_write_delay=0
        self.unpublished=None;self.last_service=None;self.maximum_service_gap=0
        self.write_blocked_since=None;self.write_would_block=0
        self.scheduled_late_writes=0;self.failure_reason=None
        self.receipts=deque();self.maximum_decode_seconds=0;self.decode_yields=0
        self.read_lock=threading.Lock();self.direct_flushes=0;self.fallback_reads=0
        self.local_ready=False;self.attached_at=time.monotonic()
        self.actor_buffer_drains=0
        self.inbound_segments=deque();self.inbound_tracked=0

    def track_input(self,now):
        # Account for bytes already present when attaching the native wire.
        missing=len(self.wire.buffer)-self.inbound_tracked
        if missing>0:
            self.inbound_segments.append((missing,now));self.inbound_tracked+=missing

    def consume_input(self,count):
        self.inbound_tracked-=count
        while count and self.inbound_segments:
            size,stamp=self.inbound_segments.popleft()
            used=min(size,count);count-=used
            if used<size:self.inbound_segments.appendleft((size-used,stamp))

    def input_stamp(self,now):
        try:return self.inbound_segments[0][1]
        except IndexError:return now

    def buffered_frame_ready(self):
        buffer=self.wire.buffer
        return len(buffer)>=2 and int.from_bytes(buffer[:2],'big')<=len(buffer)

    def flush(self):
        # Wire owns the per-connection RLock here. Never wait for the shared
        # selector to send an already-encrypted command to a writable socket.
        if not (self.local_ready or self.ready.is_set()) or self.closed.is_set():return
        try:self.group.write(self);self.direct_flushes+=1
        except Exception as error:
            self.pump.error=error
            raise

    def service_if_late(self,now):
        if self.closed.is_set() or not (self.local_ready or self.ready.is_set()) or self.pump.stopping.is_set():return False
        # Maintenance timestamps do not mean buffered packets were decoded.
        # The actor can consume ready bytes even while its shared reader is fresh.
        if self.buffered_frame_ready() or self.unpublished:
            self.actor_buffer_drains+=1
            try:return self.group.decode(self)
            except Exception as error:
                self.pump.error=error
                raise
        if self.last_service is not None and now-self.last_service<READER_FALLBACK_AFTER:return False
        self.fallback_reads+=1
        try:
            self.group.write(self)
            self.group.read(self)
        except Exception as error:
            self.pump.error=error
            raise
        return True

    def enqueue(self,packet):
        # Called inside Wire.send_lock, including pings and keepalive frames.
        if self.closed.is_set() or self.pump.error:raise ConnectionError('Native socket transport closed')
        if self.closing is not None:raise ConnectionError('Native socket transport stopping')
        if self.queued_bytes+len(packet)>MAX_OUT_BYTES or len(self.out)>=MAX_OUT_FRAMES:
            self.pump.error=ConnectionError('Native outbound queue overflow; reconnect without losing cipher order')
            raise self.pump.error
        receipt=DeliveryReceipt();self.receipts.append(receipt)
        self.out.append((self.clock(),bytes(packet)));self.queued_bytes+=len(packet)
        self.peak_queued_bytes=max(self.peak_queued_bytes,self.queued_bytes)
        return receipt

    def summary(self):
        return {'mode':'shared_selector','socket_limit_per_reader':MAX_SOCKETS,
                'queued_write_bytes':self.queued_bytes,'queued_write_frames':len(self.out)+int(self.current is not None),
                'completed_frame_writes':self.writes,'bytes_written':self.bytes_written,
                'peak_queued_write_bytes':self.peak_queued_bytes,
                'maximum_write_delay_seconds':round(self.maximum_write_delay,6),
                'maximum_service_gap_seconds':round(self.maximum_service_gap,6),
                'unpublished_packets':int(self.unpublished is not None),
                'read_paused_for_consumer':self.unpublished is not None,
                'buffered_inbound_bytes':len(self.wire.buffer),
                'expected_inbound_frame_bytes':int.from_bytes(self.wire.buffer[:2],'big') if len(self.wire.buffer)>=2 else None,
                'socket_write_would_block':self.write_would_block,
                'scheduled_late_frame_writes':self.scheduled_late_writes,
                'maximum_decode_slice_seconds':round(self.maximum_decode_seconds,6),
                'decode_budget_yields':self.decode_yields,
                'direct_nonblocking_flushes':self.direct_flushes,
                'actor_read_fallbacks':self.fallback_reads,
                'actor_buffer_drains':self.actor_buffer_drains,
                'oldest_buffered_event_age_seconds':round(max(0,time.monotonic()-self.input_stamp(time.monotonic())),3) if self.wire.buffer else 0,
                'socket_nonblocking':self.wire.sock.gettimeout()==0,
                'reader_phase':getattr(self.group,'phase',None),
                'reader_phase_age_seconds':round(max(0,time.monotonic()-getattr(self.group,'phase_at',time.monotonic())),6),
                'failure_reason':self.failure_reason,
                'reader_thread_count':len(self.group.pool.groups),'world_updates_applied_here':False,
                'registration_wait_seconds':round(self.registration_wait,6),
                'actor_io_ready':self.local_ready and not self.closed.is_set(),
                'registered':self.ready.is_set() and not self.closed.is_set()}

    def close(self):
        if self.closed.is_set():return
        self.group.control.put(('close',self))
        if not self.closed.wait(3):
            self.pump.error=ConnectionError('Timed out closing native socket transport')
            try:self.wire.sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
            self.closed.wait(1)


class IOGroup:
    def __init__(self,pool):
        self.pool=pool;self.reserved=0;self.selector=selectors.DefaultSelector()
        self.control=queue.SimpleQueue();self.channels={}
        self.decode_cursor=0;self.event_cursor=0
        self.phase='starting';self.phase_at=time.monotonic()
        self.thread=threading.Thread(target=self.run,name='piratia-network-group',daemon=True)
        self.thread.start()

    def finish(self,t,error=None):
        if t.closed.is_set():return
        if error is not None:t.pump.error=error
        if not t.read_lock.acquire(blocking=False):return
        if not t.wire.send_lock.acquire(blocking=False):t.read_lock.release();return
        try:self.finish_locked(t,error)
        finally:t.wire.send_lock.release();t.read_lock.release()

    def finish_locked(self,t,error=None):
        if t.closed.is_set():return
        if error is not None:
            t.pump.error=error
            t.failure_reason=('socket_write_stalled' if 'socket write made no progress' in str(error)
                              else 'inbound_queue_limit' if 'inbound' in str(error)
                              else 'outbound_queue_limit' if 'outbound queue overflow' in str(error)
                              else 'peer_closed' if 'Server closed connection' in str(error)
                              else 'transport_error')
            # A partial/stateful frame cannot be skipped on a live stream.
            try:t.wire.sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        try:self.selector.unregister(t.wire.sock)
        except (KeyError,ValueError,OSError):pass
        self.channels.pop(id(t),None)
        t.wire.frame_sink=None;t.wire.background_reader_active=False
        try:t.wire.sock.settimeout(t.previous_timeout)
        except OSError:pass
        # A reader must not wait behind another connection's pool allocation.
        self.pool.releases.put(self)
        t.closed.set();t.ready.set()

    def commands(self):
        for _ in range(256):
            try:kind,t=self.control.get_nowait()
            except queue.Empty:return
            if kind=='add':
                try:
                    if t.closed.is_set():continue
                    if t.pump.stopping.is_set():self.finish(t);continue
                    t.wire.sock.setblocking(False)
                    try:old=self.selector.get_key(t.wire.sock).data
                    except KeyError:old=None
                    if old is not None and old is not t:
                        if old.closed.is_set():
                            self.selector.unregister(t.wire.sock);self.channels.pop(id(old),None)
                        elif old.wire.sock.fileno()<0 or old.pump.stopping.is_set():
                            self.finish(old)
                            if not old.closed.is_set():self.control.put(('add',t));continue
                        else:raise ConnectionError('Native socket already belongs to a live transport')
                    self.selector.register(t.wire.sock,selectors.EVENT_READ,t)
                    self.channels[id(t)]=t;t.registration_wait=time.monotonic()-t.attached_at;t.ready.set()
                except Exception as error:self.finish(t,error)
            elif kind=='discard':self.finish(t,t.pump.error)
            elif not t.closed.is_set() and t.closing is None:t.closing=time.monotonic()+CLOSE_DEADLINE

    def write(self,t):
        # Never park all sockets behind one actor's send lock or slow peer.
        if not t.wire.send_lock.acquire(blocking=False):return
        try:
            if isinstance(t.wire.sock,socket.socket) and t.wire.sock.gettimeout()!=0:
                raise ConnectionError('Native transport lost nonblocking socket mode')
            for _ in range(32):
                if t.current is None:
                    if not t.out:return
                    t.current=t.out.popleft();t.offset=0
                stamp,packet=t.current
                try:sent=t.wire.sock.send(memoryview(packet)[t.offset:])
                except BlockingIOError:
                    now=t.clock();t.write_would_block+=1
                    if t.write_blocked_since is None:t.write_blocked_since=now
                    if now-t.write_blocked_since>=WRITE_DEADLINE:raise ConnectionError('Native socket write made no progress')
                    return
                except InterruptedError:return
                if not sent:raise ConnectionError('Native socket stopped accepting writes')
                t.write_blocked_since=None
                t.offset+=sent;t.bytes_written+=sent
                if t.offset<len(packet):return
                t.queued_bytes-=len(packet);t.writes+=1
                completed=t.clock()
                if t.receipts:t.receipts.popleft().delivered_at=completed
                delay=completed-stamp
                t.maximum_write_delay=max(t.maximum_write_delay,delay)
                if delay>2:t.scheduled_late_writes+=1
                t.current=None;t.offset=0
        finally:t.wire.send_lock.release()

    def decode(self,t):
        if not t.read_lock.acquire(blocking=False):return False
        try:
            if t.closed.is_set():return False
            return self.decode_locked(t)
        finally:t.read_lock.release()

    def read(self,t):
        # The actor can service its own delayed reader, but the complete
        # recv->buffer->decrypt->publish operation has exactly one owner.
        if not t.read_lock.acquire(blocking=False):return False
        try:
            if t.closed.is_set() or t.wire.sock.gettimeout()!=0:return False
            if t.unpublished or len(t.wire.buffer)>=2:
                if self.decode_locked(t) or t.unpublished:return True
            try:data=t.wire.sock.recv(65536)
            except (BlockingIOError,InterruptedError):return False
            if not data:raise ConnectionError('Server closed connection')
            now=time.monotonic();t.track_input(now)
            t.wire.last_receive_at=now;t.wire.buffer.extend(data)
            t.inbound_segments.append((len(data),now));t.inbound_tracked+=len(data)
            return self.decode_locked(t)
        finally:t.read_lock.release()

    def decode_locked(self,t):
        # receive(now) only consumes complete already-buffered classic frames;
        # an incomplete frame times out before any socket read/select call.
        started=time.monotonic();cpu_started=time.thread_time()
        t.track_input(started)
        try:
            if t.unpublished:
                command,payload,stamp=t.unpublished
                if not t.pump.publish(command,payload,nonblocking=True,received_at=stamp):return False
                t.unpublished=None
            for _ in range(DECODE_FRAME_LIMIT):
                stamp=t.input_stamp(time.monotonic());before=len(t.wire.buffer)
                try:command,payload=t.wire.receive(time.monotonic())
                except TimeoutError:return False
                finally:t.consume_input(before-len(t.wire.buffer))
                if not t.pump.publish(command,payload,nonblocking=True,received_at=stamp):
                    t.unpublished=(command,payload,stamp);return False
                if time.thread_time()-cpu_started>=DECODE_CPU_QUANTUM or time.monotonic()-started>=DECODE_WALL_LIMIT:break
            t.decode_yields+=1
            return True
        finally:t.maximum_decode_seconds=max(t.maximum_decode_seconds,time.monotonic()-started)

    def flush_writes(self):
        # All actors' commands precede the next inbound burst. A busy peer's
        # backlog must not delay another actor's attack, heal or NPC selection.
        for t in list(self.channels.values()):
            if t.closed.is_set() or not (t.current or t.out):continue
            try:self.write(t)
            except Exception as error:self.finish(t,error)

    def maintain(self,t,now):
        if t.last_service is not None:t.maximum_service_gap=max(t.maximum_service_gap,now-t.last_service)
        t.last_service=now
        if t.pump.error:raise t.pump.error
        if t.closing is not None:
            if not t.out and t.current is None:self.finish(t);return False
            if now>=t.closing:raise ConnectionError('Native pending write did not finish before logout')
        elif now-t.wire.last_send>2 and t.wire.send_lock.acquire(blocking=False):
            try:t.wire.heartbeat()
            finally:t.wire.send_lock.release()
        oldest=t.current or (t.out[0] if t.out else None)
        if t.write_blocked_since is not None and now-t.write_blocked_since>=WRITE_DEADLINE:
            raise ConnectionError('Native socket write made no progress')
        # Stop reading this socket while its consumer lock is busy. Keep the
        # already-decrypted packet and bounded Wire buffer; TCP backpressure
        # must replace unbounded buffering or a permanently readable busy loop.
        mask=(0 if t.unpublished else selectors.EVENT_READ) | (selectors.EVENT_WRITE if oldest else 0)
        if mask!=t.mask:
            if mask==0:self.selector.unregister(t.wire.sock)
            elif t.mask==0:self.selector.register(t.wire.sock,mask,t)
            else:self.selector.modify(t.wire.sock,mask,t)
            t.mask=mask
        return True

    def run(self):
        while True:
            self.phase='commands';self.phase_at=time.monotonic()
            self.commands();pending=False;now=time.monotonic()
            if not self.channels:
                time.sleep(.02);continue # Windows select rejects an empty fd set.
            self.phase='maintenance';self.phase_at=time.monotonic()
            for t in list(self.channels.values()):
                try:
                    if not self.maintain(t,now):continue
                except Exception as error:self.finish(t,error)
            self.phase='writes';self.phase_at=time.monotonic();self.flush_writes()
            # Rotate buffered readers and bound aggregate decoding, not merely
            # frames per socket (128*64 frames previously preceded writes).
            self.phase='buffered_decode';self.phase_at=time.monotonic()
            channels=list(self.channels.values());started=time.monotonic()
            for offset in range(len(channels)):
                index=(self.decode_cursor+offset)%len(channels);t=channels[index]
                if t.unpublished or len(t.wire.buffer)>=2:
                    try:pending=self.decode(t) or pending
                    except Exception as error:self.finish(t,error)
                if time.monotonic()-started>=READ_QUANTUM:
                    self.decode_cursor=(index+1)%len(channels);pending=True;break
            if not self.selector.get_map():
                time.sleep(.02);continue
            self.phase='select';self.phase_at=time.monotonic()
            try:events=self.selector.select(0 if pending else .02)
            except (OSError,ValueError) as error:
                broken=[t for t in self.channels.values() if t.wire.sock.fileno()<0]
                for t in broken or list(self.channels.values()):self.finish(t,error)
                continue
            self.phase='event_writes';self.phase_at=time.monotonic()
            for key,mask in events:
                t=key.data
                if not t.closed.is_set() and mask & selectors.EVENT_WRITE:
                    try:self.write(t)
                    except Exception as error:self.finish(t,error)
            self.phase='event_reads';self.phase_at=time.monotonic();started=time.monotonic()
            for offset in range(len(events)):
                index=(self.event_cursor+offset)%len(events);key,mask=events[index]
                t=key.data
                if t.closed.is_set():continue
                if time.monotonic()-started>=READ_QUANTUM:
                    self.event_cursor=index;break
                try:
                    if mask & selectors.EVENT_READ and t.unpublished is None:
                        self.read(t)
                except Exception as error:self.finish(t,error)


class IOPool:
    def __init__(self):self.lock=threading.Lock();self.groups=[];self.releases=queue.SimpleQueue()
    def attach(self,pump):
        with self.lock:
            while True:
                try:released=self.releases.get_nowait()
                except queue.Empty:break
                released.reserved-=1
            group=next((g for g in self.groups if g.reserved<MAX_SOCKETS),None)
            if group is None:group=IOGroup(self);self.groups.append(group)
            group.reserved+=1
        t=Transport(pump,group);pump.transport=t;pump.thread=group.thread
        # Native actor I/O is usable before the optional shared selector catches
        # up. A delayed registration must not abort an already-entered client.
        try:t.wire.sock.setblocking(False)
        except Exception as error:
            pump.error=error;group.control.put(('discard',t));raise
        t.local_ready=True;pump.client.wire.frame_sink=t
        group.control.put(('add',t))
        if pump.error:raise pump.error
        return t


POOL=IOPool()

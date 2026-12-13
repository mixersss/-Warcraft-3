"""Recover a silent transport after own actions; idle listening alone is not an error."""
class ConnectionWatchdog:
    def __init__(self):
        self.received=None;self.action_baseline=0;self.silence=0;self.reason=''
        self.buffer_signature=None;self.buffer_since=None;self.buffer_wait=0
        self.buffer_bytes=0;self.expected_bytes=None;self.complete_frame=False
    def expired(self,now,wire,action_count):
        received=getattr(wire,'last_receive_at',None)
        if type(received) not in (int,float):return False
        if received!=self.received:self.received=received;self.action_baseline=action_count
        self.silence=max(0,now-received)
        buffer=getattr(wire,'buffer',b'')
        self.buffer_bytes=len(buffer);self.expected_bytes=int.from_bytes(buffer[:2],'big') if len(buffer)>=2 else None
        self.complete_frame=bool(self.expected_bytes and self.expected_bytes<=self.buffer_bytes)
        signature=(received,self.buffer_bytes,bytes(buffer[:2]))
        if signature!=self.buffer_signature:
            self.buffer_signature=signature;self.buffer_since=now
        self.buffer_wait=max(0,now-self.buffer_since)
        if self.silence<120 or action_count-self.action_baseline<2:return False
        if buffer:
            # A complete frame belongs to the decoder. A progressing partial
            # frame gets its own grace; an unchanged fragment is not progress
            # forever. Never discard bytes or restart a cipher in place.
            if self.complete_frame or self.buffer_wait<120:return False
            self.reason='незавершённый сетевой пакет не продвигается 120секунд после игровых действий; требуется обычное переподключение'
            return True
        self.reason='120секунд без входящих байтов после игровых действий; требуется обычное переподключение'
        return True
    def summary(self):return {'seconds_without_received_bytes':round(self.silence,1),'reason':self.reason,'minimum_silence_seconds':120,'minimum_new_actions':2,'buffered_frame_bytes':self.buffer_bytes,'expected_frame_bytes':self.expected_bytes,'complete_frame_available':self.complete_frame,'seconds_without_buffer_progress':round(self.buffer_wait,1),'position_or_inventory_not_fabricated':True}

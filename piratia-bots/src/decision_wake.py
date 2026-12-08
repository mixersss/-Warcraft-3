"""Wake from own confirmed changes, not other players' movement broadcasts."""


class DecisionWake:
    def __init__(self):
        self.seen=None;self.pending=False;self.next_wake=0;self.wakes=0

    def observe(self,world,now):
        signature=tuple(getattr(world,key,0) for key in
            ('own_action_revision','look_revision','pose_revision','own_states_revision','stop_revision'))
        if self.seen is not None and signature!=self.seen:self.pending=True
        self.seen=signature
        if not self.pending or now<self.next_wake:return False
        self.pending=False;self.next_wake=now+.15;self.wakes+=1
        return True

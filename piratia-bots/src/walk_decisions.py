"""Cheap continuation of a real, healthy walk; combat and changed own state wake full policy."""
import math


class WalkDecisions:
    def __init__(self):self.signature=None;self.until=0;self.skips=0

    @staticmethod
    def state(policy):
        w=policy.world;own=w.own
        if not own:return None
        details=tuple((k,v.get('identity'),v.get('endurance'),v.get('energy'),v.get('valid'),tuple(v.get('parameters',())))
                      for k,v in sorted(own.equipment_details.items()))
        return (w.map,tuple(own.values.get(k) for k in (0,1,2,4,7,8,15,31,32,44)),
                tuple(sorted(w.bag.items())),details,getattr(w,'own_states_revision',0),getattr(w,'items_revision',0),
                getattr(w,'default_skill_updates',0),
                tuple((k,v.get('level'),v.get('state')) for k,v in sorted(w.skills.items())))

    def record(self,policy,now):
        if policy.target or policy.last_sent_kind!=1 or not policy.move_goal:
            self.signature=None;self.until=0;return
        self.signature=self.state(policy);self.until=now+3

    def continue_walk(self,policy,now):
        w=policy.world;own=w.own
        if (not policy.fast_progression or now>=self.until or not own or not own.alive
                or policy.target or policy.pending_action or policy.resting or policy.stuck>=5
                or policy.transaction_busy() or w.map!=policy.nav.map
                or not policy.move_goal or policy.last_sent_kind!=1 or not policy.action_open
                or policy.move_map!=w.map or w.move_state!=0 or w.move_packet_number!=policy.move_packet
                or own.values.get(1,0)<own.values.get(31,1)*.85
                or policy.acknowledged_move_deadline()-now<=1.5):return False
        if any(getattr(f,'context',None) or getattr(f,'pending',None) for f in
               (policy.town,policy.vendor,policy.petcare,policy.equipment,policy.skills,policy.chests,policy.repair) if f):return False
        if not policy.progress_monitor.protecting_native_walk or self.state(policy)!=self.signature:return False
        point=policy.position(now)
        for e in w.entities.values():
            if e.control==5 and e.alive and math.dist(point,e.position)<=2500:
                mob=policy.mob_knowledge.get(e.model) if policy.mob_knowledge else None
                if mob is None or mob.get('territory')==0:return False
        policy.observe_movement(now)
        if policy.stuck>=5:return False
        self.skips+=1;return True

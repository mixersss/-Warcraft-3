"""Late movement ACKs must not cause self-cancellation and shop oscillation."""
import struct,copy,unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import test_coordination
import test_alpha124
from world import Entity

class Movement126(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def make(self):
  w,p=test_coordination.CohortCombatTests().policy(monsters=0)
  p.fast_progression=True;p.move_to((223550,278650),100,use_portals=False)
  return w,p,(223550,278650)
 def test_no_ack_for_eight_seconds_keeps_one_request_and_no_end_action(self):
  w,p,goal=self.make();number=p.move_packet
  for now in (100.7,102,105,108):self.assertTrue(p.move_to(goal,now,use_portals=False))
  self.assertEqual(p.move_packet,number);self.assertEqual(p.moves,1);self.assertEqual(p.end_action_requests,0);self.assertEqual(p.stuck,0)
 def test_stale_ack_revision_cannot_trigger_another_replacement(self):
  w,p,goal=self.make();w.move_revision+=1;w.move_packet_number=p.move_packet-1
  p.move_to(goal,108,use_portals=False)
  self.assertEqual(p.moves,1);self.assertEqual(p.end_action_requests,0)
 def test_late_matching_native_ack_releases_wait_and_actual_stop_allows_next_leg(self):
  w,p,goal=self.make();number=p.move_packet;points=p.sent_move_points
  raw=b''.join(struct.pack('<ii',*q) for q in points)
  with patch('world.time.monotonic',return_value=108):
   w.observe(508,struct.pack('>IIBHH',w.own_id,number,1,0,len(raw))+raw)
  self.assertFalse(p.awaiting_move_ack(108));self.assertEqual(w.move_packet_number,number)
  point=points[-1];raw=struct.pack('<iiii',*point,*point)
  w.observe(508,struct.pack('>IIBHHH',w.own_id,number,1,1,1,len(raw))+raw)
  p.move_to((point[0]+300,point[1]),110,use_portals=False)
  self.assertEqual(p.moves,2);self.assertEqual(p.end_action_requests,0)
 def test_unanswered_wait_is_bounded_and_does_not_invent_coordinates(self):
  w,p,goal=self.make();before=w.own.position
  self.assertTrue(p.awaiting_move_ack(129));self.assertFalse(p.awaiting_move_ack(131))
  self.assertEqual(w.own.position,before)
 def test_changed_urgent_destination_can_interrupt_pending_walk(self):
  w,p,goal=self.make();p.move_to((223450,279200),102,use_portals=False)
  self.assertEqual(p.end_action_requests,1);self.assertIsNotNone(p.pending_action)

class Shop126(unittest.TestCase):
 def make(self):
  w,t,p,shops=test_alpha124.Supply124Tests().make()
  w.own.x,w.own.y=shops[0]['position'];t.npcs=None;t.choose_want=lambda:(767,1)
  t.nearby_maintenance=lambda *args:None;t.nearby_fairy_fruit=lambda *args:None;t.nearby_xp_boost=lambda *args:None
  p.move_to=Mock(return_value=True);p.send=Mock()
  return w,t,p,shops
 def test_missing_npc_waits_without_small_moves_then_releases_shop(self):
  w,t,p,shops=self.make()
  self.assertTrue(t.tick(100,p,True));self.assertTrue(t.tick(105,p,True))
  p.move_to.assert_not_called();p.send.assert_not_called()
  self.assertFalse(t.tick(108,p,True));self.assertIsNone(t.wanted)
  self.assertEqual(t.next_shop,408);self.assertIn(t.supplier_key(shops[0]),t.failed_suppliers)
 def test_real_npc_appearing_during_wait_gets_talk_request(self):
  w,t,p,shops=self.make();t.tick(100,p,True)
  w.entities[999]=Entity(75,999,44,2,1,*w.own.position,0,{1:100})
  self.assertTrue(t.tick(102,p,True));p.send.assert_called_once();p.move_to.assert_not_called();self.assertEqual(t.context[0],999)
 def test_required_ticket_outranks_a_funded_equipment_goal(self):
  w,t,p,shops=test_alpha124.Supply124Tests().make()
  t.hunt_travel=SimpleNamespace(plan={'kind':'ticket'},purchase_goals=lambda:[(4602,1,'required travel')])
  t.gear.upgrade=lambda own,identity,free:(1000000 if identity==767 else 1,None)
  self.assertEqual(t.plan_supplies(100,p)['item'],4602)

if __name__=='__main__':unittest.main()

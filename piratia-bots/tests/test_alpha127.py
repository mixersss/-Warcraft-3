"""Healthy armed actors must hunt before optional cross-city procurement."""
import unittest
from types import SimpleNamespace
import test_alpha124
import test_alpha43

class Remote127(unittest.TestCase):
 def make(self):
  w,t,p,shops=test_alpha124.Supply124Tests().make()
  t.npcs.shops=lambda name:shops if name=='magicsea' else []
  p.fast_progression=True;p.learning=SimpleNamespace(session_gain=0)
  p.travel.portals={'nodes':[{'map':'garner','position':(650,550),'routes':[{'map':'magicsea','fare':500,'free_through_level':9,'arrival_cm':(550,550)}]}]}
  return w,t,p,shops
 def test_funded_optional_goal_cannot_start_remote_trip_without_earned_xp(self):
  w,t,p,shops=self.make();before=(w.own.position,w.own.values[8],dict(w.bag))
  self.assertIsNone(t.plan_supplies(100,p));self.assertEqual(t.development.item(),767)
  self.assertEqual((w.own.position,w.own.values[8],w.bag),before)
 def test_native_earned_xp_unlocks_optional_remote_purchase(self):
  w,t,p,shops=self.make();p.learning.session_gain=1
  plan=t.plan_supplies(100,p);self.assertEqual(plan['item'],767);self.assertEqual(plan['map'],'magicsea')
 def test_actual_trip_ticket_stays_available_before_first_kill(self):
  w,t,p,shops=self.make();t.hunt_travel=SimpleNamespace(plan={'kind':'ticket'},purchase_goals=lambda:[(4602,1,'required')])
  self.assertEqual(t.plan_supplies(100,p)['item'],4602)
 def test_urgent_healing_cannot_be_blocked_by_first_xp_requirement(self):
  w,t,p,shops=self.make();w.own.values[1]=100;t.healing_supply_goal=lambda:(1847,6)
  t.critical_items=lambda map_name=None:[767,1847];shops[1]['offers']=[1847]
  self.assertEqual(t.plan_supplies(100,p)['item'],1847)
 def test_missing_primary_class_weapon_can_still_require_another_city(self):
  w,t,p=test_alpha43.ShoppingTests().make(job=5,body=3)
  p.fast_progression=True;p.learning=SimpleNamespace(session_gain=0)
  plan=t.plan_supplies(100,p)
  self.assertEqual(plan['map'],'magicsea');self.assertEqual(t.gear.types[plan['item']],9)

 def test_hungry_fairy_can_get_remote_food_before_first_xp(self):
  w,t,p,shops=self.make();shops[1]['offers']=[2312];t.life.prices[2312]=1000
  t.critical_items=lambda map_name=None:[767,2312]
  t.petcare=SimpleNamespace(needs_food_visit=lambda:True,count=lambda item:0,savings=lambda:0,
       urgent_hunger=lambda:True,purchase_goals=lambda:[(2312,6,'feed')])
  self.assertEqual(t.plan_supplies(100,p)['item'],2312)


class Stream127(unittest.TestCase):
 def make(self,raw=b'x'):
  from connection_watchdog import ConnectionWatchdog
  w=SimpleNamespace(last_receive_at=0,buffer=bytearray(raw));g=ConnectionWatchdog();g.expired(1,w,0)
  return w,g
 def test_stale_single_header_byte_does_not_disable_recovery_forever(self):
  w,g=self.make();self.assertTrue(g.expired(130,w,3));self.assertIn('пакет',g.reason)
  self.assertEqual(w.buffer,bytearray(b'x'))
 def test_partial_body_that_never_completes_expires(self):
  w,g=self.make(b'\x00\x20abc');self.assertTrue(g.expired(130,w,3))
  self.assertEqual(g.summary()['expected_frame_bytes'],32)
 def test_recent_buffer_progress_gets_grace_even_with_old_socket_timestamp(self):
  w,g=self.make();w.buffer.extend(b'y')
  self.assertFalse(g.expired(130,w,3));self.assertTrue(g.expired(251,w,4))
 def test_new_tcp_bytes_reset_silence_and_action_baseline(self):
  w,g=self.make();w.buffer.extend(b'y');w.last_receive_at=125
  self.assertFalse(g.expired(130,w,3));self.assertFalse(g.expired(200,w,10))
 def test_complete_frame_waiting_for_decode_does_not_close_connection(self):
  w,g=self.make(b'\x00\x04ab');self.assertFalse(g.expired(3600,w,100));self.assertTrue(g.complete_frame)
 def test_idle_listener_without_new_game_actions_does_not_reconnect(self):
  w,g=self.make();self.assertFalse(g.expired(3600,w,0))
 def test_short_temporary_delay_does_not_close_socket(self):
  w,g=self.make();self.assertFalse(g.expired(119,w,3))
 def test_real_socket_fragment_times_out_without_consuming_or_dropping_data(self):
  import socket
  a,b=socket.socketpair();a.settimeout(1)
  try:
   b.sendall(b'\x00\x20abc');raw=a.recv(64);w,g=self.make(raw)
   self.assertTrue(g.expired(130,w,3));self.assertEqual(w.buffer,raw)
   b.sendall(b'continued');self.assertEqual(a.recv(64),b'continued')
  finally:a.close();b.close()

if __name__=='__main__':unittest.main()

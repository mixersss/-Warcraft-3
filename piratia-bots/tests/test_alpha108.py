"""An XP watchdog must not cancel native transit or bless stationary ACK loops."""
import struct
import unittest
from unittest.mock import patch
from classic_wire import sequence
import test_alpha76


class TransitWatchdog108Tests(unittest.TestCase):
    def make(self,goal_distance=100000):
        w,p=test_alpha76.Combat76Tests().policy()
        w.own.values.update({0:45,15:1000,44:480})
        p.target=None;p.search_goal=None
        p.move_goal=(w.own.x+goal_distance,w.own.y)
        p.move_map=w.map;p.last_sent_kind=1;p.action_open=True
        p.move_packet=0
        p.progress_monitor.fast_tick(100,p)
        return w,p

    def ack(self,w,p,now,point=None):
        if point is None:point=w.own.position
        p.move_packet+=1;p.move_sent=now;p.action_open=True;p.last_sent_kind=1;p.move_map=w.map
        end=point[0]+2400,point[1]
        packet=struct.pack('>IIBH',w.own_id,p.move_packet,1,0)+sequence(struct.pack('<iiii',*point,*end))
        with patch('world.time.monotonic',return_value=now):w.observe(508,packet)

    def test_native_merchant_approach_without_farm_goal_survives_xp_deadline(self):
        w,p=self.make();x,y=w.own.position
        for now in range(102,303,2):
            x+=300;self.ack(w,p,now,(x,y));p.progress_monitor.fast_tick(now,p)
        self.assertEqual(p.progress_monitor.recoveries,0)
        self.assertTrue(p.progress_monitor.protecting_native_walk)
        self.assertEqual(w.own.values[15],1000)

    def test_real_detour_can_temporarily_increase_straight_distance(self):
        w,p=self.make();x,y=w.own.position
        p.search_goal=p.move_goal;p.search_started=100;p.search_deadline=1000
        for now in range(102,303,2):
            y+=100;self.ack(w,p,now,(x,y));p.progress_monitor.fast_tick(now,p)
        self.assertEqual(p.progress_monitor.recoveries,0)
        self.assertIsNotNone(p.search_goal)

    def test_transit_does_not_reset_or_fabricate_earned_xp_clock(self):
        w,p=self.make();self.ack(w,p,300,(w.own.x+500,w.own.y))
        p.progress_monitor.fast_tick(300,p)
        self.assertEqual(p.progress_monitor.earned_idle_seconds,200)
        self.assertEqual(w.own.values[15],1000)
        self.assertEqual(p.progress_monitor.recoveries,0)

    def test_repeated_accepted_packets_without_native_position_progress_still_recover(self):
        w,p=self.make()
        for now in range(102,303,2):
            self.ack(w,p,now);p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)

    def test_goal_changes_and_packet_resends_do_not_refresh_physical_progress(self):
        w,p=self.make()
        for now in range(102,303,2):
            p.move_goal=(w.own.x+1000+(now%4)*100,w.own.y)
            self.ack(w,p,now);p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)

    def test_physically_moving_circles_have_a_bounded_non_xp_window(self):
        w,p=self.make(goal_distance=1000);x,y=w.own.position
        for now in range(102,403,2):
            self.ack(w,p,now,(x+(120 if now%4==0 else 0),y))
            p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)
        self.assertEqual(p.progress_monitor.earned_idle_seconds,302)

    def test_cancelled_native_action_is_not_protected(self):
        w,p=self.make();self.ack(w,p,300)
        p.cancelled_move_packet=p.move_packet
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_old_accepted_route_past_its_deadline_is_not_protected(self):
        w,p=self.make();self.ack(w,p,101)
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_unmatched_movement_ack_is_not_protected(self):
        w,p=self.make();self.ack(w,p,300);p.move_packet+=1
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_real_new_xp_opens_a_new_bounded_transit_window(self):
        w,p=self.make(goal_distance=1000);self.ack(w,p,101)
        p.progress_monitor.fast_tick(101,p);first=p.progress_monitor.movement_window_started
        w.own.values[15]+=100;self.ack(w,p,120)
        p.progress_monitor.fast_tick(120,p)
        self.assertGreater(p.progress_monitor.movement_window_started,first)
        self.assertEqual(p.progress_monitor.earned_idle_seconds,0)

    def test_completed_long_npc_pause_does_not_spend_the_next_walks_window(self):
        w,p=self.make(goal_distance=1000);self.ack(w,p,101)
        p.progress_monitor.fast_tick(101,p);p.action_open=False
        self.ack(w,p,300);p.progress_monitor.fast_tick(300,p)
        self.assertTrue(p.progress_monitor.protecting_native_walk)
        self.assertEqual(p.progress_monitor.movement_window_started,300)
        self.assertEqual(p.progress_monitor.earned_idle_seconds,200)

    def test_map_change_does_not_reuse_old_map_action(self):
        w,p=self.make();self.ack(w,p,101)
        p.progress_monitor.fast_tick(101,p);w.map='magicsea'
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_native_stop_ends_transit_protection(self):
        w,p=self.make();self.ack(w,p,101)
        self.assertTrue(p.progress_monitor.native_walk_progress(101,p))
        point=w.own.position
        packet=struct.pack('>IIBHH',w.own_id,p.move_packet,1,1,0)+sequence(struct.pack('<ii',*point))
        with patch('world.time.monotonic',return_value=102):w.observe(508,packet)
        self.assertFalse(p.progress_monitor.native_walk_progress(102,p))


if __name__=='__main__':unittest.main()

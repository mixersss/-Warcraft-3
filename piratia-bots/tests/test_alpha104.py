"""Bound the useful hunting window without inventing XP or starving services."""
import unittest
from unittest.mock import Mock
import test_alpha100
import test_alpha76
from farm_plan import HuntLearning


class ProductiveCamp104Tests(unittest.TestCase):
    def make(self):
        world=test_alpha100.world()
        world.own.values.update({0:45,15:1000})
        return world,HuntLearning('productive-camp-104')

    def win(self,w,l,start,end,earned=100):
        l.begin(w,w.entities[456],start)
        w.own.values[15]+=earned
        l.finish(w,end,'win')

    def test_only_real_positive_xp_creates_short_working_window(self):
        w,l=self.make();self.win(w,l,100,110)
        before=dict(w.own.values)
        self.assertTrue(l.productive_camp(w,111));self.assertEqual(w.own.values,before)

    def test_zero_xp_win_does_not_create_productive_camp(self):
        w,l=self.make();self.win(w,l,100,110,earned=0)
        self.assertIsNone(l.earned_camp);self.assertFalse(l.productive_camp(w,111))

    def test_more_rewards_do_not_extend_two_minute_window_indefinitely(self):
        w,l=self.make();self.win(w,l,100,110)
        self.win(w,l,140,150);self.win(w,l,190,210)
        self.assertEqual(l.earned_camp['started'],110)
        self.assertTrue(l.productive_camp(w,229));self.assertFalse(l.productive_camp(w,230))

    def test_no_reward_for_a_minute_releases_errands(self):
        w,l=self.make();self.win(w,l,100,110)
        self.assertTrue(l.productive_camp(w,169));self.assertFalse(l.productive_camp(w,170))

    def test_late_reward_from_previous_map_does_not_pin_new_map(self):
        w,l=self.make();l.begin(w,w.entities[456],100)
        w.map='magicsea';w.own.values[15]+=100;l.finish(w,110,'win')
        self.assertNotEqual(l.earned_camp['map'],w.map);self.assertFalse(l.productive_camp(w,111))

    def test_leaving_actual_camp_releases_window(self):
        w,l=self.make();self.win(w,l,100,110)
        w.own.x+=5001
        self.assertFalse(l.productive_camp(w,111))

    def test_full_bag_and_due_stall_keep_their_existing_priority(self):
        w,p=test_alpha76.Combat76Tests().policy()
        p.learning.productive_camp=Mock(return_value=True);p.local_combat_ready=Mock(return_value=True)
        w.bag_ready=True;w.bag_capacity=len(w.bag)+4
        self.assertFalse(p.hunt_before_errands(111))
        w.bag_capacity=len(w.bag)+10
        p.market=Mock();p.market.sale_due.return_value=True
        self.assertFalse(p.hunt_before_errands(111))

    def test_no_attackable_local_targets_means_no_productive_lock(self):
        w,p=test_alpha76.Combat76Tests().policy()
        w.bag_ready=True;w.bag_capacity=len(w.bag)+10
        p.market=None;p.search_goal=None;p.camp_arrival_until=0;p.hunt_travel=None
        p.learning.last_progress_at=110
        p.learning.productive_camp=Mock(return_value=True)
        p.local_combat_ready=Mock(return_value=False)
        self.assertFalse(p.hunt_before_errands(111))
        p.local_combat_ready.return_value=True
        self.assertTrue(p.hunt_before_errands(111))



class NativeShore104Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from navigation import Navigation
        from pathlib import Path
        cls.nav=Navigation(Path(__file__).resolve().parents[1]/'assets/garner-navigation.json')

    def policy(self):
        import test_alpha26
        w,p,_=test_alpha26.ProfessionSchedulingTests().policy(2)
        w.own.x,w.own.y=220335,278344;p.nav=self.nav
        p.tick(100)
        route=list(p.offmesh_route);self.assertGreater(len(route),1)
        w.move_state=0;w.move_packet_number=p.last_sent_sequence
        w.motion[w.own_id]=(route,100,10000)
        return w,p

    def test_interpolated_dry_endpoint_does_not_clear_native_rescue_clock(self):
        w,p=self.policy();raw=w.own.position
        self.assertFalse(self.nav.needs_recovery(p.position(101)))
        self.assertTrue(self.nav.needs_recovery(raw))
        p.tick(101)
        self.assertEqual(p.offmesh_since,100);self.assertEqual(w.own.position,raw)
        self.assertTrue(p.offmesh_route)

    def test_unconfirmed_escape_still_reaches_minute_fallback(self):
        from escape_plan import EscapePlan,RescueDirectory,RecoveryResync
        w,p=self.policy();raw=w.own.position
        p.escape_plan=EscapePlan('shore-104',RescueDirectory())
        p.tick(101)
        p.pending_action=None # The recovery action exchange has completed.
        w.bag_ready=True # Native inventory snapshot confirms no owned ticket.
        with self.assertRaises(RecoveryResync):p.escape_plan.tick(161,p)
        self.assertEqual(w.own.position,raw);self.assertEqual(p.escape_plan.resyncs,1)


if __name__=='__main__':unittest.main()

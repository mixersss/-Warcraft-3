"""Completed native legs and per-connection cipher cost under 600 sessions."""
import struct
import unittest
from unittest.mock import patch
import classic_crypto as crypto
from classic_wire import sequence
import test_alpha108
from test_alpha96 import reference


class CompletedLeg109Tests(unittest.TestCase):
    def make(self):
        return test_alpha108.TransitWatchdog108Tests().make()

    def arrive(self,w,p,now,point):
        p.move_packet+=1;p.move_sent=now-5;p.move_map=w.map
        p.last_sent_kind=1;p.action_open=True;p.move_endpoint=point
        packet=struct.pack('>IIBHH',w.own_id,p.move_packet,1,1,0)+sequence(struct.pack('<ii',*point))
        with patch('world.time.monotonic',return_value=now):w.observe(508,packet)

    def test_completed_leg_without_search_goal_continues_after_xp_deadline(self):
        w,p=self.make();x,y=w.own.position
        for now in range(105,306,5):
            x+=1000;self.arrive(w,p,now,(x,y));p.progress_monitor.fast_tick(now,p)
        self.assertEqual(p.progress_monitor.recoveries,0)
        self.assertTrue(p.progress_monitor.completed_native_leg)
        self.assertEqual(p.progress_monitor.earned_idle_seconds,205)
        self.assertEqual(w.own.values[15],1000)
        self.assertEqual(p.move_goal,(w.own.x-41000+100000,w.own.y))

    def test_completed_action_may_be_closed_by_its_controller(self):
        w,p=self.make();self.arrive(w,p,300,(w.own.x+1000,w.own.y));p.action_open=False
        p.progress_monitor.fast_tick(300,p)
        self.assertEqual(p.progress_monitor.recoveries,0)
        self.assertTrue(p.progress_monitor.completed_native_leg)

    def test_arrival_proof_expires_without_another_native_coordinate_change(self):
        w,p=self.make();self.arrive(w,p,300,(w.own.x+1000,w.own.y))
        p.progress_monitor.fast_tick(300,p);p.progress_monitor.fast_tick(316,p)
        self.assertEqual(p.progress_monitor.recoveries,1)

    def test_repeated_stop_ack_at_same_position_is_not_progress(self):
        w,p=self.make();point=w.own.position
        for now in range(105,306,5):
            self.arrive(w,p,now,point);p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)

    def test_short_collision_before_requested_endpoint_remains_unprotected(self):
        w,p=self.make();self.arrive(w,p,300,(w.own.x+1000,w.own.y))
        p.move_endpoint=(w.own.x+1000,w.own.y)
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_cancelled_arrival_does_not_override_watchdog(self):
        w,p=self.make();self.arrive(w,p,300,(w.own.x+1000,w.own.y))
        p.cancelled_move_packet=p.move_packet
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_unmatched_old_arrival_does_not_override_watchdog(self):
        w,p=self.make();self.arrive(w,p,300,(w.own.x+1000,w.own.y));p.move_packet+=1
        self.assertFalse(p.progress_monitor.native_walk_progress(300,p))

    def test_circling_with_completed_legs_still_exhausts_movement_window(self):
        w,p=self.make();x,y=w.own.position;p.move_goal=(x+1000,y)
        for now in range(105,306,5):
            self.arrive(w,p,now,(x+1000 if now%10 else x,y));p.progress_monitor.fast_tick(now,p)
        self.assertGreater(p.progress_monitor.recoveries,0)


class SessionCipher109Tests(unittest.TestCase):
    def test_600_bidirectional_streams_build_once_per_direction_despite_cache_eviction(self):
        seed=b'\1\2\3\4';payload=bytes(range(67))
        with patch.object(crypto,'build_packet_b_tables',wraps=crypto.build_packet_b_tables) as build:
            pairs=[(crypto.PacketCipher(seed,i.to_bytes(6,'little')),crypto.PacketCipher(seed,i.to_bytes(6,'little')))
                   for i in range(1,601)]
            for round_number in range(3):
                crypto.packet_b_tables.cache_clear()
                for sender,receiver in pairs:
                    encoded=sender.encrypt(payload)
                    self.assertEqual(receiver.decrypt(encoded),payload)
                self.assertEqual(build.call_count,1200)
        self.assertEqual(len(pairs),600)

    def test_signed_key_bytes_and_stateful_noise_match_independent_reference(self):
        key=bytes.fromhex('83f12a007f92');seed=b'\1\2\3\4'
        sender=crypto.PacketCipher(seed,key);receiver=crypto.PacketCipher(seed,key);noise=crypto.Noise(seed)
        for size in (0,1,7,8,31,32,33,256,1024):
            packet=bytes(i%256 for i in range(size))
            encoded=sender.encrypt(packet)
            self.assertEqual(encoded,reference(noise.transform(packet),key))
            self.assertEqual(receiver.decrypt(encoded),packet)
            self.assertEqual(sender.noise.key,receiver.noise.key)

    def test_lazy_opposite_direction_does_not_share_noise_state(self):
        seed=b'\1\2\3\4';key=b'abcdef';a=crypto.PacketCipher(seed,key);b=crypto.PacketCipher(seed,key)
        self.assertEqual(b.decrypt(a.encrypt(b'first')),b'first')
        self.assertIsNone(a._decrypt_tables);self.assertIsNone(b._encrypt_tables)
        self.assertIsNot(a.noise,b.noise)

    def test_empty_cipher_key_rejected_before_stream_changes(self):
        with self.assertRaises(ValueError):crypto.PacketCipher(b'\1\2\3\4',b'')


if __name__=='__main__':unittest.main()

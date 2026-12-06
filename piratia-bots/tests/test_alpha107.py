"""Runtime quest shutdown preserves loot, NPC professions and economic services."""
from pathlib import Path
import socket
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

import hunter
from coordination import TacticSchedule
from economy import Economy
from headless import Client,Report
from navigation import Navigation
from owner_services import OwnerServices
from classic_wire import string
from town import function_request
import test_alpha76
from test_adventure import role
from test_hunt import enter_packet

ROOT=Path(__file__).resolve().parents[1]


class QuestPolicy107Tests(unittest.TestCase):
    def make(self):
        return test_alpha76.Combat76Tests().policy()

    def test_shutdown_detaches_only_quest_controllers(self):
        w,p=self.make();p.adventure=p.career=p.story=Mock()
        p.owner_services=Mock();p.skills=Mock();p.loot=Mock();p.market=Mock();p.repair=Mock();p.petcare=Mock()
        before=[p.owner_services,p.skills,p.loot,p.market,p.repair,p.petcare]
        p.disable_quests()
        self.assertEqual((p.adventure,p.career,p.story),(None,None,None))
        self.assertEqual([p.owner_services,p.skills,p.loot,p.market,p.repair,p.petcare],before)
        self.assertFalse(p.quests_enabled)

    def test_quest_task_callback_cannot_be_executed_after_shutdown(self):
        w,p=self.make();p.disable_quests();callback=Mock()
        for key in ('adventure','career','story'):
            self.assertFalse(p.task(key,Mock(),callback,100))
        callback.assert_not_called()

    def test_novice_schedule_stays_farm_instead_of_mandatory_quest_mode(self):
        w,p=self.make();w.own.values.update({0:9,4:0})
        p.tactic_schedule=TacticSchedule('hybrid','no-quests107')
        p.disable_quests();p.update_tactic(100)
        self.assertEqual(p.quest_phase,'farm');self.assertEqual(p.tactic_schedule.effective_phase,'farm')
        self.assertFalse(p.optional_quests)

    def test_stale_quest_target_providers_are_ignored(self):
        w,p=self.make();p.disable_quests();p.adventure=p.career=p.story=Mock()
        self.assertEqual(p.quest_models(),set());self.assertFalse(p.wants_story())
        p.adventure.farm.assert_not_called()

    def test_history_time_becomes_progression(self):
        w,p=self.make();w.own.values.update({0:25,4:1})
        e=Economy('no-history107',ROOT/'assets');e.quests_enabled=False;e.cycle=0;e.offset=0
        e.stages=[('history',90),('progression',1710)]
        self.assertEqual(e.phase(w,10),'progression')
        self.assertEqual(e.summary(w,10)['nominal_history_seconds_per_30min'],0)
        e.cycle=None;e.phase(w,20)
        self.assertNotIn('history',dict(e.stages));self.assertEqual(sum(t for _,t in e.stages),1800)

    def test_trade_time_is_not_removed(self):
        w,p=self.make();w.own.values.update({0:45,4:9})
        e=Economy('trade107',ROOT/'assets');e.quests_enabled=False;e.cycle=0;e.offset=0
        e.stages=[('trade',180),('progression',1620)]
        self.assertEqual(e.phase(w,10),'trade')

    def test_first_profession_still_requested_from_owner_npc(self):
        w,p=self.make();w.own.values.update({0:9,4:0})
        p.owner_services=OwnerServices(w,role(1),{'npcs':[]},Mock())
        p.disable_quests()
        self.assertEqual(p.owner_services.need(),('profession',1));self.assertTrue(p.mandatory_work())
        # Missing service metadata must not restore the old foreign quest trainer.
        from city_travel import CityTravel
        p.owner_services=None
        self.assertEqual(CityTravel(w,Mock(),1,role(2)).destination(p),'garner')

    def test_second_profession_uses_normal_npc_function_selection(self):
        w,p=self.make();w.own.values.update({0:40,4:1})
        send=Mock();c=OwnerServices(w,role(1),{'npcs':[]},send)
        p.owner_services=c;p.disable_quests()
        target=role(1)['target_job'];self.assertEqual(c.need(),('profession',target))
        label='Second profession: '+{8:'Champion',9:'Crusader'}[target]
        c.context=(77,'profession',target,108)
        page=struct.pack('>IB',77,1)+string('Trainer')+b'\1'+string(label)
        self.assertTrue(c.observe(802,page,100))
        send.assert_called_once_with(301,function_request(77,1,0))
        self.assertEqual(w.own.values[4],1) # No invented profession confirmation.


class Runtime107Tests(unittest.TestCase):
    def run_runtime(self,map_packet=False):
        a,b=socket.socketpair();r=Report();client=Client(a,r)
        self.addCleanup(a.close);self.addCleanup(b.close)
        client.enter_payload=enter_packet();client.wire.header_size=2
        if map_packet:client.pending_world.append((516,enter_packet()))
        stop=threading.Event();stop.set();captured=[];original=hunter.Hunter.disable_quests
        def disable(p):original(p);captured.append(p)
        with patch.object(hunter.Hunter,'disable_quests',disable),patch('adventure.Adventure') as adventure,patch('career.Career') as career,patch('story.Story') as story:
            hunter.hunt(client,.01,stop,r,Navigation(ROOT/'assets/garner-navigation.json'),tell=lambda text:None,adventure_mode=True)
            adventure.assert_not_called();career.assert_not_called();story.assert_not_called()
        self.assertFalse(r.result['quest_policy']['enabled']);self.assertTrue(captured)
        p=captured[-1]
        self.assertIsNone(p.adventure);self.assertIsNone(p.career);self.assertIsNone(p.story)
        self.assertIsNotNone(p.loot);self.assertEqual(p.tactic,'farm')

    def test_actual_runtime_never_constructs_quest_controllers_but_keeps_loot(self):
        self.run_runtime()

    def test_native_map_arrival_does_not_restore_quest_controller(self):
        self.run_runtime(map_packet=True)


if __name__=='__main__':unittest.main()

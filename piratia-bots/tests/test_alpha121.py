"""Native point casts, confirmed shields and fair command delivery under bursts."""
import copy
import json
import socket
import struct
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from combat_skills import CombatSkills
from hunter import normal_attack
from network_io import DeliveryReceipt,IOGroup,IOPool,Transport
from network_pump import NetworkPump
from headless import Client,Report
from skill_plan import SkillPlan
import test_alpha42 as magic
import test_alpha119 as network
import test_travel58 as travel
import test_coordination

ROOT=Path(__file__).resolve().parents[1]


class Spells121Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):test_coordination.CohortCombatTests.setUpClass()
 def make(self,job=13):
  w,p=magic.MagicTests().make(job)
  w.own.values.update({0:50,2:200,32:200})
  return w,p
 def cast(self,p,skill,target,now=100):
  p.clock=now
  p.emit(normal_attack(p.world.own_id,p.sequence,1,skill,target.identity,target.handle,p.position(now)))
 def body(self,p):
  return [c.args[1] for c in p.send.call_args_list if c.args[0]==6 and c.args[1][8]==2][-1]
 def test_ray_encodes_ground_coordinates_and_retains_logical_victim(self):
  w,p=self.make(16);w.skills[216]=magic.spell()
  target=w.entities[1000];target.x+=300;target.y+=200
  self.cast(p,216,target)
  self.assertEqual(struct.unpack('>Iii',self.body(p)[-12:]),(216,*target.position))
  self.assertEqual(p.last_attack_target,(target.identity,target.handle))
  self.assertEqual(p.combat_skills.last_skill,216)
  self.assertIsNotNone(p.learning.active)
 def test_bolt_keeps_entity_and_handle(self):
  w,p=self.make(16);w.skills[214]=magic.spell();self.cast(p,214,w.entities[1000])
  self.assertEqual(struct.unpack('>III',self.body(p)[-12:]),(214,1000,2000))
 def test_ray_range_does_not_add_monster_radius_to_ground_point(self):
  w,p=self.make(16);target=w.entities[1000];target.radius=350
  self.assertLessEqual(p.combat_skills.reach(216,target),600)
  self.assertGreater(p.combat_skills.reach(214,target),800)
 def test_queued_ray_retargets_current_position_after_native_stop(self):
  w,p=self.make(16);w.skills[216]=magic.spell()
  w.own.equipment[6]=635;w.own.equipment_details[6]={'identity':635,'valid':True,'energy':100}
  target=w.entities[1000];p.action_open=True;p.last_sent_kind=1
  self.cast(p,216,target);self.assertIsNotNone(p.pending_action)
  target.x+=250;target.y+=50;p.clock=102;p.flush_action(102)
  self.assertEqual(struct.unpack('>Iii',self.body(p)[-12:]),(216,*target.position))
 def test_queued_ray_does_not_attack_replaced_handle(self):
  w,p=self.make(16);target=w.entities[1000];p.action_open=True;p.last_sent_kind=1
  self.cast(p,216,target);target.handle+=1;p.clock=102;p.flush_action(102)
  self.assertFalse(any(c.args[0]==6 for c in p.send.call_args_list))
 def test_shields_are_real_self_casts_even_in_city_safe_zone(self):
  w,p=self.make();w.skills[106]=magic.spell(sp=0)
  p.combat_allowed=Mock(return_value=False);p.action_open=True;p.last_sent_kind=1
  self.cast(p,106,w.own);p.clock=102;p.flush_action(102)
  self.assertEqual(struct.unpack('>III',self.body(p)[-12:]),(106,w.own_id,w.own.handle))
  self.assertFalse(w.own_states);self.assertEqual(p.combat_skills.buff_confirmed,0)
 def test_shield_confirmation_never_locally_fabricated(self):
  w,p=self.make();c=p.combat_skills;w.skills[106]=magic.spell(sp=0)
  self.assertEqual(c.maintain(100),106);c.sent(106,100)
  self.assertIsNone(c.maintain(101));self.assertEqual(c.buff_confirmed,0)
  w.apply_states(w.own_id,{83:1})
  self.assertIsNone(c.maintain(102));self.assertEqual(c.buff_confirmed,1)
 def test_active_toggle_shield_is_not_cast_again(self):
  w,p=self.make();w.skills[106]=magic.spell(sp=0);w.own_states[83]=1
  for now in range(100,300):self.assertIsNone(p.combat_skills.maintain(now))
  self.assertEqual(p.combat_skills.requests,0)
 def test_angelic_shield_is_restored_after_native_expiry(self):
  w,p=self.make();w.skills[103]=magic.spell(sp=20);w.own_states[37]=1
  self.assertIsNone(p.combat_skills.maintain(100))
  w.apply_states(w.own_id,{37:0},partial=True)
  self.assertEqual(p.combat_skills.maintain(101),103)
 def test_missing_confirmation_backs_off_without_free_buff_or_cast_flood(self):
  w,p=self.make();c=p.combat_skills;w.skills[106]=magic.spell(sp=0)
  c.sent(106,100);self.assertIsNone(c.maintain(105));self.assertIsNone(c.maintain(119))
  self.assertEqual(c.maintain(120),106);self.assertEqual(c.buff_timeouts,1);self.assertFalse(w.own_states)
 def test_unknown_unready_wrong_class_and_insufficient_sp_do_not_cast(self):
  for job,known,state,sp in ((13,False,1,200),(14,True,1,200),(13,True,0,200),(13,True,1,0)):
   w,p=self.make(job);w.own.values[2]=sp
   if known:w.skills[103]=dict(magic.spell(sp=20),state=state)
   self.assertIsNone(p.combat_skills.maintain(100))
 def test_shield_precedes_combat_and_is_not_selected_as_damage(self):
  w,p=self.make();w.skills[106]=magic.spell(sp=0);p.tick(100)
  self.assertEqual(struct.unpack('>III',self.body(p)[-12:])[0],106)
  self.assertEqual(p.combat_skills.select(100),99)
 def test_cleric_learns_shield_prerequisites_before_resurrection(self):
  w,p=self.make();w.own.values[7]=30
  w.skills={99:magic.spell(level=3),97:magic.spell(level=3),79:magic.spell(level=8),
            80:magic.spell(level=5),116:magic.spell(level=3)}
  w.own.build_id='cleric_spirit'
  plan=SkillPlan(w,{'target_job':13},magic.LIFE)
  self.assertIn((106,1),plan.goals()[:4]);self.assertIn((103,1),plan.goals()[:4])
  steps=plan.next_steps();shield=next(s for s in steps if s['goal_skill']==106)
  self.assertIn(shield['skill'],(116,102,106))
  self.assertEqual(shield['blocker'],'нужна книга')


class Travel121Tests(unittest.TestCase):
 def make(self):
  w,c,p=travel.Travel58Tests().make();c.plan=travel.Travel58Tests().plan(w);c.target_started=100
  return w,c,p
 def test_menu_timeout_starts_when_request_is_written(self):
  w,c,p=self.make();receipt=DeliveryReceipt()
  c.context=dict(c.response_window(100,8,receipt),npc=77,stage='menu')
  self.assertTrue(c.tick(110,p,False));self.assertEqual(c.timeouts,0)
  receipt.delivered_at=111
  self.assertTrue(c.tick(118,p,False));self.assertFalse(c.tick(119,p,False))
  self.assertEqual(c.timeouts,1)
 def test_unwritten_portal_request_has_finite_deadline(self):
  w,c,p=self.make();c.context=dict(c.response_window(100,8,DeliveryReceipt()),npc=77,stage='menu')
  self.assertFalse(c.tick(130,p,False));self.assertIsNone(c.plan)
 def test_queued_ticket_waits_for_actual_action_and_write(self):
  w,c,p=self.make();p.last_sent_sequence=1;p.last_delivery_receipt=None
  state=c.response_window(100,20,policy=p,sequence=3)
  self.assertFalse(c.response_expired(state,125,p))
  receipt=DeliveryReceipt();p.last_sent_sequence=3;p.last_delivery_receipt=receipt
  self.assertFalse(c.response_expired(state,126,p));receipt.delivered_at=127
  self.assertFalse(c.response_expired(state,146,p));self.assertTrue(c.response_expired(state,147,p))
 def test_all_islands_require_native_position_and_payment(self):
  data=json.loads((ROOT/'assets/hunting-travel58.json').read_text())
  routes=[r for n in data['island_nodes'] for r in n['routes']]
  destinations={tuple(r['arrival_cm']):r for r in routes}
  for point in ((326000,328000),(227300,112200),(359000,75500),(237600,72500)):
   with self.subTest(point=point):
    w,c,p=self.make();r=destinations[point]
    c.plan.update(to_map=r['map'],arrival_cm=r['arrival_cm'],fare=r['fare'])
    before=w.own.values[8];c.pending=dict(c.response_window(100,15),gold=before,item_count=None)
    self.assertTrue(c.tick(101,p,False));self.assertEqual(c.confirmed,0)
    w.map=r['map'];w.own.x,w.own.y=point
    c.tick(102,p,False);self.assertEqual(c.confirmed,0)
    w.own.values[8]-=r['fare'];c.tick(103,p,False);self.assertEqual(c.confirmed,1)


class Delivery121Tests(unittest.TestCase):
 def test_receipt_is_completed_only_after_entire_native_frame(self):
  sends=iter((2,2,100));t=network.PartialWrite119Tests().transport(lambda buf:min(len(buf),next(sends)))
  t.clock=lambda:100;receipt=t.enqueue(network.frame(6,b'owned'))
  IOGroup.write(None,t);self.assertIsNone(receipt.delivered_at)
  IOGroup.write(None,t);self.assertIsNone(receipt.delivered_at)
  t.clock=lambda:111;IOGroup.write(None,t)
  self.assertEqual(receipt.delivered_at,111);self.assertFalse(t.receipts)
 def test_all_queued_commands_are_flushed_before_decoding_more_world(self):
  rows=[network.PartialWrite119Tests().transport(lambda buf:len(buf)) for _ in range(128)]
  receipts=[t.enqueue(network.frame(6,b'attack')) for t in rows]
  group=object.__new__(IOGroup);group.channels={id(t):t for t in rows}
  group.flush_writes()
  self.assertTrue(all(r.delivered_at is not None for r in receipts))
 def test_native_commands_are_not_starved_by_sixteen_inbound_bursts(self):
  # Real sockets/ciphers; simulated per-packet diagnostic work makes the old
  # 16*64 frame read phase last >2s. This is a fairness test, not a live benchmark.
  from classic_crypto import PacketCipher
  pairs=[];pumps=[];gate=threading.Event();io=IOPool()
  def report(direction,*args):
   if direction=='receive':gate.set();time.sleep(.002)
  try:
   for _ in range(16):
    a,b=socket.socketpair();b.settimeout(4);c=Client(a,Report());c.wire.header_size=2;c.wire.report=report
    c.wire.in_cipher=PacketCipher(bytearray((1,2,4,8)),b'123456')
    c.wire.background_reader_active=True;p=NetworkPump(c);io.attach(p)
    pairs.append((c,b));pumps.append(p)
   for c,b in pairs:
    cipher=PacketCipher(bytearray((1,2,4,8)),b'123456')
    b.sendall(b''.join(network.frame(509,struct.pack('>I',i),cipher) for i in range(96)))
   self.assertTrue(gate.wait(1));c,b=pairs[-1];started=time.monotonic()
   receipt=c.wire.send(6,b'next-attack')
   self.assertEqual(network.read_exact(b,15),network.frame(6,b'next-attack'))
   self.assertLess(time.monotonic()-started,.75);self.assertIsNotNone(receipt.delivered_at)
   for p in pumps:
    for i in range(96):self.assertEqual(p.receive(time.monotonic()+8),(509,struct.pack('>I',i)))
   self.assertTrue(any(p.transport.decode_yields for p in pumps))
  finally:
   for p in pumps:p.close()
   for c,b in pairs:c.wire.sock.close();b.close()

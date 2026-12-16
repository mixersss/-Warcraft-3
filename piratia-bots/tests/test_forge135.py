import dataclasses,struct,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from classic_wire import string
from forge_inventory import ForgeInventory,token
from step_forge import StepForge
import test_crafting58 as base

def menu(labels,page=1):return struct.pack('>IB',77,page)+string('Forge')+bytes([len(labels)])+b''.join(string(s) for s in labels)

class Forge135Tests(unittest.TestCase):
 def make(self):
  w,c,p,target=base.Craft58Tests().make();c.life.owner_shops['gem_rules92']={'all_wearables':True}
  w.bag_ready=True;w.bag_capacity=48;w.bag={1:base.item(681),2:dataclasses.replace(base.item(2312),count=10),3:base.item(863)}
  p.pending_action=None;p.sequence=20;self.commands=[]
  def emit(body):
   self.commands.append(body)
   if body[8]==10:
    link,dest=struct.unpack('>Bh',body[9:]);w.own.equipment.pop(link);w.bag[dest]=target
   elif body[8]==12:
    src,_,dst=struct.unpack('>hhh',body[9:]);self.assertNotIn(dst,w.bag);w.bag[dst]=w.bag.pop(src)
   elif body[8]==11:
    src,_=struct.unpack('>hh',body[9:]);item=w.bag.pop(src);w.own.equipment[9]=item.identity
  p.emit=emit
  return w,c,p,target
 def prepare(self,w,c,p):
  for n in range(30):
   c.tick(100+n*.2,p)
   if c.step.stage=='menu':break
  self.assertEqual(c.step.stage,'menu');self.assertNotEqual(w.bag.get(1),base.item(681))
 def test_incremental_step_consumes_one_gem_and_restores_fairy_and_food(self):
  w,c,p,target=self.make();fairy=w.bag[1];food=w.bag[2];self.prepare(w,c,p)
  s=c.step;s.observe(802,menu(['Одинаковые гемы: выбрать гнездо 1/2/3']),110)
  s.observe(802,menu(['Гнездо 1: гем из ячейки 3'],6),110.1)
  s.observe(802,menu(['Подтвердить'],2),110.2);self.assertEqual(s.stage,'result')
  self.assertEqual(w.bag[0].parameters[0],0);self.assertEqual(s.confirmed,0)
  w.bag[0]=dataclasses.replace(w.bag[0],parameters=(s.plan['expected'],0));w.bag.pop(2)
  for n in range(30):c.tick(111+n,p)
  self.assertEqual(s.confirmed,1);self.assertEqual(w.bag[1],fairy);self.assertEqual(w.bag[2],food)
  self.assertEqual(w.own.equipment.get(9),target.identity);self.assertFalse(s.busy)
 def test_refused_menu_restores_without_consumption(self):
  w,c,p,target=self.make();old=dict(w.bag);self.prepare(w,c,p)
  c.step.observe(802,menu(['Закрыть']),110)
  for n in range(30):c.tick(111+n,p)
  self.assertEqual(w.bag,old);self.assertFalse(c.step.busy);self.assertEqual(c.step.confirmed,0)
 def test_missing_result_does_not_repeat_confirm_or_lose_fairy(self):
  w,c,p,target=self.make();old=dict(w.bag);self.prepare(w,c,p)
  c.step.observe(802,menu(['Одинаковые гемы: выбрать гнездо 1/2/3']),110)
  c.step.observe(802,menu(['Гнездо 1: гем из ячейки 3'],6),111)
  c.step.observe(802,menu(['Подтвердить'],2),112)
  count=c.send.call_count
  for n in range(30):c.tick(140+n,p)
  self.assertEqual(c.send.call_count,count);self.assertEqual(w.bag,old);self.assertFalse(c.step.busy)
 def test_body_policy_always_survival_for_every_class(self):
  w,c,p,target=self.make()
  for job in (1,8,9,2,12,4,5,13,14,16):
   w.own.values[4]=job
   # Body kind22 is ordinary armour; no STR/DEX/STA offensive gems.
   body=next(i for i,m in c.gear.gear.items() if m['kind']==22)
   self.assertEqual(c.step.choices(base.item(body)),(862,866,865))
 def test_after40_can_start_development_crafting(self):
  w,c,p,target=self.make();w.own.values[0]=55;c.development_until=300
  c.economy=SimpleNamespace(phase=lambda *a:'progression')
  self.assertTrue(c.due(100))
 def test_active_fight_does_not_start_slot_changes(self):
  w,c,p,target=self.make();self.assertFalse(c.tick(100,p,False));self.assertFalse(self.commands)

class Journal135Tests(unittest.TestCase):
 def test_restart_restores_fairy_after_confirmed_move(self):
  w,c,p,target=Forge135Tests().make()
  # Independent native simulator for an occupied fairy slot.
  def emit(body):
   src,_,dst=struct.unpack('>hhh',body[9:]);w.bag[dst]=w.bag.pop(src)
  p.emit=emit
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'journal.json';j=ForgeInventory(w,path);j.begin();old=w.bag[1]
   j.move(1,10,100,p);j.settle(101,p)
   resumed=ForgeInventory(w,path)
   for n in range(4):resumed.restore(102+n,p)
   self.assertEqual(w.bag[1],old);self.assertNotIn(10,w.bag);self.assertTrue(resumed.close())
   self.assertFalse(ForgeInventory(w,path).busy)
 def test_forge_fingerprint_change_propagates_through_multiple_moves(self):
  w,c,p,target=Forge135Tests().make();w.bag={0:target}
  def emit(body):
   src,_,dst=struct.unpack('>hhh',body[9:]);w.bag[dst]=w.bag.pop(src)
  p.emit=emit;j=ForgeInventory(w);j.begin()
  j.move(0,10,100,p);j.settle(101,p);j.move(10,2,102,p);j.settle(103,p)
  w.bag[2]=dataclasses.replace(target,parameters=(1121000000,0));j.moved_item_changed(2)
  for n in range(6):j.restore(104+n,p)
  self.assertEqual(w.bag[0].parameters[0],1121000000);self.assertFalse(j.restore(111,p))

class Transfer135Tests(unittest.TestCase):
 def make(self,new_already_worn=False):
  w,c,p,_=Forge135Tests().make();old=base.item(774,1121000000);new=base.item(775)
  w.own.values.update({0:55,4:9});w.own.equipment={9:775 if new_already_worn else 774}
  worn=new if new_already_worn else old
  w.own.equipment_details={9:dict(identity=worn.identity,valid=True,endurance=10000,max_endurance=10000,parameters=worn.parameters,max_energy=1)}
  w.bag={1:base.item(681),2:dataclasses.replace(base.item(2312),count=10),8:old if new_already_worn else new}
  p.emit=lambda body:self.apply(body,w,worn)
  return w,c,p,old,new
 def apply(self,body,w,worn):
  if body[8]==10:
   link,dest=struct.unpack('>Bh',body[9:]);w.own.equipment.pop(link);w.bag[dest]=worn
  elif body[8]==12:
   src,_,dst=struct.unpack('>hhh',body[9:]);self.assertNotIn(dst,w.bag);w.bag[dst]=w.bag.pop(src)
  elif body[8]==11:
   src,_=struct.unpack('>hh',body[9:]);w.own.equipment[9]=w.bag.pop(src).identity
 def test_transfer_old_worn_to_new_bought(self):self.run_transfer(False)
 def test_transfer_after_new_item_already_equipped(self):self.run_transfer(True)
 def run_transfer(self,already):
  w,c,p,old,new=self.make(already);fairy=w.bag[1]
  self.assertEqual(c.step.propose()['kind'],'transfer')
  Forge135Tests().prepare(w,c,p)
  c.step.observe(802,menu(['Перенести ВСЕ самоцветы и гнёзда']),110)
  c.step.observe(802,menu(['Подтвердить'],2),111)
  self.assertEqual(w.bag[0].identity,774);self.assertEqual(w.bag[1].identity,775)
  self.assertEqual(c.step.transferred,0)
  w.bag[1]=dataclasses.replace(w.bag[1],parameters=w.bag[0].parameters)
  w.bag[0]=dataclasses.replace(w.bag[0],parameters=(0,0))
  for n in range(30):c.tick(112+n,p)
  self.assertEqual(c.step.transferred,1);self.assertEqual(w.own.equipment[9],775)
  self.assertEqual(w.bag[1],fairy);self.assertTrue(any(i.identity==774 and i.parameters[0]==0 for i in w.bag.values()))
  self.assertFalse(c.step.busy)

class Restart135Tests(unittest.TestCase):
 def test_transfer_applied_before_disconnect_recovers_new_equipment_and_fairy(self):
  fixture=Transfer135Tests();w,c,p,old,new=fixture.make(False);fairy=w.bag[1]
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'journal.json';c.step=StepForge(c,path)
   Forge135Tests().prepare(w,c,p)
   c.step.observe(802,menu(['Перенести ВСЕ самоцветы и гнёзда']),110)
   c.step.observe(802,menu(['Подтвердить'],2),111)
   w.bag[1]=dataclasses.replace(w.bag[1],parameters=w.bag[0].parameters)
   w.bag[0]=dataclasses.replace(w.bag[0],parameters=(0,0))
   # No result handler ran before interruption; journal must reconcile server state.
   c.step=StepForge(c,path)
   for n in range(30):c.tick(112+n,p)
   self.assertEqual(w.own.equipment[9],775);self.assertEqual(w.bag[1],fairy)
   self.assertFalse(c.step.busy);self.assertEqual(c.step.transferred,1)
 def test_disconnect_before_confirm_does_not_send_a_second_confirmation(self):
  w,c,p,target=Forge135Tests().make();old=dict(w.bag)
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'journal.json';c.step=StepForge(c,path)
   Forge135Tests().prepare(w,c,p);sent=c.send.call_count;c.step=StepForge(c,path)
   for n in range(30):c.tick(112+n,p)
   self.assertEqual(w.bag,old);self.assertEqual(c.send.call_count,sent)

class Combine135Tests(unittest.TestCase):
 def test_public_forge_opens_normal_combine_page_and_uses_owned_pair_and_scroll(self):
  w,c,p,target=Forge135Tests().make()
  c.step.propose=lambda:None;c.step.required_levels={863:3}
  w.bag={1:base.item(681),5:base.item(863,level=2),6:base.item(863,level=2),7:base.item(886)}
  p.emit=Mock();gold=w.own.values[8]
  self.assertTrue(c.tick(100,p));p.emit.assert_not_called();self.assertEqual(c.op.mode,2)
  c.observe(802,menu(['Обычные услуги кузнеца']),101)
  c.observe(802,menu(['Объединить самоцветы'],5),102)
  c.observe(836,b'',103);self.assertEqual(c.send.call_args.args[0],525)
  c.observe(548,struct.pack('>BI',2,50000),104)
  c.observe(549,struct.pack('>IBB',w.own_id,2,1),105)
  self.assertEqual(c.confirmed,0)
  w.bag[5]=dataclasses.replace(w.bag[5],max_energy=3);w.bag.pop(6);w.bag.pop(7);w.own.values[8]-=50000
  c.tick(106,p);self.assertEqual(c.confirmed,1);self.assertEqual(w.bag[1].identity,681)
  self.assertEqual(w.own.values[8],gold-50000)
 def test_missing_scroll_becomes_real_npc_purchase_goal(self):
  w,c,p,target=Forge135Tests().make();c.step.propose=lambda:None;c.step.required_levels={863:3}
  self.assertEqual(c.purchase_goals(),[(886,1,'свиток объединения нужных самоцветов')])

class Market135Tests(unittest.TestCase):
 def test_partial_high_rank_forge_savings_are_not_sold_as_surplus(self):
  from test_market import MarketTests
  w,send,m,p=MarketTests().make();m.forging_economy=True
  # Actual step policy reserves the next operation, legacy non-step policies keep their cap2.
  m.crafting=SimpleNamespace(stone_needs=lambda:{863:28},step=SimpleNamespace(reserve_units={863:128}))
  w.bag={5:dataclasses.replace(base.item(863),count=100)}
  self.assertEqual(m.reserve_count(863),100)
 def test_gem_bought_from_a_player_stall_needs_native_payment_and_bag_echo(self):
  import dataclasses
  from test_market import MarketTests
  from market import INFO,BUY
  from inventory import BagItem
  f=MarketTests();w,send,m,p=f.make();m.catalog.enable_forging_catalog(m.gear,m.life);m.catalog.focused=True;m.forging_economy=True
  _,c,_,_=Forge135Tests().make();c.world=w;c.step.world=w;c.step.inventory.world=w
  target=base.item(1397);w.own.equipment={9:1397};w.own.equipment_details={9:dict(identity=1397,valid=True,endurance=10000,max_endurance=10000,parameters=(0,0))}
  w.bag={};m.crafting=c;c.development_until=300
  pet=SimpleNamespace(any_fairy=lambda:True,count=lambda i:6,savings=lambda:3000000)
  town=SimpleNamespace(equipment_savings=lambda:3000000,essential_funding_target=lambda:3000000,healing_supply_goal=lambda:None,emergency_ticket=None)
  m.policy_reference=SimpleNamespace(petcare=pet,town=town,career=None,story=None,repair=None,hunt_travel=None)
  seller=dataclasses.replace(w.own,identity=2,control=1);seller.stall='gems';w.entities[2]=seller
  m.context=(2,200);gold=w.own.values[8]
  # The packet has a native rank1 gem in the player's advertised stock.
  packet=struct.pack('>IB',2,1)+string('gems')+struct.pack('>BHBIH4HBB2IB',0,863,1,80000,49,10000,10000,0,1,0,1,0,0,0)
  c.step.propose();self.assertEqual(c.step.demands,{863:1})
  m.observe(INFO,packet,100)
  self.assertEqual(send.call_args.args[0],BUY);self.assertEqual(w.own.values[8],gold)
  self.assertIsNotNone(m.pending);self.assertEqual(m.confirmed_buys,0)
  w.bag[10]=base.item(863);w.own.values[8]-=80000
  m.tick(101,p,False);self.assertEqual(m.confirmed_buys,1)

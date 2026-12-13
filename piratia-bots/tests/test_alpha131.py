"""Paid defensive books break the XP prerequisite loop; consumed food keeps its interval."""
import dataclasses,unittest
from unittest.mock import Mock
from recovery import Recovery
from inventory import BagItem
from test_development import scene
import test_alpha127

class Food131Tests(unittest.TestCase):
 def make(self,sp=False):
  w=scene();w.bag_ready=True;w.bag_capacity=48
  w.own.values.update({1:1000 if sp else 300,31:1000,2:20 if sp else 1000,32:1000})
  w.bag={0:BagItem(3140 if sp else 3128,3,0,0,0,0,0,True)}
  p=Mock(sequence=1);r=Recovery(w);self.assertTrue(r.tick(100,p));return w,p,r
 def consume(self,w):w.bag[0]=dataclasses.replace(w.bag[0],count=w.bag[0].count-1)
 def test_consumed_food_with_further_damage_does_not_disable_recovery_for120seconds(self):
  w,p,r=self.make();self.consume(w);w.own.values[1]=250
  r.tick(101,p);self.assertFalse(r.tick(107,p));self.assertEqual(p.emit.call_count,1)
  r.tick(108,p);self.assertIsNone(r.pending);self.assertTrue(r.tick(108.1,p))
  self.assertEqual(p.emit.call_count,2);self.assertEqual(r.confirmed,0);self.assertEqual(r.timeouts,0)
  self.assertEqual(r.consumed_without_net_gain,1);self.assertEqual(w.own.values[1],250)
 def test_consumed_sp_food_with_new_sp_expenditure_uses_same_bounded_interval(self):
  w,p,r=self.make(True);self.consume(w);w.own.values[2]=10
  r.tick(108,p);self.assertTrue(r.tick(108.1,p));self.assertEqual(r.confirmed,0)
  self.assertEqual(r.consumed_without_net_gain,1);self.assertEqual(w.own.values[2],10)
 def test_delayed_hp_echo_can_still_confirm_before_next_interval(self):
  w,p,r=self.make();self.consume(w);r.tick(101,p);self.assertIsNotNone(r.pending)
  w.own.values[1]=700;r.tick(102,p);self.assertEqual(r.confirmed,1)
  self.assertEqual(r.consumed_without_net_gain,0);self.assertFalse(r.tick(103,p))
 def test_no_consumption_still_backs_off_without_spamming(self):
  w,p,r=self.make();r.tick(113,p)
  self.assertEqual(r.timeouts,1);self.assertEqual(r.next_use,233)
  self.assertFalse(r.tick(120,p));self.assertEqual(p.emit.call_count,1)
 def test_bag_rearrangement_is_not_observed_consumption(self):
  w,p,r=self.make();w.bag[2]=w.bag.pop(0);r.tick(108,p)
  self.assertIsNotNone(r.pending);self.assertEqual(r.consumed_without_net_gain,0)
 def test_consumption_without_net_gain_never_counts_as_confirmed_healing(self):
  w,p,r=self.make();self.consume(w);before=dict(w.own.values);r.tick(113,p)
  self.assertEqual(w.own.values,before);self.assertEqual(r.confirmed,0)
  self.assertEqual(r.summary()['consumed_without_net_gain'],1)

class Book131Tests(unittest.TestCase):
 def make(self,skill=97):
  w,t,p,shops=test_alpha127.Remote127().make();w.own.values.update({0:48,4:13,7:5})
  identity,book=next((i,b) for i,b in t.life.books.items() if b['skill']==skill)
  w.skills={i:{'level':level} for i,level in book['prerequisites']}
  t.development.goal={'item':identity,'kind':'book'}
  t.critical_items=lambda map_name=None:[identity];t.combat_items=set()
  shops[0]['offers']=[identity];shops[1]['offers']=[]
  return w,t,p,identity
 def test_funded_missing_heal_book_is_accessible_without_first_xp(self):
  w,t,p,identity=self.make();before=(w.own.values[8],dict(w.skills),dict(w.bag))
  plan=t.plan_supplies(100,p);self.assertIsNotNone(plan)
  self.assertEqual(plan['item'],identity);self.assertEqual(plan['map'],'magicsea')
  self.assertEqual((w.own.values[8],w.skills,w.bag),before)
 def test_funded_missing_shields_use_the_same_survival_exception(self):
  for skill in (103,106):
   w,t,p,identity=self.make(skill);self.assertEqual(t.plan_supplies(100,p)['item'],identity)
 def test_insufficient_paid_reserve_keeps_xp_gate(self):
  w,t,p,identity=self.make();w.own.values[8]=t.development.funding_target()-1
  self.assertIsNone(t.plan_supplies(100,p))
 def test_already_learned_skill_is_not_a_reason_to_leave_hunting(self):
  w,t,p,identity=self.make();w.skills[97]={'level':1}
  self.assertIsNone(t.plan_supplies(100,p))
 def test_no_points_wrong_class_or_missing_prerequisite_cannot_use_exception(self):
  for condition in ('points','class','prerequisite'):
   w,t,p,identity=self.make(103)
   if condition=='points':w.own.values[7]=0
   elif condition=='class':w.own.values[4]=1
   else:w.skills.clear()
   self.assertIsNone(t.plan_supplies(100,p),condition)

# The original optional-trip restrictions run separately in test_alpha127.
if __name__=='__main__':unittest.main()

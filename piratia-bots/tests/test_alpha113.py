"""Population reporting cannot stall AI/launch; extended paid-route camp reach."""
import tempfile,threading,unittest
from pathlib import Path
from fleet import Fleet
from regions import Regions
import test_alpha76

ROOT=Path(__file__).resolve().parents[1]
class Fleet113Tests(unittest.TestCase):
 def prompt(self,callback):
  done=threading.Event();values=[];errors=[]
  def run():
   try:values.append(callback())
   except BaseException as e:errors.append(e)
   finally:done.set()
  t=threading.Thread(target=run);t.start()
  self.assertTrue(done.wait(1),'population lock blocked native gameplay or launch status')
  t.join();self.assertFalse(errors);return values[0]
 def test_locked_population_does_not_block_real_hunter(self):
  f=Fleet(600,'unused');w,p=test_alpha76.Combat76Tests().policy(1)
  with f.lock:self.prompt(lambda:(f.update(1,connected=True,level=45),p.tick(100)))
  self.assertGreater(p.attacks,0);self.assertEqual(f.snapshot()['connected'],1)
 def test_600_pending_rows_merge_without_losing_existing_fields(self):
  f=Fleet(600,'unused')
  with f.lock:
   self.prompt(lambda:[f.update(i,connected=True,level=45,gold=10) for i in range(1,601)])
   self.prompt(lambda:[f.update(i,gold=20) for i in range(1,601)])
   self.assertEqual(len(f.pending),600)
  s=f.snapshot();self.assertEqual(s['connected'],600);self.assertEqual(s['peak_connected'],600)
  self.assertTrue(all(v['level']==45 and v['gold']==20 for v in s['bots'].values()))
 def test_pending_disconnect_is_not_replaced_by_earlier_connected_flag(self):
  f=Fleet(600,'unused')
  with f.lock:
   f.update(1,connected=True,level=55);f.update(1,connected=False)
  s=f.snapshot();self.assertEqual(s['connected'],0);self.assertEqual(s['bots']['1']['level'],55)
 def test_uncontended_peak_and_connection_count_are_exact(self):
  f=Fleet(600,'unused')
  for i in range(1,601):f.update(i,connected=True)
  for i in range(1,201):f.update(i,connected=False)
  s=f.snapshot();self.assertEqual(s['connected'],400);self.assertEqual(s['peak_connected'],600)
 def test_launch_snapshot_defers_instead_of_waiting(self):
  f=Fleet(600,'unused');f.update(1,connected=True);f.snapshot()
  with f.lock:
   f.update(2,connected=True)
   s=self.prompt(lambda:f.snapshot(nonblocking=True))
  self.assertEqual(s['connected'],1);self.assertTrue(s['population_snapshot_deferred'])
  self.assertEqual(f.snapshot()['connected'],2)
 def test_final_synchronous_write_contains_drained_updates(self):
  with tempfile.TemporaryDirectory() as d:
   f=Fleet(600,Path(d)/'population.json')
   with f.lock:f.update(500,connected=True,level=50,gold=99)
   s=f.write();self.assertEqual(s['bots']['500']['gold'],99);self.assertTrue(f.path.exists())
 def test_old_snapshot_rows_do_not_change_after_next_update(self):
  f=Fleet(600,'unused');f.update(1,connected=True,level=45);old=f.snapshot()
  f.update(1,level=46);self.assertEqual(old['bots']['1']['level'],45)
 def test_nonblocking_first_snapshot_marks_data_deferred(self):
  f=Fleet(600,'unused')
  with f.lock:s=self.prompt(lambda:f.snapshot(nonblocking=True))
  self.assertEqual(s['requested'],600);self.assertTrue(s['population_snapshot_deferred'])

class Chaldea113Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.regions=Regions(ROOT/'assets',600)
 def test_all_thundoria_landings_can_reach_49_camp_near_chaldea(self):
  r=self.regions;t=next(t for t in r.hunting_travel_data['tickets'] if t['item_id']==3048)
  for point in t['points']:
   camps=r.hunting_extended_arrival_camps('garner',tuple(point));self.assertIn(503,camps)
   distance,camp=camps[503][0];self.assertGreater(distance,25000);self.assertLessEqual(distance,60000)
   nav=r.nav('garner');self.assertEqual(nav.land_component(camp),nav.land_component(point));self.assertTrue(nav.combat_allowed(camp))
 def test_default_short_radius_and_maximum_extended_radius_remain_bounded(self):
  r=self.regions;point=(73800,145400)
  self.assertNotIn(503,r.hunting_arrival_camps('garner',point))
  camps=r.hunting_extended_arrival_camps('garner',point)
  self.assertTrue(all(d<=60000 for rows in camps.values() for d,_ in rows))

if __name__=='__main__':unittest.main()

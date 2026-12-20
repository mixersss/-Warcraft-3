import ast,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core
from check_live import update_observations
class Memory:
 def __init__(self):self.data={};self.reads=[]
 def put(self,a,b):self.data.update({a+j:v for j,v in enumerate(b)})
 def u32(self,a,v):self.put(a,struct.pack('<I',v))
 def read(self,a,n):
  self.reads.append((a,n))
  try:return bytes(self.data[a+j] for j in range(n))
  except KeyError:raise OSError('unmapped')
def item(i,exists=1,native=None,kind=31):
 b=bytearray(868);struct.pack_into('<II',b,0,exists,i);struct.pack_into('<I',b,100,i if native is None else native);struct.pack_into('<I',b,108,i);struct.pack_into('<h',b,308,kind)
 b[112:192]=('Плод '+str(i)).encode('cp1251').ljust(80,b'\0');return b
def registry(schema):
 m=Memory();base=0x400000;table=0x10000000;array=0x20000000;m.u32(base+schema['table_rva'],table);h=bytearray(0x6c);struct.pack_into('<ii',h,4,0,7000);struct.pack_into('<I',h,0x68,array);m.put(table,h)
 for i in core.CONTROLS+core.FRUITS:m.put(array+i*868,item(i,kind=49 if i==860 else 31))
 return m,base,array,table
def pool():
 schema=core.SCHEMAS['GameServer.exe'];m=Memory();base=0x400000;app=0x10000000;world=0x11000000;header=world+0x1c;ptrs=0x13000000;m.u32(base+schema['app_rva'],app);m.u32(app+0xc83b0,world)
 h=bytearray(0x1c);struct.pack_into('<ii',h,4,2,10);struct.pack_into('<I',h,0x14,ptrs);m.put(header,h)
 for j,identity in enumerate((4285,1000)):
  obj=0x14000000+j*0x300;m.u32(ptrs+j*4,obj);m.u32(obj+0x48,j+50);m.u32(obj+0x80,0x15000000);m.u32(obj+0x220,0x16000000);m.put(obj+0x224,struct.pack('<hh',identity,1));m.put(obj+0x2c6,b'\x02')
 return m,base,header,ptrs
class Cases(unittest.TestCase):
 def test_registered_catalogues_use_real_native_id_and_exist_flag(self):
  for schema in core.SCHEMAS.values():
   m,b,arr,_=registry(schema);self.assertEqual(core.catalogue(m.read,b,schema)['fruit_registered_count'],5)
   m.put(arr+4283*868,item(4283,exists=0));self.assertEqual(core.catalogue(m.read,b,schema)['fruit_registered_count'],4)
   m.put(arr+4283*868,item(4283,native=1847));self.assertFalse(core.catalogue(m.read,b,schema)['items']['4283']['registered'])
 def test_wrong_kind_and_out_of_capacity(self):
  schema=core.SCHEMAS['Game.exe'];m,b,arr,table=registry(schema);m.put(arr+4284*868,item(4284,kind=1));self.assertEqual(core.catalogue(m.read,b,schema)['fruit_registered_count'],4)
  m.u32(table+8,4000);self.assertEqual(core.catalogue(m.read,b,schema)['fruit_registered_count'],0)
 def test_uninitialized_and_bounds(self):
  schema=core.SCHEMAS['Game.exe'];m,b,_,table=registry(schema);m.u32(b+schema['table_rva'],0);self.assertFalse(core.catalogue(m.read,b,schema)['ready'])
  m.u32(b+schema['table_rva'],table);m.u32(table+8,999999)
  with self.assertRaises(ValueError):core.catalogue(m.read,b,schema)
 def test_real_pool_grid_and_free_count(self):
  m,b,h,_=pool();r=core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe']);self.assertEqual((r['used'],r['free']),(2,8));self.assertFalse(r['saturated']);self.assertEqual(r['fruits'][0]['item_id'],4285);self.assertEqual(r['fruits'][0]['count'],1);self.assertTrue(r['fruits'][0]['mapped']);self.assertEqual(r['item_counts'],{'4285':1,'1000':1})
  m.u32(h+8,2);self.assertTrue(core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe'])['saturated'])
 def test_pool_scan_limit_never_implies_all_scanned(self):
  m,b,_,_=pool();r=core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe'],limit=1);self.assertTrue(r['scan_capped']);self.assertEqual(r['scanned'],1)
 def test_invalid_pool_and_short_memory_fail_closed(self):
  m,b,h,_=pool();m.u32(h+4,11)
  with self.assertRaises(ValueError):core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe'])
  with self.assertRaises(ValueError):core.read(lambda a,n:b'\0',0x10000,4)
  for a,n in ((1,4),(0x10000,1000001),(0xffffffff,4)):
   with self.assertRaises(ValueError):core.read(m.read,a,n)
 def test_reused_grid_not_reported_as_fruit(self):
  m,b,_,_=pool();calls=[0];old=m.read
  def changing(a,n):
   if a==0x14000000+0x224:
    calls[0]+=1
    if calls[0]==2:return struct.pack('<hh',1000,1)
   return old(a,n)
  self.assertEqual(core.ground_pool(changing,b,core.SCHEMAS['GameServer.exe'])['fruits'],[])
 def test_consecutive_samples_required_for_confirmation(self):
  m,b,_,_=pool();r=core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe']);entry={};previous=update_observations(entry,r,set());self.assertFalse(entry['ground_fruit_confirmed_in_server_pool'])
  update_observations(entry,r,previous);self.assertTrue(entry['ground_fruit_confirmed_in_server_pool']);self.assertEqual(entry['fruit_observations'][0]['observations'],2)
 def test_pre_entry_object_not_confirmed(self):
  m,b,_,_=pool();m.put(0x14000000+0x2c6,b'\0');r=core.ground_pool(m.read,b,core.SCHEMAS['GameServer.exe']);self.assertFalse(r['fruits'][0]['mapped']);entry={};previous=update_observations(entry,r,set());update_observations(entry,r,previous);self.assertFalse(entry['ground_fruit_confirmed_in_server_pool'])
 def test_windows_api_surface_only_query_and_read(self):
  p=Path(__file__).resolve().parents[1]/'windows_reader.py';tree=ast.parse(p.read_text());calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='bind'];names={n.args[0].value for n in calls}
  self.assertEqual(names,{'CreateToolhelp32Snapshot','Process32FirstW','Process32NextW','Module32FirstW','Module32NextW','CloseHandle','OpenProcess','QueryFullProcessImageNameW','ReadProcessMemory'})
  opens=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='open_process'];self.assertEqual(len(opens),1)
  self.assertEqual(ast.literal_eval(ast.Expression(opens[0].args[0].left)),0x0400);self.assertEqual(ast.literal_eval(ast.Expression(opens[0].args[0].right)),0x0010)
if __name__=='__main__':unittest.main()

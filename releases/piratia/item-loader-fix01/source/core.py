"""Bounded read-only views of audited item catalogues and the server ground pool."""
import struct
FRUITS=tuple(range(4283,4288))
CONTROLS=(1847,860)
SCHEMAS={
 'GameServer.exe':{'sha256':'f60aa51c8a8d08ee097bc4a6003b5a07dd97f6dc5d6ea8ae4c8425fa3660f6c5','table_rva':0x37a8c0,'app_rva':0x31e078},
 'Game.exe':{'sha256':'c819f09bacb1f058f6040a5fe3bdab7d6264ade44c89cd93123b54c471653dd8','table_rva':0x305a74},
}
def read(mem,address,size):
 if not isinstance(address,int) or address<0x10000 or size<0 or size>1000000 or address+size>0x100000000:raise ValueError('Out-of-range audited read')
 b=mem(address,size)
 if len(b)!=size:raise ValueError('Short process read')
 return b
def u32(mem,address):return struct.unpack('<I',read(mem,address,4))[0]
def catalogue(mem,base,schema):
 table=u32(mem,base+schema['table_rva'])
 if not table:return {'ready':False,'reason':'catalogue singleton not initialized'}
 header=read(mem,table,0x6c);start,cap=struct.unpack_from('<ii',header,4);array=struct.unpack_from('<I',header,0x68)[0]
 if not array:return {'ready':False,'reason':'catalogue array not initialized'}
 if start<0 or cap<1 or cap>32768:raise ValueError('Unexpected catalogue bounds')
 items={}
 for identity in CONTROLS+FRUITS:
  if not start<=identity<start+cap:
   items[str(identity)]={'registered':False,'reason':'outside native capacity'};continue
  row=read(mem,array+(identity-start)*868,868)
  exist,index=struct.unpack_from('<II',row);native_id=struct.unpack_from('<I',row,100)[0];item_id=struct.unpack_from('<I',row,108)[0];kind=struct.unpack_from('<h',row,308)[0]
  if exist not in (0,1):raise ValueError('Unexpected item record layout')
  items[str(identity)]={'registered':exist==1 and native_id==identity and item_id==identity,
   'exists':exist,'index':index,'native_id':native_id,'item_id':item_id,'kind':kind,
   'name':row[112:192].split(b'\0')[0].decode('cp1251',errors='replace') if exist else '',
   'icon':row[192:209].split(b'\0')[0].decode('ascii',errors='replace') if exist else '',
   'use_callback':row[520:600].split(b'\0')[0].decode('ascii',errors='replace') if exist else ''}
 return {'ready':True,'first_id':start,'capacity':cap,'items':items,
         'fruit_registered_count':sum(items[str(i)]['registered'] and items[str(i)].get('kind')==31 for i in FRUITS)}
def ground_pool(mem,base,schema,limit=20000):
 app=u32(mem,base+schema['app_rva'])
 if not app:return {'ready':False,'reason':'game application not initialized'}
 objects=u32(mem,app+0xc83b0)
 if not objects:return {'ready':False,'reason':'world object pools not initialized'}
 pool=objects+0x1c;head=read(mem,pool,0x1c);used,capacity=struct.unpack_from('<ii',head,4);pointers=struct.unpack_from('<I',head,0x14)[0]
 if not 0<=used<=capacity<=100000 or capacity<1:raise ValueError('Unexpected ground pool bounds')
 n=min(used,limit);ptrs=read(mem,pointers,n*4) if n else b'';fruit=[];counts={};read_errors=0
 for j in range(n):
  address=struct.unpack_from('<I',ptrs,j*4)[0]
  try:
   grid=read(mem,address+0x224,4);identity,count=struct.unpack('<hh',grid)
   if identity<=0 or count<=0:continue
   counts[str(identity)]=counts.get(str(identity),0)+1
   if identity not in FRUITS:continue
   world=u32(mem,address+0x48);maplink=u32(mem,address+0x80);record=u32(mem,address+0x220);state=read(mem,address+0x2c6,1)[0]
   # A slot can be freed/reused between reads. Never combine different grids.
   if read(mem,address+0x224,4)!=grid:continue
   fruit.append({'item_id':identity,'count':count,'world_id':world,'map_link':hex(maplink),'native_state':state,
                 'mapped':bool(maplink and world and record and state==2),'object':hex(address)})
  except (OSError,ValueError):read_errors+=1
 latest=read(mem,pool,0x1c)
 return {'ready':True,'used':used,'capacity':capacity,'free':capacity-used,'saturated':used==capacity,
         'scanned':n,'scan_capped':n<used,'changed_during_read':head!=latest,'slot_read_errors':read_errors,
         'item_counts':counts,'fruits':fruit}

"""Repair native item identities and add only audited chest armour prices."""
import json,struct
from pathlib import Path
FRUITS={4283:'Силы',4284:'Ловкости',4285:'Духа',4286:'Точности',4287:'Телосложения'}
GROUPS={int(k):v for k,v in json.loads((Path(__file__).parent/'chest_items.json').read_text()).items()}
PRICES={i:{30:50000,40:200000,50:450000,60:900000}[lv] for lv,ids in GROUPS.items() for i in ids}
LABEL='Chest30/40/50/60 + Chaos/DW55: Gloves/Boots'

def field(s,n):
 b=s.encode('cp1251');assert len(b)<n;return b.ljust(n,b'\0')

def records(b):
 if len(b)<4 or struct.unpack_from('<I',b)[0]!=868 or (len(b)-4)%868:raise ValueError('Unknown ItemInfo.bin layout')
 out={}
 for off in range(4,len(b),868):
  i=struct.unpack_from('<I',b,off+4)[0]
  if i in out:raise ValueError('Duplicate item index')
  out[i]=(off,b[off:off+868])
 return out

def binary(b):
 rows=records(b);out=bytearray(b)
 for i,label in FRUITS.items():
  if i not in rows:raise ValueError('Install04 fruit record missing: '+str(i))
  off,r=rows[i]
  if (struct.unpack_from('<I',r,108)[0]!=i or r[112:192]!=field('Плод '+label,80)
      or r[520:600].split(b'\0')[0]!=b'OwnerConsumeFruit04'
      or struct.unpack_from('<h',r,308)[0]!=31 or struct.unpack_from('<I',r,352)[0]!=99
      or struct.unpack_from('<I',r,100)[0] not in (1847,i)
      or 1847 not in rows or r[8:80] not in (rows[1847][1][8:80],field('Плод '+label,72))):
   raise ValueError('Changed/unknown fruit record: '+str(i))
  struct.pack_into('<I',out,off+100,i)
  out[off+8:off+80]=field('Плод '+label,72)
 for lv,ids in GROUPS.items():
  for i in ids:
   if i not in rows:raise ValueError('Missing chest armour '+str(i))
   off,r=rows[i]
   if struct.unpack_from('<h',r,308)[0] not in (23,24) or struct.unpack_from('<h',r,328)[0]!=lv:
    raise ValueError('Unexpected chest armour type/level '+str(i))
   struct.pack_into('<I',out,off+320,PRICES[i])
 return bytes(out)

def text(b):
 out=[];seen=set();names={};newline=b'\r\n' if b'\r\n' in b else b'\n'
 for line in b.splitlines(keepends=True):
  body=line.rstrip(b'\r\n');c=body.split(b'\t')
  if c[0].strip().isdigit():
   i=int(c[0])
   if i in PRICES or i in FRUITS:
    if i in seen or len(c)<94:raise ValueError('Duplicate/truncated selected item '+str(i))
    seen.add(i);names[i]=c[1].decode('cp1251')
    if i in PRICES:
     lv=next(lv for lv,ids in GROUPS.items() if i in ids)
     if int(c[10]) not in (23,24) or int(c[24])!=lv:raise ValueError('Unexpected armour TXT '+str(i))
     c[22]=str(PRICES[i]).encode();line=b'\t'.join(c)+(line[len(body):] or newline)
    elif c[86]!=b'OwnerConsumeFruit04':raise ValueError('Unexpected fruit TXT callback')
  out.append(line)
 if seen!=set(PRICES)|set(FRUITS):raise ValueError('Incomplete selected item TXT')
 return b''.join(out),names

def verify_loaded(b):
 """Model native BIN registration by nID at +100, never by index +4."""
 loaded={}
 for _,r in records(b).values():
  if struct.unpack_from('<I',r)[0]==1:loaded[struct.unpack_from('<I',r,100)[0]]=r
 for i in FRUITS:
  if i not in loaded or struct.unpack_from('<I',loaded[i],108)[0]!=i:raise ValueError('Native lookup cannot resolve fruit '+str(i))
 if 1847 not in loaded or loaded[1847][520:600].split(b'\0')[0]!=b'ItemUse_APPLE':raise ValueError('Apple registration overwritten')
 return loaded

def metadata(items,life,overlay,names):
 if items.get('types',{}).get('4283')!=31:raise ValueError('Install04 bot metadata missing')
 matches=[n for n in overlay.get('npcs',[]) if n.get('script_function')=='OwnerEquipment']
 if len(matches)!=1:raise ValueError('Unknown existing equipment merchant metadata')
 npc=matches[0]
 if not isinstance(npc.get('offers'),list) or not isinstance(npc.get('menu_pages'),dict):raise ValueError('Unknown merchant offers')
 if npc['menu_pages'].get('1125')!=7 or npc['menu_pages'].get('1126')!=7:raise ValueError('Chaos page changed')
 for i,price in PRICES.items():
  k=str(i)
  if items['types'].get(k) not in (23,24):raise ValueError('Bot item type missing '+k)
  if i not in npc['offers']:npc['offers'].append(i)
  npc['menu_pages'][k]=7
  overlay['prices'][k]=price;overlay['names'][k]=names[i]
  life['prices'][k]=price;life['names'][k]=names[i]
 npc.setdefault('menu_labels',{})['7']=LABEL
 overlay['owner_economy05']={'fruit_native_ids_fixed':True,'chest_armour_levels':[30,40,50,60]}
 return items,life,overlay

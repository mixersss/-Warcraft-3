"""Extract audited non-defence armour stats without changing existing item data."""
import argparse,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FIELDS={'dodge':65,'hit_rate':66,'critical_rate':67,'hp_recovery':69,'sp_recovery':70}
def extract(raw,catalog):
 result={}
 for line in raw.decode('gb18030',errors='replace').splitlines():
  a=line.split('\t')
  if len(a)<=70 or not a[0].isdigit():continue
  identity=str(int(a[0]));gear=catalog.get(identity)
  if not gear or gear['kind'] not in (20,22,23,24):continue
  if int(a[10])!=gear['kind'] or int(a[24])!=gear['level']:raise ValueError('Armour source metadata mismatch: '+identity)
  fields={}
  for name,col in FIELDS.items():
   value=float(a[col].split(',')[0])
   if value>0:fields[name]=value
  if fields:result[identity]=fields
 return result
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('item_info',type=Path);args=p.parse_args()
 raw=args.item_info.read_bytes();catalog=json.loads((ROOT/'assets/items.json').read_text())['gear']
 result={'version':1,'source_sha256':hashlib.sha256(raw).hexdigest(),'source':'Owner ItemInfo numeric armour minima, no names or raw table rows','fields':FIELDS,'items':extract(raw,catalog)}
 (ROOT/'assets/armour-secondary-stats130.json').write_text(json.dumps(result,separators=(',',':'))+'\n')
 print('Armour with positive verified secondary stats:',len(result['items']))
if __name__=='__main__':main()

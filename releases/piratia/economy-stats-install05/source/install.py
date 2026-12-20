"""Install05 upgrade for installed Economy04. No SQL or bot-source changes."""
import argparse,datetime,hashlib,json,os,subprocess,tempfile
from pathlib import Path
import tables as t
ROOT=Path(__file__).resolve().parent
OLD_POLICY='e32470aa0c92ea0dd9534857a801d664ad89cefb9b331883d1978bde4fd4b898'
NEW_POLICY='6aa77e7c525216863736f6b7cee40f940f6e4aca1e5a3731fd91aa888d207221'
EXE='f60aa51c8a8d08ee097bc4a6003b5a07dd97f6dc5d6ea8ae4c8425fa3660f6c5'
BEGIN=b'\n-- BEGIN OWNER_FAIRY_POLICY_01\n';END=b'\n-- END OWNER_FAIRY_POLICY_01\n'
NPC=Path('script/MisScript/NpcScript01.lua');RECEIPT='owner-economy05-install.json'
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
def atomic(p,b):
 fd,tmp=tempfile.mkstemp(prefix=p.name+'.tmp-',dir=p.parent)
 try:
  with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def stopped():
 if os.name=='nt':
  for name in ('GameServer.exe','Game.exe'):
   r=subprocess.run(['tasklist','/FI','IMAGENAME eq '+name,'/FO','CSV','/NH'],capture_output=True,check=True)
   if name.lower().encode() in r.stdout.lower():raise ValueError('Close all GameServer.exe/Game.exe and bots first')
def find(root,name,required=True):
 found=[p for p in root.iterdir() if p.name.casefold()==name.casefold()]
 if len(found)>1:raise ValueError('Ambiguous filename '+name)
 if not found and required:raise ValueError('Missing '+str(root/name))
 return found[0] if found else None
def target(row,anchors):
 rel=Path(row['name']);root=Path(anchors[row['scope']]).resolve();p=(root/rel).resolve()
 if rel.is_absolute() or '..' in rel.parts or root not in p.parents:raise ValueError('Unsafe receipt path')
 return p
def plan(exe,client,assets):
 stopped();exe=exe.resolve();resource=exe.parent/'resource';client=client.resolve();assets=assets.resolve()
 if sha(exe.read_bytes())!=EXE:raise ValueError('GameServer.exe differs from audited version')
 anchors={'server':resource,'client':client,'bots':assets}
 for a,root in anchors.items():
  for b,other in anchors.items():
   if a!=b and (root==other or root in other.parents or other in root.parents):raise ValueError('Server/client/bots must be separate folders')
 receipt=resource/RECEIPT
 if receipt.exists():
  r=json.loads(receipt.read_bytes())
  if r['anchors']!={k:str(v) for k,v in anchors.items()}:raise ValueError('Installed receipt belongs to different folders')
  for row in r['files']:
   p=target(row,r['anchors'])
   if sha(p.read_bytes())!=row['after']:raise ValueError('Installed file later changed: '+str(p))
  return anchors,{},{}
 if not (resource/'owner-economy04-install.json').is_file():raise ValueError('Economy Install04/Fix01 must already be installed')
 before={};after={}
 def read(p):
  if p not in before:before[p]=p.read_bytes()
  return before[p]
 source=read(resource/NPC)
 if source.count(BEGIN)!=1 or source.count(END)!=1:raise ValueError('Unknown existing policy markers')
 start=source.index(BEGIN)+len(BEGIN);finish=source.index(END,start)
 if sha(source[start:finish])!=OLD_POLICY:raise ValueError('Current policy differs from installed04; no replacement')
 policy=(ROOT/'fairy_policy.lua').read_bytes()
 if sha(policy)!=NEW_POLICY:raise ValueError('Upgrade policy changed')
 after[resource/NPC]=source[:start]+policy+source[finish:]
 txt=find(resource,'ItemInfo.txt');binary=find(resource,'ItemInfo.bin')
 after[txt],names=t.text(read(txt));after[binary]=t.binary(read(binary));t.verify_loaded(after[binary])
 cb=find(client,'ItemInfo.bin');after[cb]=t.binary(read(cb));t.verify_loaded(after[cb])
 ct=find(client,'ItemInfo.txt',False)
 if ct:after[ct]=t.text(read(ct))[0]
 paths=[assets/n for n in ('items.json','life-items.json','owner-city-shops.json')]
 values=t.metadata(*[json.loads(read(p)) for p in paths],names)
 for p,v in zip(paths,values):after[p]=encode(v)
 ledgerpath=resource/'owner-city-shops-v2.json';ledger=json.loads(read(ledgerpath))
 hashes=ledger.get('installed_sha256')
 if not isinstance(hashes,dict):raise ValueError('Missing existing shop proof')
 for name,digest in hashes.items():
  rel=Path(name);p=(resource/rel).resolve()
  if rel.is_absolute() or '..' in rel.parts or resource not in p.parents:raise ValueError('Unsafe shop proof path')
  if sha(read(p))!=digest:raise ValueError('Existing shop proof differs: '+name)
  if p in after:hashes[name]=sha(after[p])
 if 'client_sha256' in ledger:ledger['client_sha256']=sha(after[cb]);ledger['client_path']=str(cb)
 ledger['owner_economy05']={'fruit_native_ids_fixed':True,'chest_armour_levels':[30,40,50,60]}
 after[ledgerpath]=encode(ledger)
 return anchors,before,{p:b for p,b in after.items() if b!=before[p]}
def apply(exe,client,assets,preview=False):
 anchors,before,after=plan(exe,client,assets)
 if not after:return {'already_installed':True}
 if preview:return {'preview':True,'changed_files':[str(p) for p in after]}
 resource=anchors['server'];stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
 backup=resource/('owner-economy05-backup-'+stamp);backup.mkdir();rows=[]
 for p,b in after.items():
  scope=next(k for k,root in anchors.items() if root in p.parents);name=p.relative_to(anchors[scope]);save=backup/scope/name;save.parent.mkdir(parents=True,exist_ok=True)
  with save.open('xb') as f:f.write(before[p])
  if save.read_bytes()!=before[p]:raise ValueError('Backup verification failed')
  rows.append({'scope':scope,'name':name.as_posix(),'backup':save.relative_to(resource).as_posix(),'before':sha(before[p]),'after':sha(b)})
 receipt=resource/RECEIPT;written=[]
 try:
  stopped()
  for p,b in before.items():
   if p.read_bytes()!=b:raise ValueError('File changed during preparation: '+str(p))
  for p in sorted(after,key=lambda p:p==resource/NPC):atomic(p,after[p]);written.append(p)
  for p,b in after.items():
   if p.read_bytes()!=b:raise ValueError('Written file verification failed')
  atomic(receipt,encode({'schema':1,'anchors':{k:str(v) for k,v in anchors.items()},'files':rows,'live_gameplay_verified':False}))
 except BaseException:
  for p in reversed(written):
   if p.read_bytes()==after[p]:atomic(p,before[p])
  raise
 return {'installed':True,'backup':str(backup),'changed_files':len(after)}
def restore(exe):
 stopped();resource=exe.resolve().parent/'resource';receipt=resource/RECEIPT;r=json.loads(receipt.read_bytes());proposed={};current={}
 if Path(r['anchors']['server']).resolve()!=resource:raise ValueError('Receipt server differs')
 for row in r['files']:
  p=target(row,r['anchors']);save=(resource/row['backup']).resolve()
  if resource not in save.parents:raise ValueError('Unsafe backup path')
  current[p]=p.read_bytes();proposed[p]=save.read_bytes()
  if sha(current[p])!=row['after'] or sha(proposed[p])!=row['before']:raise ValueError('Later changes or damaged backup: '+str(p))
 written=[]
 try:
  for p,b in proposed.items():atomic(p,b);written.append(p)
 except BaseException:
  for p in reversed(written):atomic(p,current[p])
  raise
 receipt.rename(receipt.with_suffix('.restored-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'))
 return {'restored':True}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--exe',type=Path);p.add_argument('--client-table',type=Path);p.add_argument('--assets',type=Path);p.add_argument('--preview',action='store_true');p.add_argument('--restore',action='store_true');a=p.parse_args()
 try:
  def choose(title,folder=False):
   import tkinter as tk
   from tkinter import filedialog
   root=tk.Tk();root.withdraw()
   try:return filedialog.askdirectory(title=title) if folder else filedialog.askopenfilename(title=title)
   finally:root.destroy()
  exe=a.exe or choose('1. Select SERVER GameServer.exe')
  if not exe:print('Cancelled');return
  if a.restore:r=restore(Path(exe))
  else:
   cb=a.client_table or choose('2. Select CLIENT scripts/table/ItemInfo.bin')
   assets=a.assets or choose('3. Select current DOt bots assets folder',True)
   if not cb or not assets:print('Cancelled');return
   client=Path(cb);client=client.parent if client.is_file() else client
   r=apply(Path(exe),client,Path(assets),a.preview)
  print(json.dumps(r,ensure_ascii=False,indent=2))
 except Exception as e:print('ERROR:',str(e));raise SystemExit(1)
if __name__=='__main__':main()

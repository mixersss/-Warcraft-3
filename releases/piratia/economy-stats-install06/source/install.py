"""Server-only native fruit-drop upgrade over Install05; no SQL/client/bot edits."""
import argparse,datetime,hashlib,json,os,subprocess,tempfile
from pathlib import Path
import monster_tables as m
ROOT=Path(__file__).resolve().parent
OLD='6aa77e7c525216863736f6b7cee40f940f6e4aca1e5a3731fd91aa888d207221'
NEW='130417cbc3e7e5f67cfbe719b23e413f784fd419e30ffb9a557e44b871d12ba9'
EXE='f60aa51c8a8d08ee097bc4a6003b5a07dd97f6dc5d6ea8ae4c8425fa3660f6c5'
BEGIN=b'\n-- BEGIN OWNER_FAIRY_POLICY_01\n';END=b'\n-- END OWNER_FAIRY_POLICY_01\n'
NPC=Path('script/MisScript/NpcScript01.lua');RECEIPT='owner-economy06-install.json'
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
  r=subprocess.run(['tasklist','/FI','IMAGENAME eq GameServer.exe','/FO','CSV','/NH'],capture_output=True,check=True)
  if b'gameserver.exe' in r.stdout.lower():raise ValueError('Close all GameServer.exe and bots first')
def find(root,name):
 matches=[p for p in root.iterdir() if p.name.casefold()==name.casefold()]
 if len(matches)!=1:raise ValueError('Missing/ambiguous file '+name)
 return matches[0]
def safe(resource,name):
 rel=Path(name);p=(resource/rel).resolve()
 if rel.is_absolute() or '..' in rel.parts or resource not in p.parents:raise ValueError('Unsafe receipt path')
 return p
def plan(exe):
 stopped();exe=exe.resolve();resource=exe.parent/'resource'
 if sha(exe.read_bytes())!=EXE:raise ValueError('Unknown GameServer.exe; no changes made')
 rp=resource/RECEIPT
 if rp.exists():
  receipt=json.loads(rp.read_bytes())
  if Path(receipt['resource']).resolve()!=resource:raise ValueError('Receipt server differs')
  for row in receipt['files']:
   if sha(safe(resource,row['name']).read_bytes())!=row['after']:raise ValueError('Installed file later changed: '+row['name'])
  return resource,{}, {},0
 if not (resource/'owner-economy05-install.json').is_file():raise ValueError('Install05 must be installed first')
 before={};after={}
 def read(p):
  if p not in before:before[p]=p.read_bytes()
  return before[p]
 m.validate_items(read(find(resource,'ItemInfo.bin')))
 source=read(resource/NPC)
 if source.count(BEGIN)!=1 or source.count(END)!=1:raise ValueError('Unknown policy markers')
 start=source.index(BEGIN)+len(BEGIN);end=source.index(END,start)
 if sha(source[start:end])!=OLD:raise ValueError('Current policy is not the known Install05; no replacement')
 new=(ROOT/'fairy_policy.lua').read_bytes()
 if sha(new)!=NEW:raise ValueError('Upgrade policy changed')
 after[resource/NPC]=source[:start]+new+source[end:]
 txt=find(resource,'CharacterInfo.txt');binary=find(resource,'CharacterInfo.bin')
 after[txt],after[binary],count=m.transform(read(txt),read(binary))
 ledgerpath=resource/'owner-city-shops-v2.json';ledger=json.loads(read(ledgerpath));hashes=ledger.get('installed_sha256')
 if not isinstance(hashes,dict):raise ValueError('Missing existing shop proof')
 for name,digest in hashes.items():
  p=safe(resource,name)
  if sha(read(p))!=digest:raise ValueError('Existing shop proof differs: '+name)
  if p in after:hashes[name]=sha(after[p])
 ledger['owner_economy06']={'native_fruit_slots':m.IDS,'fruit_roll_percent':3,'monster_definitions':count}
 after[ledgerpath]=encode(ledger)
 return resource,before,after,count
def apply(exe,preview=False):
 resource,before,after,count=plan(exe)
 if not after:return {'already_installed':True}
 if preview:return {'preview':True,'monster_definitions':count,'changed_files':[str(p) for p in after]}
 backup=resource/('owner-economy06-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir();rows=[]
 for p,b in after.items():
  rel=p.relative_to(resource);save=backup/rel;save.parent.mkdir(parents=True,exist_ok=True)
  with save.open('xb') as f:f.write(before[p])
  if save.read_bytes()!=before[p]:raise ValueError('Backup failed')
  rows.append({'name':rel.as_posix(),'backup':save.relative_to(resource).as_posix(),'before':sha(before[p]),'after':sha(b)})
 written=[]
 try:
  stopped()
  for p,b in before.items():
   if p.read_bytes()!=b:raise ValueError('File changed during preparation: '+str(p))
  for p in sorted(after,key=lambda p:p==resource/NPC):atomic(p,after[p]);written.append(p)
  for p,b in after.items():
   if p.read_bytes()!=b:raise ValueError('Written verification failed')
  atomic(resource/RECEIPT,encode({'schema':1,'resource':str(resource),'files':rows,'monster_definitions':count,'live_gameplay_verified':False}))
 except BaseException:
  for p in reversed(written):
   if p.read_bytes()==after[p]:atomic(p,before[p])
  raise
 return {'installed':True,'monster_definitions':count,'backup':str(backup)}
def restore(exe):
 stopped();resource=exe.resolve().parent/'resource';receipt=resource/RECEIPT;r=json.loads(receipt.read_bytes());old={};current={}
 if Path(r['resource']).resolve()!=resource:raise ValueError('Receipt server differs')
 for row in r['files']:
  p=safe(resource,row['name']);old[p]=safe(resource,row['backup']).read_bytes();current[p]=p.read_bytes()
  if sha(old[p])!=row['before'] or sha(current[p])!=row['after']:raise ValueError('Later changes or damaged backup: '+str(p))
 written=[]
 try:
  for p,b in old.items():atomic(p,b);written.append(p)
 except BaseException:
  for p in reversed(written):atomic(p,current[p])
  raise
 receipt.rename(receipt.with_suffix('.restored-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'))
 return {'restored':True}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--exe',type=Path);p.add_argument('--preview',action='store_true');p.add_argument('--restore',action='store_true');a=p.parse_args()
 try:
  path=a.exe
  if not path:
   import tkinter as tk
   from tkinter import filedialog
   root=tk.Tk();root.withdraw();path=filedialog.askopenfilename(title='Select stopped SERVER GameServer.exe');root.destroy()
  if not path:print('Cancelled');return
  print(json.dumps(restore(Path(path)) if a.restore else apply(Path(path),a.preview),ensure_ascii=False,indent=2))
 except Exception as e:print('ERROR:',str(e));raise SystemExit(1)
if __name__=='__main__':main()

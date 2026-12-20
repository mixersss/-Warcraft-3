"""Repair the exact supplied ItemInfo TXT and verify native regeneration."""
import argparse,datetime,hashlib,json,os,struct,tempfile,time
from pathlib import Path
from core import SCHEMAS,FRUITS,catalogue,read,u32
ROOT=Path(__file__).resolve().parent
SOURCE_SHA='4972a715d3769edcf43b3c807ff6ae9dc9ca791e19db50623059960613451742'
POLICY_SHA='e3a0dbf8b39525c5a72a9391994fd5796ea73c24b85db65cc2240a351d7a4e7a'
OLD_POLICY_SHA='130417cbc3e7e5f67cfbe719b23e413f784fd419e30ffb9a557e44b871d12ba9'
BEGIN=b'\n-- BEGIN OWNER_FAIRY_POLICY_01\n';END=b'\n-- END OWNER_FAIRY_POLICY_01\n'
NPC=Path('script/MisScript/NpcScript01.lua')
RECEIPT='owner-item-loader-fix01.json'
REMOVED_IDS=set(range(6400,6408))|set(range(6410,6440))|set(range(6450,6490))
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(x):return (json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
def atomic(p,b):
 fd,tmp=tempfile.mkstemp(prefix=p.name+'.tmp-',dir=p.parent)
 try:
  with os.fdopen(fd,'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def safe(resource,name):
 rel=Path(name);p=(resource/rel).resolve()
 if rel.is_absolute() or '..' in rel.parts or resource not in p.parents:raise ValueError('Unsafe receipt path')
 return p
def find(root,name):
 found=[p for p in root.iterdir() if p.name.casefold()==name.casefold()]
 if len(found)!=1:raise ValueError('Missing/ambiguous '+name)
 return found[0]
def stopped():
 if os.name=='nt':
  from windows_reader import processes
  if any(name.casefold()=='gameserver.exe' for _,name in processes()):raise ValueError('Stop all GameServer.exe and bots first')
def normalize(raw):
 if sha(raw)!=SOURCE_SHA:raise ValueError('ItemInfo.txt differs from the submitted version; nothing changed')
 kept=[];quarantine=[];ids={};bad=[];first=None;fields=None
 for n,line in enumerate(raw.splitlines(keepends=True),1):
  body=line.rstrip(b'\r\n');c=body.split(b'\t')
  if c[0].strip().isdigit():
   identity=int(c[0])
   if identity>=6000:
    quarantine.append(line);bad.append(identity)
    if first is None:first={'line':n,'id':identity}
    continue
   if len(body)>=2048 or b'//' in body or b'\0' in body:raise ValueError('Unsupported native TXT row '+str(n))
   if fields is None:fields=len(c)
   if len(c)!=fields:raise ValueError('Native TXT column count differs at '+str(n))
   ids[identity]=c
  kept.append(line)
 if set(bad)!=REMOVED_IDS or len(bad)!=78:raise ValueError('Unexpected unsupported item ID set')
 for identity in FRUITS:
  row=ids.get(identity)
  if not row or int(row[10])!=31 or row[86]!=b'OwnerConsumeFruit04':raise ValueError('Expected fruit TXT entry missing')
 fixed=b''.join(kept)
 return fixed,b''.join(quarantine),{'first_native_stop':first,'quarantined_ids':bad,'native_columns':fields,'valid_unique_ids':len(ids),'ids':sorted(ids)}
def prepare(exe,preview=False):
 stopped();exe=exe.resolve();resource=exe.parent/'resource'
 if sha(exe.read_bytes())!=SCHEMAS['GameServer.exe']['sha256']:raise ValueError('Unknown GameServer.exe')
 receipt=resource/RECEIPT
 if receipt.exists():
  r=json.loads(receipt.read_bytes())
  if Path(r['resource']).resolve()!=resource:raise ValueError('Receipt server differs')
  text=safe(resource,r['text_name'])
  if sha(text.read_bytes())!=r['fixed_text_sha256']:raise ValueError('TXT was edited after repair')
  return r
 text=find(resource,'ItemInfo.txt');binary=find(resource,'ItemInfo.bin');ledgerpath=resource/'owner-city-shops-v2.json'
 before={p:p.read_bytes() for p in (text,binary,ledgerpath,resource/NPC)};fixed,quarantine,analysis=normalize(before[text]);ledger=json.loads(before[ledgerpath])
 source=before[resource/NPC]
 if source.count(BEGIN)!=1 or source.count(END)!=1:raise ValueError('Unknown existing owned policy markers')
 start=source.index(BEGIN)+len(BEGIN);end=source.index(END,start)
 if sha(source[start:end])!=OLD_POLICY_SHA:raise ValueError('Current policy is not the known Install06; no replacement')
 payload=(ROOT/'fairy_policy.lua').read_bytes()
 if sha(payload)!=POLICY_SHA:raise ValueError('New policy differs from verified release')
 newnpc=source[:start]+payload+source[end:]
 rawbin=before[binary]
 if len(rawbin)<4 or struct.unpack_from('<I',rawbin)[0]!=868 or (len(rawbin)-4)%868:raise ValueError('Unknown existing item BIN format')
 fruit_rows={struct.unpack_from('<I',rawbin,o+100)[0]:rawbin[o:o+868] for o in range(4,len(rawbin),868) if struct.unpack_from('<I',rawbin,o+100)[0] in FRUITS}
 if set(fruit_rows)!=set(FRUITS) or any(struct.unpack_from('<I',row)[0]!=1 or struct.unpack_from('<I',row,108)[0]!=identity or struct.unpack_from('<h',row,308)[0]!=31 for identity,row in fruit_rows.items()):raise ValueError('Install05 fruit BIN registration repair is required first')
 hashes=ledger.get('installed_sha256')
 if not isinstance(hashes,dict):raise ValueError('Missing shop installation proof')
 keys={}
 for p in (text,binary):
  matches=[name for name in hashes if name.casefold()==p.relative_to(resource).as_posix().casefold()]
  if len(matches)!=1:raise ValueError('Missing/ambiguous item file in shop proof')
  keys[p]=matches[0]
 checked={}
 for name,digest in hashes.items():
  p=safe(resource,name);checked[p]=p.read_bytes()
  if sha(checked[p])!=digest:raise ValueError('Existing shop proof differs: '+name)
 if preview:return {'phase':'preview','analysis':analysis,'no_files_changed':True}
 backup=resource/('owner-item-loader-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir();files=[]
 for p,b in before.items():
  name=p.relative_to(resource).as_posix();saved=backup/name;saved.parent.mkdir(parents=True,exist_ok=True)
  with saved.open('xb') as f:f.write(b)
  if saved.read_bytes()!=b:raise ValueError('Backup verification failed')
  files.append({'name':name,'backup':saved.relative_to(resource).as_posix(),'before':sha(b)})
 sidecar=backup/'unsupported-ids-not-loaded.txt';sidecar.write_bytes(quarantine)
 if sidecar.read_bytes()!=quarantine:raise ValueError('Quarantine backup verification failed')
 hashes[keys[text]]=sha(fixed)
 npc_keys=[name for name in hashes if name.casefold()==NPC.as_posix().casefold()]
 if len(npc_keys)!=1:raise ValueError('Missing/ambiguous NPC policy in shop proof')
 hashes[npc_keys[0]]=sha(newnpc)
 ledger['owner_item_loader_fix01']={'phase':'prepared','original_txt_sha256':SOURCE_SHA,'fixed_txt_sha256':sha(fixed),'quarantined_ids':analysis['quarantined_ids'],'ap_before60':5,'ap_after60':7,'ap_tenth_level_total':15,'fruit_roll_percent':8}
 prepared_ledger=encode(ledger)
 r={'schema':1,'phase':'prepared','resource':str(resource),'exe':str(exe),'text_name':text.name,'binary_name':binary.name,'ledger_name':ledgerpath.name,
    'fixed_text_sha256':sha(fixed),'prepared_ledger_sha256':sha(prepared_ledger),'policy_sha256':sha(payload),'policy_file_sha256':sha(newnpc),'binary_proof_key':keys[binary],'analysis':analysis,'files':files,'backup':backup.name,'native_verification_required':True}
 written=[]
 try:
  stopped()
  for p,b in {**checked,**before}.items():
   if p.read_bytes()!=b:raise ValueError('File changed during preparation')
  atomic(text,fixed);written.append(text);atomic(resource/NPC,newnpc);written.append(resource/NPC);atomic(ledgerpath,prepared_ledger);written.append(ledgerpath);atomic(receipt,encode(r))
 except BaseException:
  for p in reversed(written):atomic(p,before[p])
  raise
 return r
def native_binary_matches(mem,base,binary,expected_ids):
 """The native writer serializes bExist rows in ID order, after TXT parsing."""
 if len(binary)<4 or struct.unpack_from('<I',binary)[0]!=868 or (len(binary)-4)%868:raise ValueError('Native BIN not complete yet')
 rows={}
 for off in range(4,len(binary),868):
  row=binary[off:off+868];identity=struct.unpack_from('<I',row,100)[0]
  if identity in rows or struct.unpack_from('<I',row)[0]!=1:raise ValueError('Unexpected native BIN record')
  if struct.unpack_from('<I',row,4)[0]!=identity or struct.unpack_from('<I',row,108)[0]!=identity:raise ValueError('Native BIN identity mismatch')
  rows[identity]=row
 if set(rows)!=set(expected_ids):raise ValueError('Native BIN does not contain every valid TXT item')
 table=u32(mem,base+SCHEMAS['GameServer.exe']['table_rva']);header=read(mem,table,0x6c);start,cap=struct.unpack_from('<ii',header,4);array=struct.unpack_from('<I',header,0x68)[0]
 if start!=0 or cap!=6000:raise ValueError('Unexpected native item table capacity')
 # Only static item catalogue bytes are read. No player/account memory.
 chunks=[];size=cap*868
 for offset in range(0,size,65536):chunks.append(read(mem,array+offset,min(65536,size-offset)))
 memory=b''.join(chunks);loaded={identity for identity in range(cap) if struct.unpack_from('<I',memory,identity*868)[0]==1}
 if loaded!=set(expected_ids):raise ValueError('Loaded native catalogue differs from valid TXT items')
 for identity,row in rows.items():
  if memory[identity*868:(identity+1)*868]!=row:raise ValueError('Native BIN/RAM record differs: '+str(identity))
 return len(rows)
def finalize(resource,r,binary,proof):
 text=safe(resource,r['text_name']);binpath=safe(resource,r['binary_name']);ledgerpath=safe(resource,r['ledger_name'])
 if not proof.get('native_bin_matches_memory') or proof.get('fruit_count')!=5 or proof.get('verified_rows')!=r['analysis']['valid_unique_ids']:raise ValueError('Native verification has not succeeded')
 if sha(text.read_bytes())!=r['fixed_text_sha256'] or binpath.read_bytes()!=binary or sha((resource/NPC).read_bytes())!=r['policy_file_sha256']:raise ValueError('Catalogue/policy changed during native verification')
 current_ledger=ledgerpath.read_bytes()
 if sha(current_ledger)!=r['prepared_ledger_sha256']:raise ValueError('Shop proof changed during verification')
 ledger=json.loads(current_ledger);ledger['installed_sha256'][r['binary_proof_key']]=sha(binary);ledger['owner_item_loader_fix01']['phase']='verified';newledger=encode(ledger)
 r=dict(r,phase='verified',native_verification_required=False,native_proof=proof)
 for row in r['files']:
  p=safe(resource,row['name']);row['after']=sha(newledger if p==ledgerpath else p.read_bytes())
 try:atomic(ledgerpath,newledger);atomic(resource/RECEIPT,encode(r))
 except BaseException:atomic(ledgerpath,current_ledger);raise
 return r
def verify_live(exe,seconds=240):
 if os.name!='nt':raise ValueError('Live verification must run on the Windows server PC')
 from windows_reader import Process,processes
 exe=exe.resolve();resource=exe.parent/'resource';receipt=resource/RECEIPT;r=json.loads(receipt.read_bytes())
 if Path(r['resource']).resolve()!=resource:raise ValueError('Receipt server differs')
 if r['phase']=='verified':
  for row in r['files']:
   if sha(safe(resource,row['name']).read_bytes())!=row['after']:raise ValueError('Repaired file was later edited: '+row['name'])
  return {'phase':'verified','already_repaired':True,'native_proof':r.get('native_proof')}
 print('TXT repaired. START ALL GAMESERVERS NOW; keep this window open.')
 print('Waiting for loaded fruits5/5 and native BIN verification...')
 started=time.monotonic();stable_since=started;last_pids=set();last_error='No matching GameServer processes yet';last_status=0;last_file=None;stable_file=0
 while time.monotonic()-started<seconds:
  readers=[]
  try:
   for pid,name in processes():
    if name.casefold()!='gameserver.exe':continue
    process=None
    try:
     process=Process(pid,name)
     if os.path.normcase(str(Path(process.path).resolve()))!=os.path.normcase(str(exe)):process.close();continue
     if sha(Path(process.path).read_bytes())!=SCHEMAS['GameServer.exe']['sha256']:process.close();continue
     readers.append(process)
    except (OSError,ValueError):
     if process:process.close()
   pids={p.pid for p in readers}
   if pids!=last_pids:stable_since=time.monotonic();last_pids=pids
   if readers:
    states=[catalogue(p.read,p.base,SCHEMAS['GameServer.exe']) for p in readers]
    counts=[s.get('fruit_registered_count',0) for s in states];last_error='Loaded fruit counts: '+str(counts)
    if all(n==5 for n in counts) and time.monotonic()-stable_since>=5:
     binary=safe(resource,r['binary_name']).read_bytes();digest=sha(binary)
     if digest==last_file:stable_file+=1
     else:last_file=digest;stable_file=0
     if stable_file>=2:
      count=native_binary_matches(readers[0].read,readers[0].base,binary,r['analysis']['ids'])
      proof={'native_bin_matches_memory':True,'fruit_count':5,'verified_rows':count,'server_processes':len(readers),'pids':sorted(pids),'native_bin_sha256':digest}
      finalize(resource,r,binary,proof)
      return {'phase':'verified','fruit_count_in_each_server':5,'server_processes':len(readers),'native_rows_verified':count,'backup':r['backup']}
  except (OSError,ValueError) as e:last_error=str(e)
  finally:
   for process in readers:process.close()
  if time.monotonic()-last_status>=5:print(last_error);last_status=time.monotonic()
  time.sleep(1)
 return {'phase':'prepared','native_verification_pending':True,'reason':last_error,'next':'Start servers and run VERIFY-LIVE.cmd; do not reinstall older patches'}
def restore(exe):
 stopped();resource=exe.resolve().parent/'resource';receipt=resource/RECEIPT;r=json.loads(receipt.read_bytes());old={};current={}
 for row in r['files']:
  p=safe(resource,row['name']);old[p]=safe(resource,row['backup']).read_bytes();current[p]=p.read_bytes()
  expected=row.get('after')
  if expected is None:
   expected=r['fixed_text_sha256'] if row['name']==r['text_name'] else r['prepared_ledger_sha256'] if row['name']==r['ledger_name'] else r['policy_file_sha256'] if row['name']==NPC.as_posix() else row['before']
  if sha(old[p])!=row['before'] or sha(current[p])!=expected:raise ValueError('Later changes or unfinished native rebuild; verify first: '+str(p))
 written=[]
 try:
  for p,b in old.items():atomic(p,b);written.append(p)
 except BaseException:
  for p in reversed(written):atomic(p,current[p])
  raise
 receipt.rename(receipt.with_suffix('.restored-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json'))
 return {'restored':True}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--exe',type=Path);p.add_argument('--preview',action='store_true');p.add_argument('--verify',action='store_true');p.add_argument('--restore',action='store_true');p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
 try:
  path=a.exe
  if not path:
   import tkinter as tk
   from tkinter import filedialog
   root=tk.Tk();root.withdraw();path=filedialog.askopenfilename(title='Select SERVER GameServer.exe');root.destroy()
  if not path:print('Cancelled');return
  exe=Path(path).resolve()
  if a.restore:result=restore(exe)
  elif a.verify:result=verify_live(exe)
  elif a.preview or a.prepare_only:result=prepare(exe,a.preview)
  else:
   rp=exe.parent/'resource'/RECEIPT
   if not rp.exists():prepare(exe)
   result=verify_live(exe)
  atomic(ROOT/'item-load-fix-report.json',encode(result));print(json.dumps(result,ensure_ascii=False,indent=2))
  if result.get('phase')=='verified':print('DONE: all five fruits are loaded in every detected server.')
 except KeyboardInterrupt:
  atomic(ROOT/'item-load-fix-report.json',encode({'phase':'prepared','verification_interrupted':True,'next':'Run VERIFY-LIVE.cmd with servers running'}));print('Verification paused; use VERIFY-LIVE.cmd to resume.')
 except Exception as e:
  atomic(ROOT/'item-load-fix-report.json',encode({'error':str(e)}));print('ERROR:',str(e));raise SystemExit(1)
if __name__=='__main__':main()

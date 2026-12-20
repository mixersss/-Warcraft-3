"""Read-only live fruit diagnostics for the two exact uploaded executables."""
import argparse,datetime,hashlib,json,os,tempfile,time
from pathlib import Path
from core import SCHEMAS,FRUITS,catalogue,ground_pool
ROOT=Path(__file__).resolve().parent
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def save(path,data):
 fd,tmp=tempfile.mkstemp(prefix=path.name+'.tmp-',dir=path.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def find_logs(executable):
 root=Path(executable).parent;found=[]
 direct=root/'owner_fruit06.log'
 if direct.is_file():found.append(direct)
 for name in ('log','logs'):
  parent=root/name
  if not parent.is_dir():continue
  for directory,children,files in os.walk(parent):
   if len(Path(directory).relative_to(parent).parts)>=4:children[:]=[]
   if 'owner_fruit06.log' in files:found.append(Path(directory)/'owner_fruit06.log')
   if len(found)>=8:return found
 return found
def read_log_tail(path):
 with path.open('rb') as f:
  f.seek(0,2);size=f.tell();f.seek(max(0,size-8192));raw=f.read(8192)
 return size,raw.decode('cp1251',errors='replace').splitlines()[-32:]
def update_observations(entry,pool,previous):
 current=set();seen=entry.setdefault('fruit_observations',[])
 for fruit in pool.get('fruits',[]):
  if not fruit['mapped']:continue
  key=(fruit['item_id'],fruit['world_id'],fruit['map_link'],fruit['object']);current.add(key)
  old=next((x for x in seen if (x['item_id'],x['world_id'],x['map_link'],x['object'])==key),None)
  if old is None:
   old=dict(fruit,first_seen_utc=now(),last_seen_utc=now(),observations=0,confirmed_on_consecutive_samples=False)
   if len(seen)<200:seen.append(old)
  old['observations']+=1;old['last_seen_utc']=now()
  if key in previous:old['confirmed_on_consecutive_samples']=True
 entry['ground_fruit_confirmed_in_server_pool']=any(x['confirmed_on_consecutive_samples'] for x in seen)
 return current
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seconds',type=int,default=180);p.add_argument('--output',type=Path,default=ROOT/'fruit-live-report.json');a=p.parse_args()
 if os.name!='nt':raise SystemExit('Run this tool on the Windows PC running GameServer and the game.')
 if not 1<=a.seconds<=1800:raise SystemExit('Duration must be between1 and1800 seconds')
 from windows_reader import Process,processes
 report={'schema':1,'tool':'FruitLiveCheck01','started_utc':now(),'read_only':True,'processes':{},'errors':[]}
 live={};prior={};log_states={};started=time.monotonic();last_status=0
 print('READ-ONLY CHECK: keep GameServer and your game running. Kill mobs as usual.')
 print('No server restart or installation. Ctrl+C saves and stops the check.')
 print('Output:',a.output)
 try:
  while time.monotonic()-started<a.seconds:
   try:running=dict(processes())
   except OSError as e:report['errors'].append({'utc':now(),'stage':'enumerate','message':str(e)});break
   for pid in list(live):
    if pid not in running:live.pop(pid)[0].close()
   for pid,filename in running.items():
    kind=next(name for name in SCHEMAS if name.casefold()==filename.casefold());schema=SCHEMAS[kind]
    entry=report['processes'].setdefault(str(pid),{'kind':kind,'pid':pid})
    if pid not in live:
     process=None
     try:
      process=Process(pid,filename);digest=hashlib.sha256(Path(process.path).read_bytes()).hexdigest()
      entry.update(executable=process.path,sha256=digest,image_base=hex(process.base),supported=digest==schema['sha256'])
      if not entry['supported']:process.close();continue
      live[pid]=(process,schema);prior[pid]=set()
      entry.pop('attach_error',None)
      if kind=='GameServer.exe':
       entry['loot_logs']=[]
       try:paths=find_logs(process.path)
       except OSError as e:paths=[];entry['log_discovery_error']=str(e)
       for path in paths:
        try:
         size,tail=read_log_tail(path);row={'path':str(path),'historical_tail_at_start':tail,'new_lines':[]};entry['loot_logs'].append(row)
         log_states[(pid,str(path))]=(size,b'',row)
        except OSError as e:entry['loot_logs'].append({'path':str(path),'read_error':str(e)})
     except (OSError,ValueError) as e:
      if process:process.close()
      live.pop(pid,None)
      entry['attach_error']=str(e);continue
    process,schema=live[pid]
    try:
     entry['catalogue']=catalogue(process.read,process.base,schema);entry['last_sample_utc']=now();entry['samples']=entry.get('samples',0)+1
     if kind=='GameServer.exe':
      pool=ground_pool(process.read,process.base,schema);entry['ground_pool']=pool
      if pool.get('ready'):
       entry['maximum_ground_used_observed']=max(entry.get('maximum_ground_used_observed',0),pool['used'])
       entry['saturation_observed']=entry.get('saturation_observed',False) or pool['saturated']
       prior[pid]=update_observations(entry,pool,prior[pid])
     entry.pop('sample_error',None)
    except (OSError,ValueError) as e:entry['sample_error']=str(e)
   for (pid,name),(offset,partial,row) in list(log_states.items()):
    try:
     path=Path(name);size=path.stat().st_size
     if size<offset:offset=0;partial=b''
     if size>offset:
      with path.open('rb') as f:f.seek(offset);data=f.read(min(size-offset,32768));offset=f.tell()
      pieces=(partial+data).split(b'\n');partial=pieces.pop()
      for raw in pieces:
       line=raw.decode('cp1251',errors='replace').strip()
       if ('SELECTED item=' in line or 'ACTIVE:' in line) and len(row['new_lines'])<200:row['new_lines'].append({'observed_utc':now(),'line':line})
     log_states[(pid,name)]=(offset,partial,row)
    except OSError as e:row['read_error']=str(e)
   report['updated_utc']=now();save(a.output,report)
   if time.monotonic()-last_status>=5:
    last_status=time.monotonic()
    for pid,entry in report['processes'].items():
     c=entry.get('catalogue',{});n=c.get('fruit_registered_count','?');pool=entry.get('ground_pool',{})
     print(entry['kind'],'PID',pid,'loaded fruits',str(n)+'/5',
           'ground '+str(pool.get('used','?'))+'/'+str(pool.get('capacity','?')) if entry['kind']=='GameServer.exe' else '',
           'FRUIT IN WORLD CONFIRMED' if entry.get('ground_fruit_confirmed_in_server_pool') else '',
           entry.get('attach_error') or entry.get('sample_error') or ('unsupported executable' if entry.get('supported') is False else ''))
    if not running:print('No GameServer.exe/Game.exe found. Start them normally; check continues.')
   time.sleep(1)
 except KeyboardInterrupt:print('\nStopping check...')
 finally:
  for process,_ in live.values():process.close()
  report['finished_utc']=now();save(a.output,report)
 print('DONE. Send fruit-live-report.json from this folder.')
if __name__=='__main__':main()

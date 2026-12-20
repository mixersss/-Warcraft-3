"""Private-copy 04 ->05 ->06 upgrade, full preservation and rollback tests.
Arguments: server copy, client BIN, bot assets, overlay, installer04, installer05.
"""
import sys,subprocess,tempfile,shutil,json,struct,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install as i
import monster_tables as m
server,clientbin,assets,overlay,old04,old05=map(Path,sys.argv[1:])
def snap(root):return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file() and 'backup-' not in str(p)}
with tempfile.TemporaryDirectory(prefix='pko-economy06-') as tmp:
 root=Path(tmp);s=root/'server';shutil.copytree(server,s)
 c=root/'client/scripts/table';c.mkdir(parents=True);shutil.copy2(clientbin,c/'ItemInfo.bin')
 a=root/'bots/assets';a.mkdir(parents=True)
 for name in ('items.json','life-items.json'):shutil.copy2(assets/name,a/name)
 shutil.copy2(overlay,a/'owner-city-shops.json');exe=s/'GameServer.exe';resource=s/'resource'
 for installer in (old04,old05):
  r=subprocess.run([sys.executable,str(installer),'--exe',str(exe),'--client-table',str(c/'ItemInfo.bin'),'--assets',str(a)],capture_output=True,text=True)
  assert r.returncode==0,r.stdout+r.stderr
 before=snap(root);assert i.apply(exe,True)['preview'];assert before==snap(root)
 r=i.apply(exe);assert r['installed'];assert r['monster_definitions']==608
 after=snap(root);old=m.records(before['server/resource/CharacterInfo.bin'],968);new=m.records((resource/'CharacterInfo.bin').read_bytes(),968)
 changed=0
 for identity,(_,record) in old.items():
  actual=new[identity][1]
  if record!=actual:
   changed+=1;assert actual[:428]==record[:428] and actual[508:]==record[508:]
   assert [struct.unpack_from('<ii',actual,428+j*8) for j in range(10)]==m.EXPECTED
 assert changed==608
 # Every record's native five slot IDs and Lua rate signature agree with TXT.
 for line in (resource/'CharacterInfo.txt').read_bytes().splitlines():
  cols=line.split(b'\t')
  if len(cols)>60 and cols[0].isdigit() and cols[4]==b'5':
   assert list(map(int,cols[46].split(b',')))==m.IDS+[0]*5
   assert list(map(int,cols[47].split(b',')))==[1]*5+[0]*5
 receipt=json.loads((resource/i.RECEIPT).read_bytes());allowed={'server/resource/'+row['name'] for row in receipt['files']}
 assert all(after[k]==b for k,b in before.items() if k not in allowed)
 assert len(receipt['files'])==4
 assert i.apply(exe)['already_installed']
 ledger=json.loads((resource/'owner-city-shops-v2.json').read_bytes())
 assert all(hashlib.sha256((resource/name).read_bytes()).hexdigest()==digest for name,digest in ledger['installed_sha256'].items())
 assert i.restore(exe)['restored'];restored=snap(root);assert all(restored[k]==v for k,v in before.items())
 print('PASS: 608 native monster fruit tables; TXT/BIN agreement; all other monster/item/client/bot bytes preserved; preview/idempotence/restore/proof')
 original=i.atomic;calls=[0]
 def failing(path,data):
  calls[0]+=1
  if calls[0]==3:raise OSError('injected disk failure')
  return original(path,data)
 i.atomic=failing;snapshot=snap(root)
 try:i.apply(exe)
 except OSError:pass
 else:raise AssertionError('Expected injected write failure')
 assert snap(root)==snapshot;i.atomic=original
 # Reject altered tables before replacing any file.
 p=resource/'CharacterInfo.bin';b=bytearray(p.read_bytes());monster_id=next(int(c[0]) for line in (resource/'CharacterInfo.txt').read_bytes().splitlines() if len(c:=line.split(b'\t'))>60 and c[0].isdigit() and c[4]==b'5');off=m.records(b,968)[monster_id][0];struct.pack_into('<ii',b,off+428,1000,1);p.write_bytes(b);snapshot=snap(root)
 try:i.apply(exe)
 except ValueError:pass
 else:raise AssertionError('Changed native table unexpectedly accepted')
 assert snap(root)==snapshot
 print('PASS: injected failure rolls back; unknown native loot tables refuse all writes')

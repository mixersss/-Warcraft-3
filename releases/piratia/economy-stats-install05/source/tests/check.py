"""Private-copy integration. Arguments: server, client BIN, bot assets, overlay, old04 installer, uploaded BIN."""
import sys,tempfile,shutil,subprocess,json,hashlib,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install as i
import tables as t
server,clientbin,assets,overlay,oldinstaller,uploaded=map(Path,sys.argv[1:])
def snap(root):return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file() and 'backup-' not in str(p)}
# This regression MUST fail on the owner's submitted native BIN.
raw=uploaded.read_bytes()
try:t.verify_loaded(raw)
except ValueError as e:assert 'cannot resolve fruit' in str(e)
else:raise AssertionError('Old registration bug was not reproduced')
repaired=t.binary(raw);loaded=t.verify_loaded(repaired)
assert t.binary(repaired)==repaired
old=t.records(raw);new=t.records(repaired);assert old.keys()==new.keys()
for identity,(_,record) in old.items():
 actual=new[identity][1]
 if identity in t.FRUITS:
  assert actual[:8]==record[:8] and actual[80:100]==record[80:100] and actual[104:]==record[104:]
  assert struct.unpack_from('<I',actual,100)[0]==identity
 elif identity in t.PRICES:assert actual[:320]==record[:320] and actual[324:]==record[324:]
 else:assert actual==record
for identity in t.FRUITS:assert loaded[identity][520:600].split(b'\0')[0]==b'OwnerConsumeFruit04'
print('PASS: actual submitted BIN reproduces missing native IDs; repaired five IDs + Apple; unrelated bytes unchanged')
with tempfile.TemporaryDirectory(prefix='pko-economy05-') as tmp:
 root=Path(tmp);s=root/'server';shutil.copytree(server,s)
 c=root/'client/scripts/table';c.mkdir(parents=True);shutil.copy2(clientbin,c/'ItemInfo.bin')
 a=root/'bots/assets';a.mkdir(parents=True)
 for name in ('items.json','life-items.json'):shutil.copy2(assets/name,a/name)
 shutil.copy2(overlay,a/'owner-city-shops.json')
 (a.parent/'src').mkdir();(a.parent/'src/sentinel.py').write_text('# preserve Dot\n')
 (a.parent/'data').mkdir();(a.parent/'data/sentinel.json').write_text('{"preserve":true}')
 exe=s/'GameServer.exe';resource=s/'resource'
 r=subprocess.run([sys.executable,str(oldinstaller),'--exe',str(exe),'--client-table',str(c/'ItemInfo.bin'),'--assets',str(a)],capture_output=True,text=True)
 assert r.returncode==0,r.stdout+r.stderr
 before=snap(root);assert i.apply(exe,c,a,True)['preview'];assert before==snap(root)
 assert i.apply(exe,c,a)['installed'];after=snap(root)
 for path in (resource/'ItemInfo.bin',c/'ItemInfo.bin'):t.verify_loaded(path.read_bytes())
 o=json.loads((a/'owner-city-shops.json').read_bytes());npc=next(n for n in o['npcs'] if n['script_function']=='OwnerEquipment')
 assert all(identity in npc['offers'] and npc['menu_pages'][str(identity)]==7 for identity in t.PRICES)
 assert len(set(t.PRICES))==38
 assert npc['menu_labels']['7']==t.LABEL
 assert (a.parent/'src/sentinel.py').read_bytes()==before['bots/src/sentinel.py']
 assert (a.parent/'data/sentinel.json').read_bytes()==before['bots/data/sentinel.json']
 assert (resource/'CharacterInfo.bin').read_bytes()==before['server/resource/CharacterInfo.bin']
 assert (resource/'CharacterInfo.txt').read_bytes()==before['server/resource/CharacterInfo.txt']
 receipt=json.loads((resource/i.RECEIPT).read_bytes());allowed={str(i.target(r,receipt['anchors']).relative_to(root)) for r in receipt['files']}
 assert all(after[k]==b for k,b in before.items() if k not in allowed)
 ledger=json.loads((resource/'owner-city-shops-v2.json').read_bytes())
 assert all(hashlib.sha256((resource/name).read_bytes()).hexdigest()==digest for name,digest in ledger['installed_sha256'].items())
 assert i.apply(exe,c,a)['already_installed']
 # Refuse stale restore without any partial writes.
 p=resource/'ItemInfo.bin';saved=p.read_bytes();p.write_bytes(saved+b'x');snapshot=snap(root)
 try:i.restore(exe)
 except ValueError:pass
 else:raise AssertionError('Later edit was overwritten')
 assert snap(root)==snapshot;p.write_bytes(saved)
 assert i.restore(exe)['restored'];restored=snap(root)
 assert all(restored[k]==v for k,v in before.items())
 print('PASS: upgrade04, preview no writes, all 38 chest offers/prices, same menu page, preserved Dot/loot, exact restore/idempotence')
 # Inject one write failure and require complete rollback.
 original=i.atomic;calls=[0]
 def failing(path,data):
  calls[0]+=1
  if calls[0]==3:raise OSError('injected disk failure')
  return original(path,data)
 i.atomic=failing;snapshot=snap(root)
 try:i.apply(exe,c,a)
 except OSError:pass
 else:raise AssertionError('Injected failure not raised')
 assert snap(root)==snapshot;i.atomic=original
 # Unknown native ID must be rejected before writes.
 b=bytearray((c/'ItemInfo.bin').read_bytes());off=t.records(b)[4283][0];struct.pack_into('<I',b,off+100,1234);(c/'ItemInfo.bin').write_bytes(b);snapshot=snap(root)
 try:i.apply(exe,c,a)
 except ValueError:pass
 else:raise AssertionError('Unknown native ID accepted')
 assert snap(root)==snapshot
 print('PASS: injected write failure rolls back; unknown native identity refuses all writes')

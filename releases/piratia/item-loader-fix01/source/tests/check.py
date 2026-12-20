"""Private input tests; args: actual submitted TXT, actual original GameServer.exe."""
import sys,struct,json,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import repair as r
source,exe_source,old_policy=map(Path,sys.argv[1:]);raw=source.read_bytes();fixed,quarantine,a=r.normalize(raw)
assert a['first_native_stop']=={'line':5208,'id':6400};assert len(a['quarantined_ids'])==78;assert a['valid_unique_ids']==5236
assert b''.join(line for line in raw.splitlines(keepends=True) if not(line.split(b'\t')[0].strip().isdigit() and int(line.split(b'\t')[0])>=6000))==fixed
assert b''.join(line for line in raw.splitlines(keepends=True) if line.split(b'\t')[0].strip().isdigit() and int(line.split(b'\t')[0])>=6000)==quarantine
def native_loaded(text):
 ids=set()
 for line in text.splitlines():
  c=line.split(b'\t')
  if c[0].strip().isdigit():
   identity=int(c[0])
   if identity>=6000:return ids
   ids.add(identity)
 return ids
assert not set(r.FRUITS)&native_loaded(raw);assert set(r.FRUITS)<=native_loaded(fixed)
print('PASS: actual TXT reproduces stop at6400; fixed TXT loads all five;78 unsupported rows preserved separately; every other byte unchanged')
def binary(ids):
 out=bytearray(struct.pack('<I',868))
 for identity in ids:
  row=bytearray(868);struct.pack_into('<II',row,0,1,identity);struct.pack_into('<I',row,100,identity);struct.pack_into('<I',row,108,identity);struct.pack_into('<h',row,308,31 if identity in r.FRUITS else 41);out.extend(row)
 return bytes(out)
binnew=binary(a['ids']);schema=r.SCHEMAS['GameServer.exe'];base=0x400000;table=0x10000000;array=0x20000000
memory=bytearray(6000*868)
for off in range(4,len(binnew),868):
 identity=struct.unpack_from('<I',binnew,off+100)[0];memory[identity*868:(identity+1)*868]=binnew[off:off+868]
header=bytearray(0x6c);struct.pack_into('<ii',header,4,0,6000);struct.pack_into('<I',header,0x68,array)
def mem(address,n):
 if address==base+schema['table_rva']:return struct.pack('<I',table)
 if address==table:return bytes(header[:n])
 if array<=address and address+n<=array+len(memory):return bytes(memory[address-array:address-array+n])
 raise OSError('unmapped')
assert r.native_binary_matches(mem,base,binnew,a['ids'])==5236
bad=bytearray(binnew);bad[-1]^=1
try:r.native_binary_matches(mem,base,bad,a['ids'])
except ValueError:pass
else:raise AssertionError('Changed native output accepted')
print('PASS: complete5236-row native BIN/RAM agreement required; altered BIN refused')
def fixture(root):
 exe=root/'GameServer.exe';shutil.copy2(exe_source,exe);resource=root/'resource';resource.mkdir();(resource/'ItemInfo.txt').write_bytes(raw);(resource/'ItemInfo.bin').write_bytes(binary(r.FRUITS));(resource/'keep.lua').write_bytes(b'preserve Dot and server scripts');npc=resource/r.NPC;npc.parent.mkdir(parents=True);npc.write_bytes(b'-- preserve external prefix\n'+r.BEGIN+old_policy.read_bytes()+r.END+b'-- preserve external suffix\n')
 ledger={'installed_sha256':{n:r.sha((resource/n).read_bytes()) for n in ('ItemInfo.txt','ItemInfo.bin','keep.lua',r.NPC.as_posix())}};(resource/'owner-city-shops-v2.json').write_bytes(r.encode(ledger));return exe,resource
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp);exe,resource=fixture(root);before={p.relative_to(resource).as_posix():p.read_bytes() for p in resource.rglob('*') if p.is_file() and not any('backup-' in q for q in p.parts)}
 assert r.prepare(exe,True)['no_files_changed'];assert {p.relative_to(resource).as_posix():p.read_bytes() for p in resource.rglob('*') if p.is_file() and not any('backup-' in q for q in p.parts)}==before
 prepared=r.prepare(exe);assert prepared['phase']=='prepared';assert (resource/'ItemInfo.txt').read_bytes()==fixed;assert (resource/'ItemInfo.bin').read_bytes()==before['ItemInfo.bin'];assert (resource/'keep.lua').read_bytes()==before['keep.lua']
 assert r.prepare(exe)['phase']=='prepared'
 # Native regeneration is simulated here; real verification is in Windows.
 (resource/'ItemInfo.bin').write_bytes(binnew)
 proof={'native_bin_matches_memory':True,'fruit_count':5,'verified_rows':5236,'server_processes':3}
 done=r.finalize(resource,prepared,binnew,proof);assert done['phase']=='verified'
 ledger=json.loads((resource/'owner-city-shops-v2.json').read_bytes());assert all(r.sha((resource/n).read_bytes())==digest for n,digest in ledger['installed_sha256'].items())
 assert r.restore(exe)['restored'];assert all((resource/name).read_bytes()==b for name,b in before.items())
 print('PASS: preview no writes; prepare preserves BIN/scripts; resumed prepare; verified native fingerprint update; exact rollback')
with tempfile.TemporaryDirectory() as tmp:
 exe,resource=fixture(Path(tmp));before={p.relative_to(resource).as_posix():p.read_bytes() for p in resource.rglob('*') if p.is_file() and not any('backup-' in q for q in p.parts)};original=r.atomic;calls=[0]
 def fail(path,data):
  calls[0]+=1
  if calls[0]==3:raise OSError('injected disk error')
  return original(path,data)
 r.atomic=fail
 try:r.prepare(exe)
 except OSError:pass
 else:raise AssertionError('Injected failure not raised')
 r.atomic=original;assert all((resource/name).read_bytes()==b for name,b in before.items())
 assert not (resource/r.RECEIPT).exists()
 print('PASS: preparation failure restores original active files')
try:r.normalize(raw+b'\n')
except ValueError:pass
else:raise AssertionError('Changed source unexpectedly accepted')
print('PASS: modified/unknown TXT refused')

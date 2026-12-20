"""Owner-supplied empty BIN sentinel regression. Requires uploaded TXT and BIN."""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import monster_tables as m
txt,binpath=map(Path,sys.argv[1:]);text=txt.read_bytes();binary=binpath.read_bytes()
old=m.records(binary,968);identities=[]
for line in text.splitlines():
 c=line.split(b'\t')
 if len(c)>60 and c[0].isdigit() and c[4]==b'5':identities.append(int(c[0]))
assert len(identities)==608
assert all([struct.unpack_from('<ii',old[i][1],428+j*8) for j in range(10)]==[(0,0)]+[(-1,-1)]*9 for i in identities)
newtext,newbin,count=m.transform(text,binary);assert count==608;new=m.records(newbin,968)
for i,(_,r) in old.items():
 actual=new[i][1]
 if i in identities:
  assert r[:428]==actual[:428] and r[508:]==actual[508:]
  assert [struct.unpack_from('<ii',actual,428+j*8) for j in range(10)]==m.EXPECTED
 else:assert actual==r
print('PASS: actual608 sentinel-empty records accepted; every other monster/NPC byte preserved')
for value in ((1000,1),(0,1),(-1,0)):
 altered=bytearray(binary);off=old[31][0];struct.pack_into('<ii',altered,off+428+8,*value)
 try:m.transform(text,altered)
 except ValueError:pass
 else:raise AssertionError('Changed noncanonical table was accepted')
print('PASS: positive loot and malformed empty encodings still rejected')

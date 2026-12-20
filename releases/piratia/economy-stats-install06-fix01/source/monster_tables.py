"""Install exactly five native fruit slots in otherwise cleared monster loot."""
import struct
IDS=[4283,4284,4285,4286,4287]
EXPECTED=[(i,1) for i in IDS]+[(0,0)]*5
def records(b,stride):
 if len(b)<4 or struct.unpack_from('<I',b)[0]!=stride or (len(b)-4)%stride:raise ValueError('Unknown binary layout')
 out={}
 for off in range(4,len(b),stride):
  i=struct.unpack_from('<I',b,off+4)[0]
  if i in out:raise ValueError('Duplicate binary record')
  out[i]=(off,b[off:off+stride])
 return out
def validate_items(b):
 rows=records(b,868)
 for i in IDS:
  if i not in rows:raise ValueError('Fruit missing; install05 first')
  r=rows[i][1]
  if any(struct.unpack_from('<I',r,o)[0]!=i for o in (4,100,108)) or r[520:600].split(b'\0')[0]!=b'OwnerConsumeFruit04':raise ValueError('Fruit native ID/callback not repaired; install05 first')
def transform(text,binary):
 rows=records(binary,968);out=bytearray(binary);lines=[];seen=set()
 for line in text.splitlines(keepends=True):
  body=line.rstrip(b'\r\n');c=body.split(b'\t')
  if len(c)>60 and c[0].strip().isdigit() and c[4].strip()==b'5':
   i=int(c[0])
   if i in seen or i not in rows:raise ValueError('Duplicate/missing monster '+str(i))
   seen.add(i);off,r=rows[i]
   pairs=[struct.unpack_from('<ii',r,428+j*8) for j in range(10)]
   if pairs not in ([(0,0)]*10,[(0,0)]+[(-1,-1)]*9):raise ValueError('Ordinary loot is not cleared Install04/05 data: '+str(i))
   if [int(v) for v in c[46].split(b',') if v.strip() not in (b'',b'0',b'-1')]:raise ValueError('Unexpected ordinary loot TXT: '+str(i))
   if [int(v) for v in c[47].split(b',') if v.strip() not in (b'',b'0',b'-1')]:raise ValueError('Unexpected ordinary rates TXT: '+str(i))
   c[46]=','.join(map(str,IDS+[0]*5)).encode();c[47]=b'1,1,1,1,1,0,0,0,0,0'
   for j,(identity,rate) in enumerate(EXPECTED):struct.pack_into('<ii',out,off+428+j*8,identity,rate)
   line=b'\t'.join(c)+line[len(body):]
  lines.append(line)
 if not seen:raise ValueError('No real monster definitions')
 return b''.join(lines),bytes(out),len(seen)

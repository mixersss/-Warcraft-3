"""Client-only follow-up on another PC with Economy04 already installed."""
import argparse,datetime,json
from pathlib import Path
import tables as t
from install import atomic,find,stopped
def apply(path):
 stopped();path=path.resolve();before={path:path.read_bytes()};after={path:t.binary(before[path])};t.verify_loaded(after[path])
 txt=find(path.parent,'ItemInfo.txt',False)
 if txt:before[txt]=txt.read_bytes();after[txt]=t.text(before[txt])[0]
 changes={p:b for p,b in after.items() if b!=before[p]}
 if not changes:return {'already_updated':True}
 backup=path.parent/('owner-economy05-client-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir()
 for p in changes:
  with (backup/p.name).open('xb') as f:f.write(before[p])
  if (backup/p.name).read_bytes()!=before[p]:raise ValueError('Backup failed')
 written=[]
 try:
  for p,b in before.items():
   if p.read_bytes()!=b:raise ValueError('Client changed during preparation')
  for p,b in changes.items():atomic(p,b);written.append(p)
 except BaseException:
  for p in reversed(written):atomic(p,before[p])
  raise
 return {'client_updated':True,'backup':str(backup)}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--iteminfo',type=Path);a=p.parse_args()
 try:
  path=a.iteminfo
  if not path:
   import tkinter as tk
   from tkinter import filedialog
   root=tk.Tk();root.withdraw();path=filedialog.askopenfilename(title='Select CLIENT scripts/table/ItemInfo.bin');root.destroy()
  if path:print(json.dumps(apply(Path(path)),ensure_ascii=False,indent=2))
  else:print('Cancelled')
 except Exception as e:print('ERROR:',str(e));raise SystemExit(1)

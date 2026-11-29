"""Package own observation code only, never source server scripts or reports."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'releases/piratia/loot-probe-1'
NAME='Piratia-Loot-Probe-1'


def main():
    files={name:(ROOT/name).read_bytes() for name in
           ('INSTALL-LOOT-PROBE.cmd','CHECK-LOOT.cmd','install_loot_probe.py',
            'diagnose_loot.py','ground_loot_probe.lua','loot-probe-facts.json')}
    files['README.md']=(ROOT/'LOOT-PROBE-1.md').read_bytes()
    for name in files:
        if name.endswith('.cmd'):
            files[name]=files[name].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    OUT.mkdir(parents=True,exist_ok=True);target=OUT/(NAME+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(files.items()):archive.writestr(NAME+'/'+name,data)
    manifest={'artifact':target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
              'diagnostics_only':True,'rates_and_loot_mechanism_unchanged':True,
              'native_engine_verified':False,
              'contents_sha256':{n:hashlib.sha256(b).hexdigest() for n,b in files.items()}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (OUT/'README.md').write_bytes(files['README.md']);print(target)


if __name__=='__main__':main()

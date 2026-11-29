"""Build the read-only collector; never include original server files or logs."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent/'releases/piratia/loot-diagnostics-1'
NAME = 'Piratia-Loot-Diagnostics-1'


def main():
    files = {'diagnose_loot.py': (ROOT/'diagnose_loot.py').read_bytes(),
             'CHECK-LOOT.cmd': (ROOT/'CHECK-LOOT.cmd').read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'),
             'README.md': (ROOT/'LOOT-DIAGNOSTICS-1.md').read_bytes()}
    OUT.mkdir(parents=True,exist_ok=True)
    target = OUT/(NAME+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(files.items()):
            archive.writestr(NAME+'/'+name,data)
    manifest = {'artifact':target.name, 'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
                'diagnostics_only':True, 'server_files_changed':False, 'tests':2,
                'windows_process_probe_and_gui_verified':False,
                'contents_sha256':{n:hashlib.sha256(b).hexdigest() for n,b in files.items()}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (OUT/'README.md').write_bytes(files['README.md'])
    print(target)


if __name__=='__main__':
    main()

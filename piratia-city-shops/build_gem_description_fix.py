"""Small client-only repair; no server resources, tables or private reports."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'releases/piratia/gem-descriptions-fix1'
NAME='Piratia-Gem-Descriptions-Fix1'


def main():
    files={name:(ROOT/name).read_bytes() for name in
           ('FIX-GEM-DESCRIPTIONS.cmd','fix_gem_descriptions.py','gem_upgrade.py','gem-rules92.json','level_trophies.py')}
    files['README.md']=(ROOT/'GEM-DESCRIPTIONS-FIX1.md').read_bytes()
    files['FIX-GEM-DESCRIPTIONS.cmd']=files['FIX-GEM-DESCRIPTIONS.cmd'].replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    OUT.mkdir(parents=True,exist_ok=True);target=OUT/(NAME+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for name,data in sorted(files.items()):archive.writestr(NAME+'/'+name,data)
    manifest={'artifact':target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
              'client_only':True,'inventory_and_stats_unchanged':True,
              'contents_sha256':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (OUT/'README.md').write_bytes(files['README.md']);print(target)


if __name__=='__main__':main()

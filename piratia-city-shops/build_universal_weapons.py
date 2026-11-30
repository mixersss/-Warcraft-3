"""Build a standalone server/client universal-weapons installer; no private resources."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'releases/piratia/universal-weapons-01'
NAME='Piratia-Universal-Weapons-01'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    files={NAME+'/README.md':(ROOT/'UNIVERSAL-WEAPONS.md').read_bytes()}
    for command,inner in [('INSTALL-UNIVERSAL-WEAPONS','Install-Universal-Weapons'),('UPDATE-CLIENT-WEAPONS','Update-Client-Weapons')]:
        files[NAME+'/'+command+'.cmd']=('@echo off\r\ncall "%~dp0server-shops\\'+inner+'.cmd"\r\n').encode()
    for source in sorted(ROOT.rglob('*')):
        if source.is_file() and '__pycache__' not in source.parts and source.suffix in ('.py','.lua','.json','.cmd','.md','.sqlite3','.csv','.html'):
            raw=source.read_bytes()
            if source.suffix=='.cmd':raw=raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
            files[NAME+'/server-shops/'+source.relative_to(ROOT).as_posix()]=raw
    target=OUT/(NAME+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
        for path,raw in sorted(files.items()):
            info=zipfile.ZipInfo(path,(2026,11,30,12,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,raw)
    manifest={'name':NAME,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
              'weapon_kinds':list(range(1,11)),'all_jobs_including_novice':True,'all_four_bodies':True,
              'level_requirements_preserved':True,'existing_weapon_models_preserved':True,
              'missing_models_use_existing_same_weapon_model':True,'server_and_client_tables':True,
              'npc_scripts_unchanged':True,'native_original_gate_cases':29412,'live_windows_verified':False,
              'contents_sha256':{p.split('/',1)[1]:hashlib.sha256(raw).hexdigest() for p,raw in sorted(files.items())}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    (OUT/'README.md').write_bytes((ROOT/'UNIVERSAL-WEAPONS.md').read_bytes())
    print(target);print(manifest['sha256'])


if __name__=='__main__':main()

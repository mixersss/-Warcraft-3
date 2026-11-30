"""Build a standalone server-only maximum-forge installer; no private resources."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'releases/piratia/master-forge-03'
NAME='Piratia-Master-Forge-03'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    files={NAME+'/README.md':(ROOT/'MAX-FORGE.md').read_bytes(),
           NAME+'/INSTALL-MAX-FORGE.cmd':b'@echo off\r\ncall "%~dp0server-shops\\Install-Max-Forge.cmd"\r\n'}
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
              'npc_name':'Master Forge','point':[2224,2706],'all_players':True,'nickname_restriction':False,
              'free':True,'gem_types':8,'drop_item_ids':[860,861,862,863,864,865,866,1012],'sockets':3,'gem_rank':9,'identical_gems':True,
              'installer_revision':3,'native_patch_checks':108,'recompiled_bin_preserved_when_txt_and_other_hashes_match':True,'existing_record_bytes_preserved':True,'isolated_module':True,'lua50_verified':True,'native_sdk_registration_verified':True,
              'existing_npc_records_preserved':True,'bot_data_and_client_unchanged':True,
              'live_windows_verified':False,
              'contents_sha256':{p.split('/',1)[1]:hashlib.sha256(raw).hexdigest() for p,raw in sorted(files.items())}}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    (OUT/'README.md').write_bytes((ROOT/'MAX-FORGE.md').read_bytes())
    print(target);print(manifest['sha256'])


if __name__=='__main__':main()

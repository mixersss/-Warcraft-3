"""Client-only gem description repair, including owned legacy (Lv1) records."""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
import gem_upgrade


def locate(selected):
    selected=Path(str(selected).strip().strip('"')).expanduser()
    if selected.is_file() and selected.name.casefold()=='iteminfo.bin':return selected
    for root in (selected,selected.parent,selected.parent.parent):
        for folder in (root/'scripts/table',root):
            if folder.is_dir():
                found=next((p for p in folder.iterdir() if p.name.casefold()=='iteminfo.bin'),None)
                if found:return found
    raise ValueError('Не найден scripts/table/iteminfo.bin. Укажи папку клиента, из которой запускаешь Game.exe.')


def atomic(path,raw):
    fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    temporary=Path(name)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(raw)
        os.replace(temporary,path)
    finally:temporary.unlink(missing_ok=True)


def repair(selected,apply=False):
    iteminfo=locate(selected);raw=iteminfo.read_bytes();changes={iteminfo:gem_upgrade.patch_binary(raw)}
    legacy=[]
    for pos in range(4,len(raw),868):
        identity=struct.unpack_from('<I',raw,pos+4)[0]
        choice=gem_upgrade.selected_stone(identity,struct.unpack_from('<h',raw,pos+308)[0],raw[pos+112:pos+192].split(b'\0',1)[0])
        if choice and choice[1]:legacy.append(identity)
    # Some clients start in text-table mode. Keep an existing table consistent
    # so a rebuild cannot restore the old story text on the next launch.
    text=next((p for p in iteminfo.parent.iterdir() if p.name.casefold()=='iteminfo.txt'),None)
    if text:changes[text]=gem_upgrade.patch_text(text.read_bytes())
    folder=iteminfo.parent.parent/'lua/table'
    for path in (folder/'stonehint.lua',folder/'scripts.lua'):
        if path.is_file():changes[path]=gem_upgrade.patch_hints(path.read_bytes())
    changes={p:value for p,value in changes.items() if p.read_bytes()!=value}
    report={'client_table':str(iteminfo.resolve()),'legacy_gem_ids':legacy,'changed_files':[str(p) for p in changes],
            'server_changed':False,'inventory_and_stats_changed':False,'applied':False}
    if not apply or not changes:return report
    backup=iteminfo.parent/('gem-description-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir();before={p:p.read_bytes() for p in changes}
    index=[]
    for number,(path,value) in enumerate(before.items()):
        saved=backup/(str(number)+'-'+path.name);saved.write_bytes(value)
        if saved.read_bytes()!=value:raise OSError('Не удалось проверить резервную копию')
        index.append({'path':str(path.resolve()),'backup':saved.name})
    (backup/'restore-index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
    written=[]
    try:
        for path,value in changes.items():atomic(path,value);written.append(path)
    except BaseException:
        for path in reversed(written):atomic(path,before[path])
        raise
    report.update(applied=True,backup=str(backup));return report


def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('client',nargs='?');parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    try:
        if args.apply and sys.platform=='win32':
            tasks=subprocess.check_output(['tasklist','/FO','CSV','/NH'])
            if re.search(rb'(?i)"Game\.exe"',tasks):raise ValueError('Закрой Game.exe перед обновлением описаний.')
        selected=args.client or input('Папка клиента, из которой запускаешь Game.exe: ')
        report=repair(selected,args.apply)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        print('Готово. Запусти игру заново и наведи мышь на камень.' if args.apply else 'Предпросмотр: файлы не изменены.')
        return 0
    except (OSError,ValueError,struct.error) as error:print('Ошибка: '+str(error));return 1


if __name__=='__main__':raise SystemExit(main())

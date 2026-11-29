"""Install an observation-only wrapper into a verified Alpha93 world block."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from diagnose_loot import choose_stopped_server, running_servers, child, descend

ROOT=Path(__file__).resolve().parent
SCRIPT='script/MisScript/NpcScript01.lua'
START=b'-- WORLD_EXPANSION_BEGIN'
END=b'-- WORLD_EXPANSION_END'
PROBE_START=b'-- OWNER_LOOT_PROBE_1_BEGIN'
PROBE_END=b'-- OWNER_LOOT_PROBE_1_END'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def plan(resource):
    script=descend(resource,'script','MisScript','NpcScript01.lua')
    marker=child(resource,'owner-city-shops-v2.json')
    raw=script.read_bytes();record_raw=marker.read_bytes();record=json.loads(record_raw)
    if record.get('installed_sha256',{}).get(SCRIPT)!=digest(raw):
        raise ValueError('Скрипт отличается от журнала установки. Перезапись остановлена.')
    normalized=raw.replace(b'\r\n',b'\n')
    if normalized.count(START)!=1 or normalized.count(END)!=1:
        raise ValueError('Не найден единственный блок Alpha93.')
    start=normalized.index(START);end=normalized.index(END)+len(END)
    block=normalized[start:end]
    probe=(ROOT/'ground_loot_probe.lua').read_bytes().replace(b'\r\n',b'\n').strip()
    if PROBE_START in block:
        if block.count(PROBE_START)!=1 or block.count(PROBE_END)!=1:
            raise ValueError('Неполная диагностическая вставка.')
        existing=block[block.index(PROBE_START):block.index(PROBE_END)+len(PROBE_END)]
        if existing!=probe:
            raise ValueError('Диагностическая вставка изменена.')
        return {},{}
    expected=json.loads((ROOT/'loot-probe-facts.json').read_text())['alpha93_world_block_sha256']
    if digest(block.strip())!=expected:
        raise ValueError('Нужен проверенный обработчик Alpha93. Неизвестный блок не изменён.')
    # Insert after the entire world implementation, without rewriting any original bytes.
    newline=b'\r\n' if b'\r\n' in raw else b'\n'
    addition=probe.replace(b'\n',newline)+newline
    offset=raw.index(END)
    changed=raw[:offset]+addition+raw[offset:]
    record['installed_sha256'][SCRIPT]=digest(changed)
    record['loot_probe1']={'diagnostics_only':True,'ground_rates_unchanged':True}
    after_marker=(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    return {script:raw,marker:record_raw},{script:changed,marker:after_marker}


def atomic(path,raw):
    temporary=path.with_name(path.name+'.loot-probe-tmp')
    with temporary.open('xb') as stream:
        stream.write(raw);stream.flush();os.fsync(stream.fileno())
    try:
        os.replace(temporary,path)
    finally:
        if temporary.exists():temporary.unlink()


def install(resource,apply=False):
    before,after=plan(resource)
    if not after:return {'already_installed':True}
    if not apply:return {'preview':True,'changed_files':[str(p) for p in after]}
    if os.name=='nt':
        processes,warning=running_servers()
        if warning:raise ValueError(warning)
        if processes:raise ValueError('Сначала останови все GameServer.')
    backup=resource/('owner-loot-probe-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir()
    for index,(path,raw) in enumerate(before.items()):
        (backup/(str(index)+'-'+path.name)).write_bytes(raw)
    updated=[]
    try:
        for path,raw in after.items():
            if path.read_bytes()!=before[path]:raise ValueError('Файл изменился во время установки.')
            atomic(path,raw);updated.append(path)
    except Exception:
        for path in reversed(updated):atomic(path,before[path])
        raise
    return {'applied':True,'backup':str(backup),'diagnostics_only':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server');parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    try:
        selected=args.server or choose_stopped_server()
        if not selected:raise ValueError('Файл GameServer.exe не выбран.')
        base=Path(selected.strip().strip('"'))
        if base.is_file():base=base.parent
        resource=base if child(base,'ItemInfo.bin').is_file() else child(base,'resource')
        print(json.dumps(install(resource,args.apply),ensure_ascii=False,indent=2))
        print('После запуска сервера убей 5 мобов. Пришли owner93_loot_probe.log из LOG/log.')
        return 0
    except (OSError,ValueError,KeyError) as exc:
        print('Ошибка:',exc);return 1


if __name__=='__main__':
    raise SystemExit(main())

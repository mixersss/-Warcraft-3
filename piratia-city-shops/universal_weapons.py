"""Allow classic weapons on every job and body; retain native level requirements."""
import argparse
import hashlib
import json
import struct
import sys
from datetime import datetime
from pathlib import Path

import install as city
import personal_forge as forge

STRIDE=868
BODY=slice(324,328)
JOBS=slice(330,349)
CACHE=slice(860,865)
MARKER=Path('owner-universal-weapons.json')
OPEN_BODY=b'\xff\xfe\xfe\xfe'
OPEN_JOBS=b'\xff'+b'\xfe'*18
OPEN_CACHE=b'\0\1\1\1\1'


def digest(raw):return hashlib.sha256(raw).hexdigest()


def records(raw):
    if len(raw)<4 or struct.unpack_from('<I',raw)[0]!=STRIDE or (len(raw)-4)%STRIDE:
        raise ValueError('Неизвестный формат ItemInfo.bin: нужен проверенный формат868.')
    result={}
    for pos in range(4,len(raw),STRIDE):
        rec=raw[pos:pos+STRIDE];identity=struct.unpack_from('<I',rec,4)[0]
        if identity in result or struct.unpack_from('<I',rec,108)[0]!=identity:
            raise ValueError('Некорректный или повторный ID в ItemInfo.bin.')
        result[identity]=(pos,rec)
    return result


def encoded_list(value,size):
    values=[int(v.strip()) for v in value.split(b',')]
    if not values or len(values)>size:raise ValueError('Неизвестный список ограничений экипировки.')
    return bytes(v & 255 for v in values)+b'\xfe'*(size-len(values))


def models(rec):
    return [rec[209+19*i:228+19*i].split(b'\0')[0] for i in range(1,5)]


def fallback_models(values):
    good=next((v for v in values if len(v)>=2 and v!=b'0'),None)
    if not good:raise ValueError('У оружия нет ни одной подтверждённой модели. Таблицы не изменены.')
    return [v if len(v)>=2 and v!=b'0' else good for v in values]


def patch_binary(raw):
    result=bytearray(raw);weapons={}
    for identity,(pos,rec) in records(raw).items():
        kind=struct.unpack_from('<h',rec,308)[0]
        if not 1<=kind<=10:continue
        body=struct.unpack('<4b',rec[BODY]);jobs=struct.unpack('<19b',rec[JOBS])
        if any(v not in (-2,-1,1,2,3,4) for v in body) or any(v not in range(-2,19) for v in jobs):
            raise ValueError('Неизвестные ограничения оружия ID'+str(identity))
        expected=bytes([0]+[int(body[0]==-1 or race in body) for race in range(1,5)])
        if rec[CACHE]!=expected:
            raise ValueError('Не подтверждён формат кэша рас оружия ID'+str(identity))
        result[pos+BODY.start:pos+BODY.stop]=OPEN_BODY
        result[pos+JOBS.start:pos+JOBS.stop]=OPEN_JOBS
        result[pos+CACHE.start:pos+CACHE.stop]=OPEN_CACHE
        for index,(old,new) in enumerate(zip(models(rec),fallback_models(models(rec))),1):
            if old!=new:result[pos+209+index*19:pos+228+index*19]=new.ljust(19,b'\0')
        weapons[identity]={'kind':kind,'level':struct.unpack_from('<h',rec,328)[0]}
    if not weapons:raise ValueError('В таблице не найдено оружие типов1–10.')
    return bytes(result),weapons


def patch_text(raw,binary):
    table=records(binary);out=[];seen=set()
    for line in raw.splitlines(keepends=True):
        body=line.rstrip(b'\r\n');f=body.split(b'\t')
        if len(f)>25 and f[0].strip().isdigit() and f[10].strip().isdigit() and 1<=int(f[10])<=10:
            identity=int(f[0]);seen.add(identity)
            if identity not in table:raise ValueError('Оружие TXT отсутствует в BIN: '+str(identity))
            rec=table[identity][1]
            if (struct.unpack_from('<h',rec,308)[0]!=int(f[10]) or struct.unpack_from('<h',rec,328)[0]!=int(f[24])
                    or rec[BODY]!=encoded_list(f[23],4) or rec[JOBS]!=encoded_list(f[25],19)
                    or models(rec)!=[v.strip() for v in f[4:8]]):
                raise ValueError('TXT и BIN расходятся в параметрах оружия ID'+str(identity))
            f[23]=b'-1';f[25]=b'-1'
            f[4:8]=fallback_models([v.strip() for v in f[4:8]])
            line=b'\t'.join(f)+line[len(body):]
        out.append(line)
    expected={i for i,(_,rec) in table.items() if 1<=struct.unpack_from('<h',rec,308)[0]<=10}
    if seen!=expected:raise ValueError('Списки оружия в TXT и BIN отличаются.')
    return b''.join(out)


def plan_client(client):
    old=client.read_bytes();new,items=patch_binary(old)
    changes={client:new} if old!=new else {}
    text=next((p for p in client.parent.iterdir() if p.name.casefold()=='iteminfo.txt'),None)
    if text:
        updated=patch_text(text.read_bytes(),old)
        if updated!=text.read_bytes():changes[text]=updated
    return changes,items


def plan(resource,client):
    text=resource/'ItemInfo.txt';binary=resource/'ItemInfo.bin'
    before={text:text.read_bytes(),binary:binary.read_bytes()}
    new,items=patch_binary(before[binary]);new_text=patch_text(before[text],before[binary])
    changes={p:value for p,value in ((text,new_text),(binary,new)) if value!=before[p]}
    client_changes,client_items=plan_client(client)
    if set(items)-set(client_items):raise ValueError('В клиенте отсутствует серверное оружие. Нужен соответствующий клиент.')
    if any(client_items[i]!=rule for i,rule in items.items()):
        raise ValueError('Уровни или типы оружия клиента отличаются от серверных.')
    changes.update(client_changes)
    shop=resource/forge.MARKER
    if shop.exists():
        old=shop.read_bytes();receipt=json.loads(old);hashes=receipt.get('installed_sha256',{})
        for p in (text,binary):
            name=p.name
            if hashes.get(name)!=digest(before[p]):raise ValueError('Не совпадает журнал магазинов: '+name+'. Нужна проверка текущих таблиц.')
            hashes[name]=digest(changes.get(p,before[p]))
        receipt['universal_weapons']={'version':1,'class_and_race_unrestricted':True,'level_unchanged':True}
        encoded=(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        if encoded!=old:changes[shop]=encoded
    marker={'version':1,'weapon_count':len(items),'kinds':list(range(1,11)),
            'class_and_race_unrestricted':True,'level_unchanged':True,
            'server_text_sha256':digest(new_text),'server_binary_sha256':digest(new)}
    encoded=(json.dumps(marker,indent=2)+'\n').encode('utf-8')
    if not (resource/MARKER).exists() or (resource/MARKER).read_bytes()!=encoded:changes[resource/MARKER]=encoded
    return changes,len(items)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server');parser.add_argument('--client');parser.add_argument('--client-only',action='store_true')
    parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    try:
        from world_expansion import ensure_stopped
        if args.apply:ensure_stopped(also_client=True)
        sys.path.insert(0,str(Path(__file__).resolve().parent/'native'))
        from installer import locate_client,apply_files
        resource=None if args.client_only else city.locate(args.server or input('Папка GameServer или resource: '))
        client=locate_client(args.client or input('Папка игрового клиента (где Game.exe и scripts): '))
        if resource is None:
            changes,items=plan_client(client);count=len(items);parent=client.parent
        else:changes,count=plan(resource,client);parent=resource.parent
        if args.apply and changes:
            backup=parent/('universal-weapons-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
            apply_files(changes,backup);print('Резервная копия:',backup)
        print('Оружие без ограничений класса и расы:',count,'. Требования к уровню сохранены.')
        print('Установлено.' if args.apply else 'Проверено. Для записи используй --apply.')
        return 0
    except (OSError,ValueError,RuntimeError) as error:
        print('Ошибка: '+str(error));return 1


if __name__=='__main__':raise SystemExit(main())

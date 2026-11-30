"""Install a separate all-player maximum forge near Argent banker Monica."""
import argparse
import base64
import hashlib
import json
import re
import struct
import sys
import zlib
from datetime import datetime
from pathlib import Path

import install as city
import personal_forge as forge

ROOT=Path(__file__).resolve().parent
POINT=(2224,2706)
ACTOR=b'OwnMaxForge'
LABEL=b'Master Forge'
MODULE=Path('script/MisScript/OwnerMaxForge.lua')
MARKER=Path('owner-max-forge.json')
START=b'-- OWNER_MAX_FORGE_LOADER_BEGIN'
END=b'-- OWNER_MAX_FORGE_LOADER_END'
DISPATCH=(b'elseif item.func == OwnerMaxForgeAction then\n'
          b'\t\t\treturn OwnerMaxForgeAction(character,npc,item.p1)\n\t\t')
LOADER=b'''-- OWNER_MAX_FORGE_LOADER_BEGIN
do
    local ok, reason = pcall(function()
        return dofile(GetResPath("script/MisScript/OwnerMaxForge.lua"))
    end)
    if not ok then
        function OwnMaxForge()
            Talk(1,"Master Forge is unavailable. Other NPCs are unaffected. Check OwnerMaxForge log.")
            Text(1,"Close",CloseTalk)
        end
        function OwnerMaxForgeAction(role,npc,command)
            SystemNotice(role,"Master Forge is unavailable. Check OwnerMaxForge log.")
            return 0
        end
        if type(LG)=="function" then pcall(LG,"OwnerMaxForge",tostring(reason)) end
    end
end
-- OWNER_MAX_FORGE_LOADER_END'''


def digest(raw):return hashlib.sha256(raw).hexdigest()


def module_script():
    facts=sorted(json.loads((ROOT/'gem-rules92.json').read_text(encoding='utf-8'))['stones'],key=lambda s:int(s['stone_type']))
    if [int(s['stone_type']) for s in facts]!=list(range(1,17)):raise ValueError('Таблица 16 типов самоцветов отличается.')
    names=['Огненный самоцвет','Самоцвет Ярости','Взрывной самоцвет','Люстриновый самоцвет',
           'Сияющий самоцвет','Блестящий самоцвет','Теневой самоцвет','Самоцвет Духа',
           'Самоцвет Ветра','Самоцвет Точности','Самоцвет Колосса','Самоцвет Силы',
           'Глаз Чёрного дракона','Душа Чёрного дракона','Сердце Чёрного дракона','Самоцвет Души']
    rows=[]
    for index,stone in enumerate(facts,1):
        stat='Мин. и макс. атака' if stone['attribute_id']==34 else stone['attribute_label']
        rows.append(f'    [{index}]={{id={stone["item_id"]},name="{names[index-1]}",stat="{stat}"}},')
    return (ROOT/'max_forge.lua').read_text(encoding='utf-8').replace('-- OWNER_MAX_FORGE_GEMS','\n'.join(rows)).encode('cp1251')


def safe_point():
    s=json.loads((ROOT/'city-safety.json').read_text())
    mask=zlib.decompress(base64.b64decode(s['safe_zlib']))
    x,y=(p-o for p,o in zip(POINT,s['origin']))
    if not (0<=x<s['width'] and 0<=y<s['height'] and mask[y*s['width']+x]):
        raise ValueError('Точка возле банкира не прошла проверку карты.')


def plan(resource):
    safe_point()
    base=(forge.SCRIPT,forge.SDK,forge.TEXT,forge.BINARY)
    before={p:(resource/p).read_bytes() for p in base};after=dict(before)
    if b'selected_socket=(action-12)%3+1' in before[forge.SCRIPT]:
        raise ValueError('Обнаружена неисправная Alpha98. Сначала установи Alpha98 Fix01 и проверь обычных НПС.')
    rows,records=city.validate_npcs(before[forge.TEXT],before[forge.BINARY])
    matches=[i for i,r in rows.items() if r[11].strip()==ACTOR]
    existing=(resource/MARKER).is_file()
    if len(matches)>1 or bool(matches)!=existing:
        raise ValueError('Неполная установка Master Forge. Восстанови согласованную резервную копию.')
    if existing:
        receipt=json.loads((resource/MARKER).read_text(encoding='utf-8'))
        if receipt.get('version')!=1 or receipt.get('npc_id')!=matches[0] or receipt.get('point')!=list(POINT):
            raise ValueError('Журнал Master Forge отличается от установленного НПС.')
        if not (resource/MODULE).is_file() or digest((resource/MODULE).read_bytes())!=receipt.get('module_sha256'):
            raise ValueError('Скрипт Master Forge изменён или отсутствует. Используй резервную копию.')
    elif (resource/MODULE).exists():
        raise ValueError('Уже существует чужой OwnerMaxForge.lua; перезапись остановлена.')
    old_script=before[forge.SCRIPT];old_sdk=before[forge.SDK]
    newline=b'\r\n' if b'\r\n' in old_script else b'\n'
    if existing:
        loader=LOADER.replace(b'\n',newline)
        if old_script.count(loader)!=1 or old_script.count(START)!=1 or old_script.count(END)!=1:
            raise ValueError('Загрузчик Master Forge изменён; перезапись остановлена.')
        if old_sdk.count(b'elseif item.func == OwnerMaxForgeAction then')!=1:
            raise ValueError('Не найден отдельный обработчик Master Forge.')
        identity=matches[0];r=rows[identity]
        coordinates=f'{POINT[0]*100+50},{POINT[1]*100+50}'.encode()
        if r[1]!=LABEL or r[5]!=coordinates or r[6]!=coordinates:
            raise ValueError('Запись Master Forge на карте изменена.')
    else:
        if START in old_script or END in old_script or b'function OwnMaxForge' in old_script or b'OwnerMaxForgeAction' in old_sdk:
            raise ValueError('Обнаружены сторонние изменения Master Forge.')
        if old_sdk.count(city.ANCHOR)!=1:raise ValueError('Не найдена единственная точка подключения меню.')
        sdk_nl=b'\r\n' if b'\r\n' in old_sdk else b'\n'
        after[forge.SDK]=old_sdk.replace(city.ANCHOR,DISPATCH.replace(b'\n',sdk_nl)+city.ANCHOR,1)
        after[forge.SCRIPT]=old_script+newline+LOADER.replace(b'\n',newline)+newline
        px,py=(v*100+50 for v in POINT)
        for r in rows.values():
            x,y=map(int,r[5].split(b','))
            if (x-px)**2+(y-py)**2<200**2:raise ValueError('Точка 2224:2706 занята другим НПС.')
        # Verify the nearby banker binding rather than guessing a fountain or banker location.
        bankers=[r for r in rows.values() if r[11].strip()==b'r_talk13']
        if len(bankers)!=1:raise ValueError('Не найден проверенный банкир Моника.')
        bx,by=map(int,bankers[0][5].split(b','))
        if (bx-px)**2+(by-py)**2>800**2:raise ValueError('Банкир перемещён. Нужна проверка новой точки.')
        identity=max(rows)+1
        record=bytearray(next(r for r in records if struct.unpack_from('<I',r,4)[0]==18))
        r=list(rows[18]);struct.pack_into('<I',record,4,identity);struct.pack_into('<I',record,100,identity)
        record[8:48]=LABEL.ljust(40,b'\0');record[108:236]=LABEL.ljust(128,b'\0')
        record[394:410]=ACTOR.ljust(16,b'\0');record[410:426]=b'0'.ljust(16,b'\0')
        struct.pack_into('<iiiiI',record,244,px,py,px,py,180)
        r[0]=str(identity).encode();r[1]=LABEL;r[5]=r[6]=f'{px},{py}'.encode();r[7]=b'180';r[11]=ACTOR;r[12]=b'0'
        nl=b'\r\n' if b'\r\n' in before[forge.TEXT] else b'\n'
        after[forge.TEXT]=before[forge.TEXT]+nl+b'\t'.join(r)+nl
        after[forge.BINARY]=before[forge.BINARY]+record
        city.validate_npcs(after[forge.TEXT],after[forge.BINARY])
    # Verify the existing six-file shop receipt before writing; preserve its schema.
    if not (resource/forge.MARKER).is_file():raise ValueError('Нужны ранее установленные серверные магазины.')
    forge.refresh_shop_receipt(resource,before,after)
    result={resource/p:raw for p,raw in after.items() if raw!=before[p]}
    module=module_script()
    receipt={'version':1,'npc_id':identity,'point':list(POINT),'module_sha256':digest(module),
             'all_players':True,'rank_cap':9,'socket_count':3,'free':True}
    marker=(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    for path,raw in ((MODULE,module),(MARKER,marker)):
        if not (resource/path).exists() or (resource/path).read_bytes()!=raw:result[resource/path]=raw
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server');parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    try:
        if args.apply:
            from world_expansion import ensure_stopped
            ensure_stopped(also_client=False)
        resource=city.locate(args.server or input('Папка GameServer или resource: '))
        changes=plan(resource)
        if args.apply and changes:
            sys.path.insert(0,str(ROOT/'native'))
            from installer import apply_files
            backup=resource.parent/('max-forge-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
            apply_files(changes,backup);print('Резервная копия:',backup)
        print('Master Forge: Аргент 2224:2706, рядом с банкиром Моникой. Доступен всем, бесплатно.')
        print('Установлено.' if args.apply else 'Проверка пройдена. Для установки нужен --apply.')
        return 0
    except (OSError,ValueError,RuntimeError,StopIteration) as error:
        print('Ошибка: '+str(error));return 1


if __name__=='__main__':raise SystemExit(main())

"""Owner92 registered gem rules and byte-scoped client/server descriptions."""
import hashlib
import json
import re
import struct
from pathlib import Path

ROOT=Path(__file__).resolve().parent
FACTS=json.loads((ROOT/'gem-rules92.json').read_text(encoding='utf-8'))
START=b'-- OWNER92_GEM_HINTS_BEGIN'
END=b'-- OWNER92_GEM_HINTS_END'


def description(stone):
    return (f"{stone['attribute_label']} +{stone['bonus_per_level']} за ранг. "
            "Любая экипировка, оружие, кольцо, ожерелье. Ковка у Личной кузницы (2257,2770).")


def patch_binary(raw):
    if len(raw)<4 or struct.unpack_from('<I',raw)[0]!=868 or (len(raw)-4)%868:
        raise ValueError('Неизвестный формат ItemInfo.bin для описания камней')
    wanted={s['item_id']:s for s in FACTS['stones']};result=bytearray(raw);seen=set()
    for pos in range(4,len(raw),868):
        identity=struct.unpack_from('<I',raw,pos+4)[0]
        if identity not in wanted:continue
        if identity in seen or identity!=struct.unpack_from('<I',raw,pos+108)[0]:raise ValueError('Повтор или неверный ID самоцвета')
        if struct.unpack_from('<h',raw,pos+308)[0]!=49:raise ValueError('Предмет не зарегистрирован как обычный самоцвет: '+str(identity))
        seen.add(identity);text=description(wanted[identity]).encode('cp1251')
        if len(text)>255:raise ValueError('Слишком длинное описание самоцвета')
        result[pos+600:pos+856]=text.ljust(256,b'\0')
    if seen!=set(wanted):raise ValueError('В ItemInfo.bin отсутствуют зарегистрированные самоцветы')
    return bytes(result)


def patch_text(raw):
    wanted={s['item_id']:s for s in FACTS['stones']};seen=set();result=[]
    for line in raw.splitlines(keepends=True):
        body=line.rstrip(b'\r\n');fields=body.split(b'\t')
        if fields[0].strip().isdigit() and int(fields[0]) in wanted:
            identity=int(fields[0])
            if len(fields)<94 or identity in seen or int(fields[10])!=49:raise ValueError('Неизвестная запись самоцвета ItemInfo.txt')
            seen.add(identity);fields[93]=description(wanted[identity]).encode('cp1251')
            line=b'\t'.join(fields)+line[len(body):]
        result.append(line)
    if seen!=set(wanted):raise ValueError('В ItemInfo.txt отсутствуют зарегистрированные самоцветы')
    return b''.join(result)


def hints():
    lines=[START.decode()]
    for stone in FACTS['stones']:
        # Decimal Lua escapes retain classic cp1251 without depending on editor encoding.
        prefix=''.join('\\'+str(b).zfill(3) for b in (stone['attribute_label']+' +').encode('cp1251'))
        suffix=''.join('\\'+str(b).zfill(3) for b in '. Любая экипировка; личная кузница 2257,2770.'.encode('cp1251'))
        lines.append(f'function {stone["hint_function"]}(rank) return "{prefix}"..tostring(math.max(1,tonumber(rank) or 1)*{stone["bonus_per_level"]}).."{suffix}" end')
    lines.append(END.decode());return ('\n'.join(lines)+'\n').encode('ascii')


def patch_hints(raw):
    if raw.count(START)!=raw.count(END) or raw.count(START)>1:raise ValueError('Неполный блок описаний самоцветов')
    block=hints();nl=b'\r\n' if b'\r\n' in raw else b'\n';block=block.replace(b'\n',nl)
    if START in raw:return re.sub(re.escape(START)+rb'[\s\S]*?'+re.escape(END)+rb'(?:\r?\n)?',lambda _:block,raw)
    return raw+(b'' if raw.endswith((b'\n',b'\r')) else nl)+block


def client_changes(iteminfo,raw=None):
    iteminfo=Path(iteminfo);before=iteminfo.read_bytes() if raw is None else raw
    changes={iteminfo:patch_binary(before)}
    folder=iteminfo.parent.parent/'lua/table'
    scripts=[p for p in (folder/'stonehint.lua',folder/'scripts.lua') if p.is_file()]
    if not scripts:raise ValueError('В клиенте не найдены scripts/lua/table/stonehint.lua или scripts.lua')
    for path in scripts:changes[path]=patch_hints(path.read_bytes())
    return changes


def validate_server(resource):
    path=Path(resource)/'script/calculate/variable.lua'
    if not path.is_file():raise ValueError('Нужен серверный script/calculate/variable.lua для проверки бонусов самоцветов')
    raw=path.read_bytes()
    for stone in FACTS['stones']:
        identity=str(stone['stone_type']).encode()
        for table,value in ((b'StoneEff',stone['base_bonus']),(b'StoneTpye_ID',stone['item_id'])):
            found=re.findall(rb'(?m)^\s*'+table+rb'\s*\[\s*'+identity+rb'\s*\]\s*=\s*(\d+)\b',raw)
            if len(found)!=1 or int(found[0])!=value:
                raise ValueError('Серверная база самоцветов отличается: '+table.decode()+'['+identity.decode()+']')
    return hashlib.sha256(raw).hexdigest()

"""Stable owned per-level ground trophies; ordinary NPC sale is half base price."""
import struct

SOURCE=1591
LEVELS={6450+level-40:level for level in range(40,80)}
PRICES={identity:(level//10)*1000 for identity,level in LEVELS.items()}


def suffix(identity):
    return f' (ур. {LEVELS[identity]})'.encode('cp1251')

def description(identity):
    return f'Трофей с моба {LEVELS[identity]} ур. Продажа НПС: {PRICES[identity]} золота.'.encode('cp1251')

def client_text(raw):
    rows={int(f[0]):f for line in raw.splitlines() for f in (line.split(b'\t'),)
          if len(f)>=94 and f[0].strip().isdigit()}
    if SOURCE not in rows:raise ValueError('В клиентской ItemInfo.txt нет Молодого побега ID1591')
    output=raw;newline=b'\r\n' if b'\r\n' in raw else b'\n'
    for identity in LEVELS:
        if identity in rows:
            if not rows[identity][1].endswith(suffix(identity)):raise ValueError('ID трофея занят в ItemInfo.txt')
            continue
        row=rows[SOURCE].copy();row[0]=str(identity).encode();row[1]+=suffix(identity)
        row[10]=b'41';row[20]=b'99';row[21]=b'0';row[22]=str(PRICES[identity]*2).encode();row[93]=description(identity)
        if not output.endswith((b'\r',b'\n')):output+=newline
        output+=b'\t'.join(row)+newline
    return output


def client_records(raw):
    if len(raw)<4 or struct.unpack_from('<I',raw)[0]!=868 or (len(raw)-4)%868:
        raise ValueError('Неизвестный формат клиентской ItemInfo.bin')
    rows={struct.unpack_from('<I',raw,pos+4)[0]:raw[pos:pos+868] for pos in range(4,len(raw),868)}
    if SOURCE not in rows:raise ValueError('Не найден исходный Молодой побег ID1591')
    result=bytearray(raw)
    for identity,level in LEVELS.items():
        record=bytearray(rows.get(identity,rows[SOURCE]))
        if identity in rows:
            if (struct.unpack_from('<h',record,308)[0]!=41 or not record[112:192].split(b'\0')[0].endswith(suffix(identity))):
                raise ValueError('ID трофея занят другим предметом: '+str(identity))
            continue
        for offset in (4,108):struct.pack_into('<I',record,offset,identity)
        name=record[112:192].split(b'\0')[0]+suffix(identity)
        if len(name)>79:raise ValueError('Слишком длинное имя трофея')
        record[112:192]=name.ljust(80,b'\0')
        struct.pack_into('<h',record,308,41);struct.pack_into('<i',record,320,PRICES[identity]*2)
        struct.pack_into('<i',record,352,99);record[356]=0
        record[600:856]=description(identity).ljust(256,b'\0')
        result.extend(record)
    return bytes(result)

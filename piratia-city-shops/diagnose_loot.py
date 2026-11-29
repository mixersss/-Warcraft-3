"""Read-only inspection of the resource folders beside running GameServers.

No server commands, config contents, account data or process command lines.
The report is written locally; nothing is uploaded automatically.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess


def child(folder, name):
    if not folder.is_dir():
        return folder / name
    return next((p for p in folder.iterdir() if p.name.casefold() == name.casefold()), folder / name)


def descend(folder, *names):
    for name in names:
        folder = child(folder, name)
    return folder


def file_info(path):
    if not path.is_file():
        return {'path': str(path), 'exists': False}
    raw = path.read_bytes()
    return {'path': str(path), 'exists': True, 'bytes': len(raw),
            'sha256': hashlib.sha256(raw).hexdigest()}


def running_servers():
    if os.name != 'nt':
        return [], 'Автоматический поиск процессов доступен только на Windows; используй --server.'
    # Select ONLY ID and executable path, never command lines or credentials.
    command = ("[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
               "@(Get-Process -ErrorAction SilentlyContinue | "
               "Where-Object {$_.ProcessName -like 'GameServer*'} | "
               "Select-Object Id,Path) | ConvertTo-Json -Compress")
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, timeout=30)
    if result.returncode:
        return [], 'Не удалось прочитать список GameServer. Попробуй запуск от администратора.'
    payload = result.stdout.decode('utf-8-sig', errors='replace').strip()
    rows = json.loads(payload) if payload else []
    if isinstance(rows, dict):
        rows = [rows]
    return [{'pid': row.get('Id'), 'exe': row.get('Path')} for row in rows], None


def choose_stopped_server():
    """Select a file without launching it; console fallback for minimal Python."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return input('Папка GameServer или resource (Enter — пропустить): ').strip().strip('"')
    try:
        window = tkinter.Tk()
        window.withdraw()
        try:
            selected = filedialog.askopenfilename(
                title='Выбери GameServer.exe, которым обычно запускаешь сервер',
                filetypes=[('GameServer', 'GameServer*.exe'), ('Все файлы', '*.*')])
        finally:
            window.destroy()
        return selected
    except (tkinter.TclError, RuntimeError):
        return input('Папка GameServer или resource (Enter — пропустить): ').strip().strip('"')


def inspect_resource(resource):
    result = {'resource': str(resource.resolve()), 'issues': []}
    script = descend(resource, 'script', 'MisScript', 'NpcScript01.lua')
    result['script'] = file_info(script)
    if script.is_file():
        raw = script.read_bytes()
        result['script'].update(
            owner_shops=b'-- OWNER_CITY_SHOPS_V2_BEGIN' in raw,
            world_expansion=b'-- WORLD_EXPANSION_BEGIN' in raw,
            alpha93_trophies=b'return 6450+level-40' in raw,
            ground_helper=b'function Owner57GroundDrop(' in raw)
        if not result['script']['alpha93_trophies']:
            result['issues'].append('В этой папке нет обработчика поуровневых трофеев Alpha93.')
    else:
        result['issues'].append('В этой папке не найден script/MisScript/NpcScript01.lua.')
    table = child(resource, 'ItemInfo.bin')
    result['item_bin'] = file_info(table)
    if table.is_file():
        raw = table.read_bytes()
        if len(raw) < 4 or struct.unpack_from('<I', raw)[0] != 868 or (len(raw)-4) % 868:
            result['issues'].append('Неизвестный формат ItemInfo.bin.')
        else:
            rows = {struct.unpack_from('<I', raw, p+4)[0]: raw[p:p+868]
                    for p in range(4, len(raw), 868)}
            missing, invalid = [], []
            for level in range(40, 80):
                identity = 6450+level-40
                if identity not in rows:
                    missing.append(identity)
                    continue
                row = rows[identity]
                if (struct.unpack_from('<I', row, 108)[0] != identity or
                        struct.unpack_from('<h', row, 308)[0] != 41 or
                        struct.unpack_from('<i', row, 352)[0] != 99 or
                        struct.unpack_from('<i', row, 320)[0] != (level//10)*2000):
                    invalid.append(identity)
            result['item_bin'].update(missing_trophy_ids=missing, invalid_trophy_ids=invalid,
                                      rows=len(rows), max_id=max(rows, default=0))
            if missing or invalid:
                result['issues'].append('Поуровневые трофеи отсутствуют или имеют неверные параметры.')
    else:
        result['issues'].append('Не найдена ItemInfo.bin.')
    text = child(resource, 'ItemInfo.txt')
    result['item_txt'] = file_info(text)
    result['logs'] = []
    folders = [child(resource.parent, 'log'), child(resource, 'log')]
    seen = set()
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.rglob('*'):
            if (not path.is_file() or not any(tag in path.name.casefold() for tag in
                    ('owner56_gems','owner93_loot_probe')) or path in seen):
                continue
            seen.add(path)
            # Read only a bounded tail, not an arbitrarily large log file.
            with path.open('rb') as stream:
                stream.seek(max(0, path.stat().st_size-32000))
                tail = stream.read(32000).decode('cp1251', errors='replace').splitlines()[-40:]
            result['logs'].append({'path': str(path), 'last_lines': tail})
    result['interpretation'] = ('Проверка читает файлы на диске. Она не доказывает, что процесс уже '
                                'перезагружен с ними, и не подтверждает фактическое появление лута.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', action='append', default=[], help='Папка GameServer или resource (необязательно)')
    parser.add_argument('--output', default=str(Path(__file__).with_name('loot-diagnostics.json')))
    args = parser.parse_args()
    try:
        processes, error = running_servers()
        candidates = [Path(row['exe']).parent for row in processes if row.get('exe')]
        candidates += [Path(p.strip().strip('"')) for p in args.server]
        if not candidates and os.name == 'nt':
            selected = choose_stopped_server()
            if selected:
                candidates.append(Path(selected))
        resources = []
        for base in candidates:
            if base.is_file():
                base = base.parent
            resource = base if child(base, 'ItemInfo.bin').is_file() else child(base, 'resource')
            if resource.resolve() not in resources:
                resources.append(resource.resolve())
        report = {'tool': 'Piratia-Loot-Diagnostics-2', 'server_files_changed': False,
                  'processes': processes, 'process_query_warning': error, 'resources': [], 'errors': []}
        for resource in resources:
            try:
                report['resources'].append(inspect_resource(resource))
            except (OSError, ValueError, struct.error) as exc:
                report['errors'].append({'resource': str(resource), 'error': str(exc)})
        if not resources:
            report['errors'].append({'error': 'Папки GameServer не получены. Выбери файл '
                                      'GameServer.exe или укажи папку через --server.'})
        output = Path(args.output)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print('Отчёт:', output.resolve())
        print('Найдено процессов:', len(processes), '; проверено папок:', len(report['resources']))
        for record in report['resources']:
            print(record['resource'])
            for issue in record['issues']:
                print('  ', issue)
        print('Пришли loot-diagnostics.json. Файлы сервера не изменялись.')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print('Ошибка проверки:', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

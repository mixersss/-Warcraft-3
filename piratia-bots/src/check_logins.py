"""Read-only login audit. Never reads accounts, credentials or SQL state."""
import collections
import datetime
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
PROCESS_QUERY=r'''$ErrorActionPreference='Stop'; @(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(GameServer|GateServer|GroupServer|AccountServer)\.exe$' -or ($_.Name -match '^(python|pythonw|py)\.exe$' -and $_.CommandLine -match '(auto_bots|headless)\.py') } | Select-Object Name,ProcessId,ParentProcessId,SessionId) | ConvertTo-Json -Compress'''


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def processes():
    if os.name!='nt':return {'available':False,'reason':'Windows required'}
    try:
        result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',PROCESS_QUERY],capture_output=True,timeout=30,check=True)
        rows=json.loads(result.stdout.decode('utf-8-sig').strip() or '[]')
        if isinstance(rows,dict):rows=[rows]
        # Explicit allowlist: never retain or print CommandLine or usernames.
        fields=('Name','ProcessId','ParentProcessId','SessionId')
        return {'available':True,'rows':[{k:r.get(k) for k in fields} for r in rows]}
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        return {'available':False,'error_type':type(exc).__name__}


def snapshot(root,now=None):
    root=Path(root);now=time.time() if now is None else now
    counts=collections.Counter();errors=collections.Counter();indices=[];ages=[];gain=0;bad=0;stale=0
    for path in root.glob('bot-report-*.json'):
        try:
            row=load_json(path)
            if not isinstance(row,dict):raise ValueError('object required')
            stamp=datetime.datetime.fromisoformat(row['time_utc']).timestamp()
            age=max(0,now-stamp)
            if age>300:stale+=1;continue
            ages.append(age);counts[str(row.get('stage','unknown'))]+=1
            code=row.get('server_error_code')
            if code is not None:errors[str(code)]+=1
            if code==1104 and isinstance(row.get('bot_index'),int):indices.append(row['bot_index'])
            p=row.get('progression') or {}
            if (p.get('level',0)>p.get('start_level',10**9) or
                p.get('level')==p.get('start_level') and p.get('experience',0)>p.get('start_experience',10**30)):gain+=1
        except (OSError,ValueError,KeyError,TypeError,AttributeError):bad+=1
    fleet={}
    try:
        raw=load_json(root/'population-status.json')
        for k in ('requested','connected','peak_connected','updated_unix','diagnostic_write_failures'):
            fleet[k]=raw.get(k)
        fleet['age_seconds']=round(max(0,now-float(raw['updated_unix'])),1)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):fleet={'unavailable':True}
    return {'version':1,'created_utc':datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(),
        'read_only':True,'freshness_limit_seconds':300,'fresh_reports':sum(counts.values()),'stale_reports_excluded':stale,
        'unreadable_reports':bad,'stages':dict(counts),'server_error_codes':dict(errors),
        'refused_1104_bot_indices':sorted(indices),'reports_with_positive_progress':gain,
        'newest_report_age_seconds':round(min(ages),1) if ages else None,'fleet':fleet,
        'processes':processes(),'credentials_and_raw_command_lines_collected':False,
        'note':'1104 means account already online; a second bot launcher and stale server sessions are hypotheses, not established causes.'}


def main():
    report=snapshot(ROOT)
    target=ROOT/'bot-login-diagnostics.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Проверка завершена. Файл: bot-login-diagnostics.json')
    print('Свежих отчётов:',report['fresh_reports'],'; отказы:',report['server_error_codes'])
    print('Персонажи, аккаунты и серверные данные не изменялись.')


if __name__=='__main__':main()

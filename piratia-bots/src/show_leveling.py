"""Read-only earned-XP summary from fleet reports, with explicit snapshot ages."""
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path


def collect(root,now=None):
    now=time.time() if now is None else now
    rows=[]
    for path in Path(root).glob('bot-report-*.json'):
        try:
            r=json.loads(path.read_text(encoding='utf-8-sig'))
            h=r['hunt'];w=h['world'];learn=h['hunting_learning'];p=r['progression']
            stamp=datetime.fromisoformat(r['time_utc'].replace('Z','+00:00')).timestamp()
            age=max(0,int(now-stamp));market=r.get('market',{})
            rows.append({'bot':r['bot_index'],'version':r.get('version',''),
                'level':w['level'],'earned_levels_this_session':max(0,p['level']-p['start_level']),
                'gold':w['gold'],'map':w['map'],'state':h['state'],
                'confirmed_stall':bool(market.get('active_confirmed',market.get('confirmed_opens',0)>0) and market.get('state')=='selling'),
                'xp_net':learn['session_xp_net'],'xp_per_minute':learn['session_xp_per_minute'],
                'seconds_without_xp':round(learn['seconds_without_xp']),
                'kills_with_own_hit':h['observed_deaths_with_own_hit'],
                'snapshot_age_seconds':age,'fresh':age<=120})
        except (OSError,ValueError,TypeError,KeyError,AttributeError):continue
    return sorted(rows,key=lambda row:row['bot'])


def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    root=Path(__file__).resolve().parents[1];rows=collect(root)
    if not rows:print('Нет пригодных отчётов. Сначала запусти ботов.');return 1
    fresh=[r for r in rows if r['fresh']];hunting=[r for r in fresh if not r['confirmed_stall']]
    print(f'Свежих отчётов: {len(fresh)}/{len(rows)}. Подтверждённых ларьков: {len(fresh)-len(hunting)}.')
    print(f"С положительным чистым опытом: {sum(r['xp_net']>0 for r in hunting)}/{len(hunting)} неторгующих ботов.")
    print(f"Без нового опыта более 10 минут: {sum(r['seconds_without_xp']>=600 for r in hunting)}.")
    print(f"Полученных уровней за текущие сессии: {sum(r['earned_levels_this_session'] for r in fresh)}.")
    for low,high in ((1,39),(40,49),(50,59),(60,69),(70,79),(80,999)):
        band=[r for r in hunting if low<=r['level']<=high]
        if band:print(f"Уровни {low}–{high if high<999 else 'выше'}: {len(band)}, положительный опыт у {sum(r['xp_net']>0 for r in band)}.")
    print('Худшие простои без ларька:')
    for r in sorted(hunting,key=lambda row:row['seconds_without_xp'],reverse=True)[:15]:
        print(f"№{r['bot']} | LV {r['level']} | без XP {r['seconds_without_xp']} сек. | {r['map']} | {r['state']}")
    target=root/'leveling-progress.csv'
    with target.open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print('CSV для Excel: '+str(target))
    print('Счётчики относятся к текущей сессии; старые отчёты исключены из сводки. Это не данные SQL.')
    return 0


if __name__=='__main__':raise SystemExit(main())

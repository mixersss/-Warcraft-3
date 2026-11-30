"""Export source-backed ground camps for the five requested40+ XP bands."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from navigation import Navigation
from farm_scouting import scout_points
from mob_knowledge import MobKnowledge


def main():
    assets=ROOT/'assets'
    monsters=MobKnowledge(assets/'world-mobs.json').monsters
    maps=json.loads((assets/'world-navigation.json').read_text())['maps']
    travel=json.loads((assets/'hunting-travel58.json').read_text())
    reachable={'garner','magicsea','darkblue'}
    edges=[(n['map'],r['map']) for n in travel['island_nodes'] for r in n['routes']]
    edges += [(e['map'],e['to_map']) for e in travel['entrances']]
    reachable.update(t['map'] for t in travel['tickets'])
    for _ in range(len(maps)):
        before=len(reachable)
        reachable.update(b for a,b in edges if a in reachable)
        if len(reachable)==before:break
    navigation={};stages={}
    for stage in (40,50,60,70,80):
        rows=[]
        for key,mob in monsters.items():
            if mob['territory']!=0 or not stage-5<=mob['level']<=stage+9 or mob.get('base_xp',0)<=0:continue
            for area in mob['locations']:
                name=area['map']
                if area.get('conditions_not_evaluated') or name not in maps or name not in reachable:continue
                nav=navigation.get(name)
                if nav is None:nav=navigation.setdefault(name,Navigation(assets/maps[name]['navigation']))
                points=scout_points(nav,[area],[],limit=3)
                if not points:continue
                rows.append({'model':int(key),'name':mob['name'],'level':mob['level'],'map':name,
                    'hp':mob['hp'],'base_xp':mob['base_xp'],'spawn_count':area.get('count',0),
                    'points_cm':[list(p) for p in points[:3]],
                    'coordinates':[[p[0]/100,p[1]/100] for p in points[:3]],
                    'normal_source_spawn':True,'dry_combat_points':True})
        # Keep actual species/map alternatives and their exact source points.
        unique={}
        for row in sorted(rows,key=lambda r:(-r['spawn_count'],abs(r['level']-stage),r['model'])):
            unique.setdefault((row['map'],row['model']),row)
        stages[str(stage)]=list(unique.values())
    result={'version':97,'stages':stages,'not_fixed_per_actor':True,
            'runtime_uses_actual_level_gear_skills_hp_and_observed_xp':True,
            'transport_requires_owned_ticket_fare_and_native_arrival':True,
            'live_monsters_and_open_maps_not_proven_by_static_sources':True}
    (ROOT/'knowledge/leveling-routes97.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    text=['# Проверенные исходные точки кача40+','',
          'Это обычные спавны на сухих боевых клетках, не обещание живого моба или открытого данжа.',
          'Бот выбирает по своему уровню/снаряжению, риску и фактическому XP, а не только по названию ступени.',
          'Поездка выполняется через существующий планировщик: билет/портал, оплата, подтверждённое прибытие, путь к лагерю.','']
    for stage,rows in stages.items():
        heading='## Уровень 80 и выше' if stage=='80' else '## Уровни '+stage+'–'+str(int(stage)+9)
        text += [heading,'',
                 '| Моб | Уровень | Карта | Точки X:Y |','|---|---:|---|---|']
        for row in rows[:12]:
            points=', '.join(f'{x:g}:{y:g}' for x,y in row['coordinates'])
            text.append(f"| {row['name']} | {row['level']} | {row['map']} | {points} |")
        text += ['',f'Всего видов/карт с исходными точками: {len(rows)}. Полный перечень — leveling-routes97.json.','']
    text += ['Учтены также обычные спавны из startup-spawns.json, как в рабочем планировщике. Условные спавны данжей и открытие карт подтверждаются живым сервером; статический перечень сам по себе этого не доказывает.','']
    (ROOT/'knowledge/LEVELING-ROUTES97.md').write_text('\n'.join(text))
    print({stage:len(rows) for stage,rows in stages.items()})


if __name__=='__main__':main()

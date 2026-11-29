"""Compile checked ground routes before release, never inside bot decisions."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from navigation import Navigation
from route_atlas import build,encode


def main():
    regions=json.loads((ROOT/'assets/regions.json').read_text())
    for name in ('garner','magicsea','darkblue','eastgoaf'):
        nav=Navigation(ROOT/'assets'/f'{name}-navigation.json')
        roots=[nav.cell(nav.nearest(p,12) or p) for p in regions.get(name,{}).get('spawns',[])]
        parents,stats=build(nav.cells,nav.width,nav.height,roots)
        data=encode(nav,parents,stats)
        path=ROOT/'assets'/f'{name}-routes92.json'
        path.write_text(json.dumps(data,separators=(',',':'))+'\n')
        print(name,stats,'bytes',path.stat().st_size,flush=True)


if __name__=='__main__':main()

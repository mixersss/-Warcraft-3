"""Source-checked static ground trees; never relax water or obstacle collision."""
import base64
import hashlib
import json
import zlib
from collections import deque


def build(cells,width,height,roots=()):
    parents=bytearray([255])*len(cells);components=0;visited=0
    starts=[y*width+x for x,y in roots if 0<=x<width and 0<=y<height]
    def fill(start):
        nonlocal components,visited
        if cells[start]!=1 or parents[start]!=255:return
        parents[start]=0;components+=1;queue=deque([start])
        while queue:
            cell=queue.popleft();visited+=1;x=cell%width
            for other,back in ((cell-width,2),(cell+width,1),(cell-1,4),(cell+1,3)):
                if not 0<=other<len(cells):continue
                if back==4 and x==0 or back==3 and x==width-1:continue
                if cells[other]==1 and parents[other]==255:
                    parents[other]=back;queue.append(other)
    for start in starts:fill(start)
    for start,value in enumerate(cells):
        if value==1 and parents[start]==255:fill(start)
    return bytes(parents),{'components':components,'visited_cells':visited}


def encode(nav,parents,stats):
    return {'version':1,'map':nav.map,'origin':list(nav.origin),'width':nav.width,'height':nav.height,
            'source_sha256':hashlib.sha256(nav.cells).hexdigest(),
            'parents_sha256':hashlib.sha256(parents).hexdigest(),
            'parents_zlib':base64.b64encode(zlib.compress(parents,9)).decode(),
            **stats,'edges':'four cardinal dry grid cells; no diagonal corner cutting'}


class RouteAtlas:
    def __init__(self,nav,path):
        data=json.loads(path.read_text(encoding='utf-8'))
        if (data.get('version')!=1 or data.get('map')!=nav.map or data.get('origin')!=list(nav.origin)
                or (data.get('width'),data.get('height'))!=(nav.width,nav.height)
                or data.get('source_sha256')!=hashlib.sha256(nav.cells).hexdigest()):
            raise ValueError('Route atlas does not match ground geometry')
        parents=zlib.decompress(base64.b64decode(data['parents_zlib']))
        if len(parents)!=len(nav.cells) or hashlib.sha256(parents).hexdigest()!=data['parents_sha256']:
            raise ValueError('Invalid route atlas parent field')
        self.parents=parents;self.width=nav.width;self.height=nav.height

    def chain(self,cell):
        width=self.width;x,y=cell
        if not 0<=x<width or not 0<=y<self.height:return ()
        index=y*width+x;result=[];seen=set()
        for _ in range(16384):
            if index in seen or not 0<=index<len(self.parents):return ()
            seen.add(index);result.append(index);direction=self.parents[index]
            if direction==0:return result
            x=index%width
            if direction==1:index-=width
            elif direction==2:index+=width
            elif direction==3 and x>0:index-=1
            elif direction==4 and x<width-1:index+=1
            else:return ()
        return ()

    def path(self,nav,start,goal):
        a=self.chain(start);b=self.chain(goal)
        if not a or not b or a[-1]!=b[-1]:return ()
        indices={cell:i for i,cell in enumerate(a)}
        match=next((j for j,cell in enumerate(b) if cell in indices),None)
        if match is None:return ()
        cells=a[:indices[b[match]]+1]+list(reversed(b[:match]))
        route=[]
        for index in cells:
            cell=index%self.width,index//self.width
            if not nav.free(cell):return ()
            route.append(nav.position(cell))
        return tuple(route)

    def disconnected(self,start,goal):
        a=self.chain(start);b=self.chain(goal)
        return bool(a and b and a[-1]!=b[-1])

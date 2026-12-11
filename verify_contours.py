"""Compare DTM contour intersections on both sides of each interior tile edge."""
import json
from pathlib import Path
from collections import defaultdict

def verify(root):
    doc=json.loads((root/'reference.json').read_bytes())
    vertices=defaultdict(set)
    sides=defaultdict(list)
    for tile in doc['layers']:
        if 'contours' not in tile:
            continue
        l,b,r,t=tile['bounds']
        edges=((l,b,l,t),(r,b,r,t),(l,t,r,t),(l,b,r,b))
        for edge in edges:
            sides[edge].append(tile['id'])
        for h,kind,d,line in json.loads((root/tile['contours']['file']).read_bytes()):
            for x,y in line:
                if x in (0,r-l) and 0<y<t-b:
                    vertices[(edges[int(x!=0)],tile['id'])].add((h,kind,y))
                if y in (0,t-b) and 0<x<r-l:
                    vertices[(edges[2+int(y!=0)],tile['id'])].add((h,kind,x))
    pairs=shared=unpaired=0
    for edge,ids in sides.items():
        if len(ids)==2:
            a,b=(vertices[(edge,i)] for i in ids)
            pairs+=1
            shared+=len(a&b)
            unpaired+=len(a^b)
    print('Contour borders',pairs,'matched edge vertices',shared,'unpaired',unpaired)
    assert unpaired==0

if __name__=='__main__':
    verify(Path('/project'))

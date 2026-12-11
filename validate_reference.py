"""Audit owned content and verify samples against source pixels in the reference image."""
import json
import sqlite3
from pathlib import Path
from contextlib import ExitStack
import numpy as np
import rasterio as rio
from plyfile import PlyData
from assets import Store,sha
from terrain import Mosaic,local,world
from radiometry import corrected
from contours import classify

root=Path('/project')
s=Store(root)
s.verify_base()
for name,rec in s.files.items():
    assert sha(s.target(name))==rec['sha256'],name
doc=json.loads((root/'reference.json').read_bytes())
assert doc['origin']==s.project['origin']
counts={}
edges={}
matches=0
from verify_contours import verify
verify(root)
with ExitStack() as stack, rio.Env(GDAL_PAM_ENABLED='NO',GDAL_CACHEMAX=268435456):
    m=Mosaic(Path('/input'),doc['inputs'],stack)
    model=doc['quality']['radiometry']
    mix=doc['parameters']['blend']
    for tile in doc['layers']:
        l,b,r,t=tile['bounds']
        for k,rec in tile.get('vegetation',{}).items():
            data=PlyData.read(str(root/rec['file']))['vertex']
            assert len(data)==rec['count']
            counts[k]=counts.get(k,0)+len(data)
            x,y,z=np.stack([data[c] for c in 'xyz']).astype(float)+np.array(doc['origin'])[:,None]
            assert ((l<=x)&(x<r)&(b<=y)&(y<t)).all()
            assert np.allclose(world(local([x[0],y[0],z[0]],doc['origin']),doc['origin']),[x[0],y[0],z[0]])
            if doc['parameters']['color']=='rgb':
                rgb,ok=corrected(m,model,x[:16],y[:16],mix)
                actual=np.stack([data['f_dc_'+str(i)][:16] for i in range(3)],axis=1)
                assert np.allclose((actual[ok]*.28209479177387814+.5)*255,rgb[ok],atol=.01)
        if 'normalized' in tile['surfaces']:
            with rio.open(root/tile['surfaces']['normalized']['file']) as image:
                a=image.read()
            n=doc['pixels']
            x=np.arange(1,n,73)
            rgb,ok=corrected(m,model,l+(x-.5)*(r-l)/n,t-(x-.5)*(t-b)/n,mix)
            assert np.array_equal(a[:3,x,x].T,rgb)
            for key,strip in [((l,b,l,t),a[:,:,:2]),((r,b,r,t),a[:,:,-2:]),
                              ((l,t,r,t),a[:,:2,:]),((l,b,r,b),a[:,-2:,:])]:
                if key in edges:
                    assert np.array_equal(edges.pop(key),strip)
                    matches+=1
                else:
                    edges[key]=strip.copy()
if 'contourSource' in doc:
    db=sqlite3.connect('file:/project/derived/contours.gpkg?immutable=1',uri=True)
    assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert db.execute('select srs_id from gpkg_geometry_columns').fetchone()[0]==3067
    for z,kind,interval in db.execute('select height,class,interval from contours'):
        assert classify(z)==(kind,interval)
print('Verified',len(s.files),'owned files, splats',counts,'texture pairs',matches)
"""Adapt SBNorth LAS-to-layers Gaussian PLY fields to a tiled streaming writer."""
from pathlib import Path
import math
import numpy as np
import rasterio as rio
import laspy
from converter import ply_header, SH_C0, FIELDS, class_info
from assets import fingerprint, sha
from terrain import intersects,event
from radiometry import corrected


def generate(s,tiles,m,model,rgbkey,a):
    origin=np.array(s.base['origin'],dtype=float)
    dtm=next(x for x in s.base['layers'] if x['type']=='dtm')
    settings=[sha(Path(__file__)),sha(Path('converter.py')),a.stride,a.color,a.scale,a.opacity,
              origin.tolist(),rgbkey if a.color=='rgb' else dtm['sha256'] if a.color=='height' else None]
    if a.color=='height':
        with rio.open(s.root/dtm['file']) as f:
            z=f.read(1)
            inverse=~f.transform
    for tile in tiles:
        l,b,r,t=box=tile['bounds']
        tile['vegetation']={}
        for code in (3,4,5):
            sources=[x for x in s.base['layers'] if x.get('classification')==code and intersects(box,x['bounds'])]
            if not sources:
                continue
            def write(p):
                total=missing=0
                with p.open('wb') as out:
                    out.write(ply_header('000000000000'))
                    for source in sources:
                        with laspy.open(s.root/source['file']) as f:
                            offset=0
                            for points in f.chunk_iterator(200000):
                                # Thin by stable source ordinal before raster access.
                                q=points[(-offset)%a.stride::a.stride]
                                offset+=len(points)
                                x,y=np.asarray(q.x),np.asarray(q.y)
                                mask=(x>=l)&(x<r)&(y>=b)&(y<t)
                                if not mask.any():
                                    continue
                                xyz=np.column_stack((x[mask],y[mask],np.asarray(q.z)[mask]))
                                q=q[mask]
                                if a.color=='rgb':
                                    rgb,ok=corrected(m,model,xyz[:,0],xyz[:,1],a.blend)
                                    missing+=int((~ok).sum())
                                    rgb[~ok]=128
                                    rgb=rgb/255.
                                elif a.color=='original':
                                    rgb=np.stack([q.red,q.green,q.blue],axis=1)/65535.
                                elif a.color=='intensity':
                                    rgb=np.asarray(q.intensity)[:,None]/65535.
                                elif a.color=='class':
                                    rgb=np.array(class_info(code)[2])/255.
                                else:
                                    col,row=inverse*(xyz[:,0],xyz[:,1])
                                    h=np.clip((xyz[:,2]-z[row.astype(int),col.astype(int)])/30.,0,1)
                                    rgb=np.stack((h,1-h,h*0+.2),axis=1)
                                    rgb[~np.isfinite(h)]=.5
                                data=np.zeros((len(q),len(FIELDS)),'<f4')
                                data[:,:3]=xyz-origin
                                data[:,3:6]=(rgb-.5)/SH_C0
                                data[:,6]=math.log(a.opacity/(1-a.opacity))
                                data[:,7:10]=math.log(a.scale)
                                data[:,10]=1
                                out.write(data.tobytes())
                                total+=len(q)
                    out.seek(0)
                    out.write(ply_header(f'{total:012d}'))
                event('vegetation',tile=tile['tile'],code=code,count=total,missing=missing)
            key=fingerprint('splat1',settings,box,code,[x['sha256'] for x in sources])
            name='derived/'+tile['tile']+f'/v{code}.ply'
            rec=s.put(name,key,write,'vegetation')
            count=(rec['size']-len(ply_header('000000000000')))//(4*len(FIELDS))
            if count:
                tile['vegetation'][str(code)]=dict(count=count,**rec)

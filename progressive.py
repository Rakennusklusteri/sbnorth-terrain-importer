"""One reversible vegetation pilot. Every observation occurs in exactly one block."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np
import laspy
from assets import Store, checked, fingerprint, sha
from terrain import intersects

# Cell-local XY centimetres, absolute height centimetres, RGB8, source ordinal
# modulo 20 (comparison only), class, adaptive horizontal scale in centimetres.
POINT=np.dtype([('x','<u2'),('y','<u2'),('z','<i4'),('rgb','u1',3),
                ('ordinal','u1'),('code','u1'),('sigma','u1')])
LEVELS=(5,20,50,100)


def spatial_order(xyz, size=3):
    """Shuffle within voxels, visit occupied voxels once before second returns."""
    vox=np.floor(xyz/size).astype('i8')
    _,inverse,counts=np.unique(vox,axis=0,return_inverse=True,return_counts=True)
    inverse=inverse.reshape(-1)
    rng=np.random.default_rng(202612)
    random=rng.random(len(xyz))
    order=np.lexsort((random,inverse))
    rank=np.empty(len(order),dtype=int)
    rank[order]=np.arange(len(order))-np.repeat(np.cumsum(counts)-counts,counts)
    # Density proxy from the number of neighbours in a 3D bin.
    sigma=np.clip(65/np.sqrt(counts[inverse]),28,62).astype('u1')
    return np.lexsort((rng.random(len(order)),rank)),sigma


def pieces(xyz,rgb,ordinal,code):
    order,sigma=spatial_order(xyz)
    a=np.empty(len(xyz),POINT)
    cm=np.rint(xyz*100)
    if np.any(cm[:,:2]<0) or np.any(cm[:,:2]>65535) or np.any(abs(cm[:,2])>2**31-1):
        raise ValueError('Point outside encoding range')
    a['x'],a['y'],a['z']=cm.T
    a['rgb'],a['ordinal'],a['code'],a['sigma']=rgb,ordinal,code,sigma
    start=0
    for level in LEVELS:
        end=(len(order)*level+99)//100
        if end>start:
            yield level,a[order[start:end]]
        start=end


def generate(s,tile,group='forest-pilot', correction=None, color_key=None):
    l,b,r,t=tile['bounds']
    if r<=l or t<=b:
        raise ValueError('Invalid forest tile')
    folder='derived/'+group+'/'+tile['tile']+'/'
    sources=[x for x in s.base['layers'] if x.get('classification') in (3,4,5) and intersects(tile['bounds'],x['bounds'])]
    key=fingerprint('forest1',sha(Path(__file__)),tile['bounds'],s.project['origin'],sources,color_key)
    out=dict(schema='sbnorth.forest/1',tile=tile['tile'],origin=s.project['origin'],bounds=tile['bounds'],
             levels=LEVELS,record=POINT.itemsize,cells=[],counts={},stride={})
    for code in (3,4,5):
        cells={}
        for src in sources:
            if src['classification']!=code:
                continue
            path=checked(s.root,src['file'])
            if sha(path)!=src['sha256']:
                raise ValueError('LAZ fingerprint changed')
            offset=0
            with laspy.open(path) as reader:
                for q in reader.chunk_iterator(200000):
                    x,y=np.asarray(q.x),np.asarray(q.y)
                    keep=(x>=l)&(x<r)&(y>=b)&(y<t)
                    ordinal=(offset+np.flatnonzero(keep))%20
                    offset+=len(q)
                    if not keep.any():
                        continue
                    q=q[keep]
                    xyz=np.column_stack((x[keep],y[keep],np.asarray(q.z)))
                    rgb=np.column_stack((q.red,q.green,q.blue))//257
                    if not np.all(np.asarray(q.classification)==code):
                        raise ValueError('Unexpected class')
                    if 'sbn_valid' in q.point_format.dimension_names:
                        rgb[np.asarray(q.sbn_valid)==0]=128
                    if correction:
                        rgb,valid=correction(xyz)
                        rgb[~valid]=128
                    grid=np.floor((xyz[:,:2]-[l,b])/250).astype(int)
                    index=grid[:,0]*10000+grid[:,1]
                    for cell in np.unique(index):
                        mask=index==cell
                        cells.setdefault(int(cell),[]).append((xyz[mask],rgb[mask],ordinal[mask]))
        totals=np.zeros(4,dtype=int)
        for cell,groups in sorted(cells.items()):
            x0=l+(cell//10000)*250
            y0=b+(cell%10000)*250
            xyz,rgb,ordinal=[np.concatenate(parts) for parts in zip(*groups)]
            xyz[:,:2]-=[x0,y0]
            totals+=[int((ordinal%stride==0).sum()) for stride in (20,5,2,1)]
            entry=dict(x=x0,y=y0,code=code,count=len(xyz),blocks=[])
            for level,a in pieces(xyz,rgb,ordinal,code):
                name=folder+f'{x0}_{y0}_{code}_{level}.bin'
                rec=s.put(name,fingerprint(key,name),
                          lambda p:p.write_bytes(gzip.compress(a.tobytes(),compresslevel=2,mtime=0)),group)
                entry['blocks'].append(dict(file=name,count=len(a),level=level,size=rec['size'],sha256=rec['sha256']))
            out['cells'].append(entry)
        out['counts'][str(code)]=int(totals[-1])
        out['stride'][str(code)]=totals.tolist()
        print('Class',code,'stride 20/5/2/1',totals,flush=True)
    out['bytes']=sum(q['size'] for c in out['cells'] for q in c['blocks'])
    print('Packed bytes',out['bytes'])
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--tile',default='tiles/306000_6676500')
    p.add_argument('--clean',action='store_true')
    a=p.parse_args()
    s=Store('/project',0 if a.clean else 512*1024**2)
    if not a.clean:
        t=next(x for x in s.base['layers'] if x.get('tile')==a.tile)
        doc=generate(s,t)
        s.put('derived/forest-pilot/index.json',fingerprint(doc),lambda p:p.write_text(json.dumps(doc)),'forest-pilot')
    s.prune({'forest-pilot'})
    print('Peak bytes',Path('/sys/fs/cgroup/memory.peak').read_text())
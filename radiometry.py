"""Fit all image pairs together, without chaining adjacent corrections."""
import numpy as np
from terrain import Mosaic, inventory, event
from pathlib import Path
from contextlib import ExitStack
import rasterio as rio


def sample_one(m,i,x,y):
    # Reuse cached raster windows across seam sampling and texture export.
    r,_=m.images[i]
    t=r.transform
    a=np.floor((y-t.f)/t.e).astype(int)
    b=np.floor((x-t.c)/t.a).astype(int)
    inside=(a>=0)&(b>=0)&(a<r.height)&(b<r.width)
    stride=(r.width+1023)//1024
    idx=np.flatnonzero(inside)
    k=a[idx]//1024*stride+b[idx]//1024
    rgb=np.zeros((len(x),3),'u1')
    for key in np.unique(k):
        j=idx[k==key]
        data,valid=m.block(i,int(key%stride),int(key//stride))
        u,v=a[j]%1024,b[j]%1024
        rgb[j]=data[:,u,v].T
        inside[j]=valid[u,v]
    return rgb,inside


def fit(m,mode='balance',strength=.65):
    n=len(m.images)
    pairs=[]
    equations=[]
    rhs=[]
    metrics=[]
    for i,(r,_) in enumerate(m.images):
        for j,(s,_) in enumerate(m.images[:i]):
            lo=np.maximum(r.bounds[:2],s.bounds[:2])
            hi=np.minimum(r.bounds[2:],s.bounds[2:])
            if (hi<lo).any() or (hi==lo).all():
                continue
            edge=bool((hi==lo).any())
            xy=lo[:,None]+(hi-lo)[:,None]*np.random.default_rng(42).random((2,4096))
            def side(k,image):
                d=np.sign((np.array(image.bounds[:2])+image.bounds[2:])/2-lo)
                return sample_one(m,k,*(xy+d[:,None]*(hi==lo)[:,None]*1.25))
            a,u=side(i,r)
            b,v=side(j,s)
            a,b=a.astype(float),b.astype(float)
            ok=u&v&(a.min(1)>6)&(b.min(1)>6)&(a.max(1)<248)&(b.max(1)<248)
            ok&=(np.abs(a-b).max(1)<65)&(np.abs((a-b)-(a-b).mean(1)[:,None]).max(1)<22)
            a,b=a[ok],b[ok]
            metric=dict(pair=[i,j],method='boundary' if edge else 'overlap',samples=len(a))
            metrics.append(metric)
            if len(a)<128:
                metric['warning']='insufficient comparable pixels'
                continue
            q=[10,25,50,75,90] if mode=='histogram' else [20,50,80]
            w=.6 if edge else 1.
            for x,y in zip(np.percentile(a,q,axis=0),np.percentile(b,q,axis=0)):
                row=np.zeros((2*n,3))
                row[2*i:2*i+2]=[(x-128)/100,np.ones(3)]
                row[2*j:2*j+2]=[-(y-128)/100,-np.ones(3)]
                equations.append(row*w)
                rhs.append((y-x)*w)
            pairs.append((metric,i,j,a,b))
    params=np.zeros((2*n,3))
    if equations and mode!='original':
        for c in range(3):
            A=np.array(equations)[:,:,c]
            params[:,c]=np.linalg.solve(A.T@A+np.eye(2*n)*.35,A.T@np.array(rhs)[:,c])
    gain=1+strength*np.clip(params[::2]/100,-.08,.08)
    offset=strength*np.clip(params[1::2],-12,12)+(1-gain)*128
    for metric,i,j,a,b in pairs:
        def score(diff):
            return float(np.mean(np.abs(np.median(diff,axis=0))))
        metric.update(before=score(a-b),after=score(a*gain[i]+offset[i]-b*gain[j]-offset[j]))
    return dict(mode=mode,strength=strength,gain=gain.tolist(),offset=offset.tolist(),seams=metrics,
                images=[Path(r.name).name for r,_ in m.images])


def corrected(m,model,x,y,blend=0):
    out=np.zeros((len(x),3))
    weight=np.zeros(len(x))
    for i,(r,_) in enumerate(m.images):
        l,b,h,t=r.bounds
        if x.max()<l or x.min()>=h or y.max()<=b or y.min()>t:
            continue
        rgb,ok=sample_one(m,i,x,y)
        if blend:
            w=np.clip(np.minimum.reduce([x-l,h-x,y-b,t-y])/blend,.01,1)*ok
        else:
            w=ok&(weight==0)
        out+=(rgb*model['gain'][i]+model['offset'][i])*w[:,None]
        weight+=w
    return np.clip(np.rint(out/np.maximum(weight[:,None],.001)),0,255).astype('u1'),weight>0


if __name__=='__main__':
    with ExitStack() as stack, rio.Env(GDAL_PAM_ENABLED='NO',GDAL_CACHEMAX=268435456):
        root=Path('/input')
        m=Mosaic(root,inventory(root,None),stack)
        model=fit(m)
        event('pilot',**model)
        # One central 600 m seam transect, two sides of the 308000 boundary.
        for n in (6671700,6672300):
            y=np.arange(n,n+300,.5)
            x=np.full(len(y),308000.)
            for label,params in [('original',fit(m,'original')),('balanced',model)]:
                a,u=corrected(m,params,x-.25,y)
                b,v=corrected(m,params,x+.25,y)
                event(label,north=n,median_bias=np.median((a.astype(float)-b)[u&v],axis=0).tolist())

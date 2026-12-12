"""Generate optional layers from a verified Phase 2 project in place."""
import argparse
import json
import os
import math
import tempfile
from pathlib import Path
from contextlib import ExitStack
import numpy as np
import rasterio as rio
from assets import Store, fingerprint, checked, sha
from terrain import Mosaic, event, now, inventory
from radiometry import corrected, fit

ROOT=Path('/project')
SOURCE=Path('/input')


def png(path,rgba):
    with rio.open(path,'w',driver='PNG',count=4,width=rgba.shape[2],height=rgba.shape[1],dtype='uint8') as f:
        f.write(rgba)


def gradient(z,step,az,alt,multi,limits):
    north,east=np.gradient(z,-step,step)
    norm=np.sqrt(1+east**2+north**2)
    a=np.deg2rad(alt)
    light=0
    angles=[az+i for i in (-45,0,45,90)] if multi else [az]
    for angle in np.deg2rad(angles):
        light+=np.clip((np.sin(a)-np.cos(a)*(east*np.sin(angle)+north*np.cos(angle)))/norm,0,1)/len(angles)
    slope=np.rad2deg(np.arctan(np.hypot(north,east)))
    def rgba(v,colors):
        out=np.zeros((4,*v.shape),'u1')
        for k,ramp in enumerate(zip(*colors)):
            out[k]=np.interp(np.nan_to_num(v),np.linspace(0,1,len(colors)),ramp)
        out[3]=(np.isfinite(v)&np.isfinite(z))*255
        return out
    lo,hi=limits
    return dict(hill=rgba(light,[(20,20,20),(255,255,255)]),
                slope=rgba(slope/90,[(240,246,209),(244,158,55),(152,35,27),(57,18,55)]),
                elevation=rgba((z-lo)/max(.001,hi-lo),[(22,92,101),(116,168,91),(226,196,120),(145,92,66),(248,247,233)]))


def surface(path,m,model,box,n,blend):
    l,b,r,t=box
    buf=np.zeros((4,n+2,n+2),'u1')
    for start in range(0,n+2,64):
        y,x=np.mgrid[start:min(n+2,start+64),0:n+2]
        rgb,ok=corrected(m,model,l+(x.ravel()-.5)*(r-l)/n,t-(y.ravel()-.5)*(t-b)/n,blend)
        buf[:3,start:start+len(x)]=rgb.T.reshape(3,-1,n+2)
        buf[3,start:start+len(x)]=ok.reshape(-1,n+2)*255
    png(path,buf)


def build(s,a,stack):
    # Normalize numeric and unordered options before computing dependency keys.
    for field in ('az','alt','blend'):
        value=getattr(a,field)
        if int(value)==value:
            setattr(a,field,int(value))
    a.derive=[k for k in ('slope','hill','elevation') if k in a.derive]
    s.verify_base()
    # Recover previously published keys after interrupted equivalent regeneration.
    existing=s.files.get('reference.json')
    if existing and (ROOT/'reference.json').exists() and sha(ROOT/'reference.json')==existing['sha256']:
        published=json.loads((ROOT/'reference.json').read_bytes())
        for tile in published['layers']:
            for rec in tile['surfaces'].values():
                cached=s.files.get(rec['file'])
                if cached and cached['sha256']==rec['sha256']:
                    cached['key']=rec['key']
        s.save()
    settings=s.project['settings']
    tiles=[dict(x) for x in s.base['layers'] if x['type']=='terrain']
    if a.tile:
        tiles=[x for x in tiles if x['tile']==a.tile]
    if not tiles:
        raise ValueError('No matching tiles')
    if a.tile and (ROOT/'reference.json').exists():
        old=json.loads((ROOT/'reference.json').read_bytes())
        if set(x['tile'] for x in old['layers'])!={a.tile}:
            raise ValueError('Run a pilot only before expanding this project')
    items=inventory(SOURCE,settings['dem'])
    if [(i['file'],i['sha256']) for i in items]!=[(i['file'],i['sha256']) for i in settings['inputs']]:
        raise ValueError('Changed inputs. Refresh affected source derivatives before use.')
    rgb=[i for i in items if i['kind']=='rgb']
    for i in rgb:
        with rio.open(SOURCE/i['file']) as image:
            i['acquired']=image.tags().get('TIFFTAG_DATETIME')
    m=Mosaic(SOURCE,items,stack)
    fitkey=fingerprint('fit1',rgb,a.mode,a.strength,sha(Path('radiometry.py')))
    rec=s.put('derived/radiometry.json',fitkey,lambda p:p.write_text(json.dumps(fit(m,a.mode,a.strength))),'surface')
    model=json.loads((ROOT/rec['file']).read_bytes())
    event('balance',**model)
    rgbkey=fingerprint(fitkey,model,a.blend)
    dtm=next(x for x in s.base['layers'] if x['type']=='dtm')
    with rio.open(ROOT/dtm['file']) as f:
        if f.width*f.height>25000000 or f.crs.to_epsg()!=3067:
            raise ValueError('Unsupported DTM size or CRS')
        z=f.read(1,masked=True).filled(np.nan)
        step=f.res[0]
    limits=a.range or [float(np.nanmin(z)),float(np.nanmax(z))]
    options=dict(hill=[a.az,a.alt,a.multi],slope=[0,90],elevation=limits)
    topo=None
    if a.map:
        r=stack.enter_context(rio.open('/maps/'+a.map))
        if r.crs.to_epsg()!=3067 or r.transform.b or r.transform.d or r.count<3 or r.dtypes[0]!='uint8':
            raise ValueError('Use north-up EPSG:3067 RGB8 map')
        topo=Mosaic(Path('/maps'),[dict(kind='rgb',file=a.map,bands=[1,2,3])],stack)
        mapkey=sha(Path('/maps')/a.map)
    rasters=None
    n=settings['pixels']
    for tile in tiles:
        box=tile['bounds']
        folder='derived/'+tile['tile']+'/'
        event('surface',tile=tile['tile'])
        surfaces=tile['surfaces']={}
        if a.mode!='original' or a.blend:
            surfaces['normalized']=s.put(folder+'normalized.png',fingerprint('rgb1',rgbkey,box,n),
                lambda p:surface(p,m,model,box,n,a.blend),'surface')
        if topo:
            surfaces['map']=s.put(folder+'map.png',fingerprint('map1',mapkey,box,n),
                lambda p:surface(p,topo,dict(gain=[[1]*3],offset=[[0]*3]),box,n,0),'surface')
        for kind in a.derive:
            def write(p):
                nonlocal rasters
                if rasters is None:
                    rasters=gradient(z,step,a.az,a.alt,a.multi,limits)
                # Same texel centres and one-pixel apron as the embedded original.
                l,b,r,t=box
                col=np.rint((l+(np.arange(n+2)-.5)*(r-l)/n-s.base['extent'][0])/step).astype(int)
                row=np.rint((s.base['extent'][3]-t+(np.arange(n+2)-.5)*(t-b)/n)/step).astype(int)
                png(p,rasters[kind][:,row.clip(0,z.shape[0]-1)[:,None],col.clip(0,z.shape[1]-1)])
            surfaces[kind]=s.put(folder+kind+'.png',fingerprint(kind,'1',options[kind],dtm['sha256'],box,n),write,'surface')
    if a.vegetation and not a.stride:
        from progressive import generate
        if a.color not in ('rgb','original'):
            raise ValueError('Progressive blocks require rgb or original color')
        def sample(xyz):
            return corrected(m,model,xyz[:,0],xyz[:,1],a.blend)
        for tile in tiles:
            tile['forest']=generate(s,tile,'vegetation',sample if a.color=='rgb' else None,
                                    rgbkey if a.color=='rgb' else None)
    elif a.vegetation:
        from vegetation import generate
        generate(s,tiles,m,model,rgbkey,a)
    if a.contours:
        for tile in tiles:
            name='derived/'+tile['tile']+'/contours.json'
            rec=s.files[name]
            if sha(s.target(name))!=rec['sha256']:
                raise ValueError('Changed contour asset')
            tile['contours']=dict(file=name,**rec)
    config=dict(vars(a))
    doc={k:s.base[k] for k in ('id','schema','version','horizontal','vertical','origin','extent','transform','provider','license','attribution')}
    doc.update(layers=tiles,inputs=rgb,source='local',quality=dict(radiometry=model,step=step,limits=limits),
               profile='sbnorth.reference/1',parameters=config,grid=settings['tile'],pixels=n)
    if a.map:
        doc['map']=dict(file=a.map,attribution=a.attribution,sha256=mapkey)
    if a.contours:
        import sqlite3
        with sqlite3.connect('file:/project/derived/contours.gpkg?immutable=1',uri=True) as db:
            counts=dict(db.execute('select class,count(*) from contours group by class'))
        doc['quality']['contourCounts']=counts
        config['fine']=bool(counts.get('fine'))
        doc['contourSource']=s.files['derived/contours.gpkg']['sha256']
    def publish(path):
        doc['history']=[dict(software='sbnorth-reference',version='0.2.1.1',time=now(),image=os.getenv('IMAGE_ID'))]
        path.write_text(json.dumps(doc,indent=2,allow_nan=False))
    s.put('reference.json',fingerprint('ref1',doc),publish,'reference')
    s.prune({'surface','vegetation'} if a.contours else {'surface','vegetation','contour'})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--tile')
    p.add_argument('--mode',choices=['balance','original','histogram'],default='balance')
    p.add_argument('--strength',type=float,default=.65)
    p.add_argument('--blend',type=float,default=0)
    p.add_argument('--az',type=float,default=315)
    p.add_argument('--alt',type=float,default=45)
    p.add_argument('--multi',action='store_true')
    p.add_argument('--range',type=float,nargs=2)
    p.add_argument('--derive',nargs='*',choices=['slope','hill','elevation'],default=['slope','hill','elevation'])
    p.add_argument('--map')
    p.add_argument('--attribution')
    p.add_argument('--contours',action='store_true')
    p.add_argument('--vegetation',action='store_true')
    p.add_argument('--stride',type=int,default=0)
    p.add_argument('--scale',type=float,default=.65)
    p.add_argument('--opacity',type=float,default=.85)
    p.add_argument('--color',choices=['rgb','original','class','intensity','height'],default='rgb')
    a=p.parse_args()
    if not (0<=a.strength<=1 and 0<=a.blend<=500 and 0<a.scale<10 and 0<a.opacity<1 and a.stride>=0
            and 0<=a.alt<=90 and 0<=a.az<=360 and (not a.range or a.range[0]<a.range[1])):
        p.error('Invalid parameters')
    if a.map and (Path(a.map).name!=a.map or not a.attribution):
        p.error('Expected map basename and attribution')
    with ExitStack() as stack, rio.Env(GDAL_PAM_ENABLED='NO',GDAL_CACHEMAX=268435456,GDAL_NUM_THREADS='2'):
        build(Store(ROOT),a,stack)
    print('peak bytes',Path('/sys/fs/cgroup/memory.peak').read_text())
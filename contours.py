"""Global GDAL isolines, with phase-preserving segments for browser tiles."""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from assets import Store, fingerprint, sha


def classify(z):
    half=round(2*z)
    if abs(half-2*z)>1e-6:
        raise ValueError('Not a half-metre elevation')
    return next((name,k/2) for k,name in ((50,'index'),(10,'standard'),(5,'auxiliary'),(1,'fine')) if half%k==0)


def generate(path,raster,step,datum):
    from osgeo import ogr,gdal
    driver=ogr.GetDriverByName('GPKG')
    path.unlink()  # empty mkstemp file owned by the active writer
    db=driver.CreateDataSource(str(path))
    layer=db.CreateLayer('contours',raster.GetSpatialRef(),ogr.wkbLineString)
    for name,kind in [('cid',ogr.OFTInteger),('height',ogr.OFTReal),('class',ogr.OFTString),
                      ('interval',ogr.OFTReal),('dtm',ogr.OFTString),('crs',ogr.OFTString),
                      ('vertical',ogr.OFTString),('version',ogr.OFTString)]:
        layer.CreateField(ogr.FieldDefn(name,kind))
    layer.StartTransaction()
    gdal.ContourGenerate(raster.GetRasterBand(1),float(step),0.,[],1,-99999.,layer,0,1)
    layer.CommitTransaction()
    layer.StartTransaction()
    for f in layer:
        name,interval=classify(f['height'])
        for key,value in dict(vertical=datum or 'unknown',dtm='dtm',crs='EPSG:3067',
                              version='0.2.1',interval=interval).items():
            f.SetField(key,value)
        f.SetField('class',name)
        layer.SetFeature(f)
    layer.CommitTransaction()
    layer=None
    db=None


def split(layer,path,box):
    l,b,r,t=box
    # Include points which round onto an edge in the millimetre export.
    layer.SetSpatialFilterRect(l-.001,b-.001,r+.001,t+.001)
    with path.open('w') as stream:
        stream.write('[')
        sep=''
        for f in layer:
            geom=f.GetGeometryRef()
            prev=None
            run=[]
            distance=0.
            for i in range(geom.GetPointCount()+1):
                q=tuple(round(v,3) for v in geom.GetPoint(i)[:2]) if i<geom.GetPointCount() else None
                if prev:
                    hit=q and min(prev[0],q[0])<=r and max(prev[0],q[0])>=l and min(prev[1],q[1])<=t and max(prev[1],q[1])>=b
                    if hit:
                        if not run:
                            start=distance
                            run=[prev]
                        run.append(q)
                    elif run:
                        line=[f['height'],f['class'],round(start,3),
                              [[round(a-l,3),round(t-c,3)] for a,c in run]]
                        stream.write(sep+json.dumps(line,separators=(',',':')))
                        sep=','
                        run=[]
                    if q:
                        distance+=math.dist(prev,q)
                prev=q
        stream.write(']')


def main():
    import shutil
    import tempfile
    from osgeo import ogr,gdal,osr
    # SQLite in the conda build needs a writable location for its PROJ sidecars.
    with tempfile.TemporaryDirectory() as folder:
        shutil.copyfile('/opt/conda/share/proj/proj.db',folder+'/proj.db')
        osr.SetPROJSearchPaths([folder])
        osr.UseExceptions()
        osr.SpatialReference().ImportFromEPSG(3067)
        process()


def process():
    from osgeo import ogr,gdal
    gdal.UseExceptions()
    ogr.UseExceptions()
    p=argparse.ArgumentParser()
    p.add_argument('--fine',action='store_true')
    p.add_argument('--tile')
    args=p.parse_args()
    s=Store('/project')
    tiles=[x for x in s.base['layers'] if x['type']=='terrain' and (not args.tile or args.tile==x['tile'])]
    if not tiles or (args.tile and (s.root/'reference.json').exists() and
            len(json.loads((s.root/'reference.json').read_bytes())['layers'])>1):
        raise ValueError('Invalid pilot selection')
    dtm=next(x for x in s.base['layers'] if x['type']=='dtm')
    src=s.root/'dtm.tif'
    if dtm['file']!='dtm.tif' or src.is_symlink() or sha(src)!=dtm['sha256']:
        raise ValueError('Changed DTM')
    raster=gdal.Open(str(src))
    if raster.RasterXSize*raster.RasterYSize>25000000:
        raise ValueError('DTM too large')
    opts={}
    if args.tile:
        l,b,r,t=tiles[0]['bounds']
        opts['projWin']=[l-10,t+10,r+10,b-10]
    mem=gdal.Translate('',raster,format='MEM',**opts)
    band=mem.GetRasterBand(1)
    z=band.ReadAsArray()
    z[~np.isfinite(z)]=-99999.
    band.WriteArray(z)
    band.SetNoDataValue(-99999.)
    step=.5 if args.fine else 2.5
    print('Contour interval',step,'m. DTM spacing',mem.GetGeoTransform()[1],
          'm. Vertical accuracy unverified. Interpolated contours are indicative only.',flush=True)
    # Original generator revision. Only the browser split changed.
    generator='4c40d9706f725bfd2a4e5368bf9b16a98b2554fa901debe2156b8d1281fed80f'
    key=fingerprint('contours1',generator,dtm['sha256'],s.base['vertical'],step,args.tile)
    name='derived/contours.gpkg'
    rec=s.put(name,key,lambda p:generate(p,mem,step,s.base['vertical']),'contour')
    db=ogr.Open(str(s.root/name))
    layer=db.GetLayer(0)
    counts={}
    for f in layer:
        kind,interval=classify(f['height'])
        if kind!=f['class'] or interval!=f['interval']:
            raise ValueError('Contour classification mismatch')
        counts[kind]=counts.get(kind,0)+1
    print(counts,flush=True)
    for tile in tiles:
        box=tile['bounds']
        s.put('derived/'+tile['tile']+'/contours.json',fingerprint(key,box,sha(Path(__file__))),
              lambda p:split(layer,p,box),'contour')
    s.prune({'contour'})
    print('peak bytes',Path('/sys/fs/cgroup/memory.peak').read_text())


if __name__=='__main__':
    main()
"""Offline MML adapter and tiled export."""
import argparse, hashlib, json, math, os, struct, sys, uuid
from contextlib import ExitStack
from assets import atomic, checked, fingerprint
from base_cache import BaseCache
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import numpy as np
import laspy
import rasterio as rio
from rasterio.windows import Window, bounds
from rasterio.transform import from_origin
from rasterio.enums import ColorInterp as C, Resampling
from rasterio.io import MemoryFile
from pyproj import CRS

VERSION = "0.2.1"
CLASSES = {1:"unclassified",2:"ground",3:"low",4:"medium",5:"high",6:"buildings"}

def now():
    return datetime.now(timezone.utc).isoformat()

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def event(stage, **info):
    print(json.dumps(dict(stage=stage, **info)), flush=True)

def save(path, data):
    atomic(path,lambda p:p.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8'))

def intersects(a,b):
    return all(a[i]<b[i+2] and b[i]<a[i+2] for i in (0,1))

def local(p,origin):
    e,n,h = np.asarray(p,dtype=float)-origin
    return np.array([e,h,-n])

def world(p,origin):
    x,y,z = p
    return np.array([x,-z,y])+origin

def inventory(root,dem):
    items=[]
    for p in sorted(root.rglob("*")):
        ext=p.suffix.lower()
        if ext not in (".las",".laz",".jp2",".tiff",".tif"):
            continue
        if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink():
            raise ValueError("Unsafe path")
        name=p.relative_to(root).as_posix()
        event("inspect",file=name)
        row=dict(file=name,id=name,sha256=digest(p),url=None,acquired=None)
        if ext in (".las",".laz"):
            with laspy.open(p) as f:
                h=f.header
                crs=h.parse_crs()
                row.update(kind="points",extent=[*h.mins[:2],*h.maxs[:2]],count=int(h.point_count),
                           z=[h.mins[2],h.maxs[2]],format=h.point_format.id)
        else:
            with rio.open(p) as r:
                crs=CRS.from_user_input(r.crs.to_string()) if r.crs else None
                if r.transform.b or r.transform.d or r.transform.a<=0 or r.transform.e>=0:
                    raise ValueError("North-up rasters required")
                row.update(extent=list(r.bounds),resolution=r.res)
                if name==dem:
                    if r.count!=1:
                        raise ValueError("Select single-band DTM")
                    row.update(kind="dtm")
                elif all(c in r.colorinterp for c in (C.red,C.green,C.blue)):
                    bands=[r.colorinterp.index(c)+1 for c in (C.red,C.green,C.blue)]
                    if any(r.dtypes[i-1]!="uint8" for i in bands):
                        raise ValueError("Expected uint8 RGB")
                    row.update(kind="rgb",bands=bands)
                else:
                    row.update(kind="unused")
        parts=crs.sub_crs_list or [crs] if crs else []
        if not parts or parts[0].to_epsg()!=3067:
            raise ValueError("Expected EPSG:3067 in "+name)
        vertical=next((c.to_string() for c in parts if c.is_vertical),None)
        row.update(horizontal="EPSG:3067",vertical=vertical)
        items.append(row)
    for r in items:
        if r["kind"]=="points":
            r["images"]=[a["file"] for a in items if a["kind"]=="rgb" and intersects(a["extent"],r["extent"])]
    return items

class Mosaic:
    """Lazy first-valid RGB mosaic. Pixel coordinates follow GDAL half-open cells."""
    def __init__(self,root,items,stack):
        self.images=[(stack.enter_context(rio.open(root/r["file"])),r["bands"])
                     for r in items if r["kind"]=="rgb"]

    @lru_cache(maxsize=48)
    def block(self,i,x,y):
        r,b=self.images[i]
        win=Window(x*1024,y*1024,1024,1024)
        return r.read(b,window=win),np.all(r.read_masks(b,window=win)>0,axis=0)

    def sample(self,x,y):
        colors=np.zeros((3,len(x)),np.uint8)
        valid=np.zeros(len(x),bool)
        for i,(r,_) in enumerate(self.images):
            t=r.transform
            col=np.floor((x-t.c)/t.a).astype(int)
            row=np.floor((y-t.f)/t.e).astype(int)
            idx=np.flatnonzero(~valid & (col>=0)&(row>=0)&(col<r.width)&(row<r.height))
            stride=(r.width+1023)//1024
            keys=row[idx]//1024*stride+col[idx]//1024
            for key in np.unique(keys):
                j=idx[keys==key]
                data,mask=self.block(i,int(key%stride),int(key//stride))
                a,b=row[j]%1024,col[j]%1024
                good=mask[a,b]
                colors[:,j[good]]=data[:,a[good],b[good]]
                valid[j[good]]=True
        return colors,valid

def glb(path,v,uv,tri,rgb):
    with MemoryFile() as f:
        with f.open(driver="PNG",width=rgb.shape[2],height=rgb.shape[1],count=4,dtype="uint8") as r:
            r.write(rgb)
        png=f.read()
    buf=bytearray()
    views=[]
    for raw in (v.tobytes(),uv.tobytes(),tri.tobytes(),png):
        views.append(dict(buffer=0,byteOffset=len(buf),byteLength=len(raw)))
        buf.extend(raw)
        buf.extend(bytes(-len(buf)%4))
    doc=dict(asset={"version":"2.0"},scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0)],
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,TEXCOORD_0=1),indices=2,material=0)])],
             buffers=[dict(byteLength=len(buf))],bufferViews=views,
             accessors=[dict(bufferView=0,componentType=5126,count=len(v),type="VEC3",
                             min=v.min(0).tolist(),max=v.max(0).tolist()),
                        dict(bufferView=1,componentType=5126,count=len(v),type="VEC2"),
                        dict(bufferView=2,componentType=5125,count=tri.size,type="SCALAR")],
             images=[dict(bufferView=3,mimeType="image/png")],textures=[dict(source=0,sampler=0)],
             samplers=[dict(wrapS=33071,wrapT=33071,minFilter=9729,magFilter=9729)],
             materials=[dict(alphaMode="MASK",doubleSided=True,extensions={"KHR_materials_unlit":{}},
                             pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=0))],
             extensionsUsed=["KHR_materials_unlit"])
    js=json.dumps(doc).encode()
    js+=b" "*(-len(js)%4)
    path.write_bytes(struct.pack("<4sIIII",b"glTF",2,28+len(js)+len(buf),len(js),0x4e4f534a)+js+
                     struct.pack("<I4s",len(buf),b"BIN\0")+buf)
def clouds(root,out,item,mosaic,area,chunk):
    writers={}
    counts={}
    missing=0
    with ExitStack() as stack:
        src=stack.enter_context(laspy.open(root/item["file"]))
        h=src.header.copy()
        fields=list(h.point_format.dimension_names)
        names=["sbn_red","sbn_green","sbn_blue"] if "red" in fields else ["red","green","blue"]
        if "red" not in fields:
            fmt={0:2,1:3,4:5,6:7,9:10}.get(h.point_format.id)
            if fmt is None:
                raise ValueError("Unsupported LAS format")
            pf=laspy.PointFormat(fmt)
            for dim in h.point_format.extra_dimensions:
                pf.add_extra_dimension(laspy.ExtraBytesParams(name=dim.name,type=dim.dtype,
                    description=dim.description,scales=dim.scales,offsets=dim.offsets))
            h.set_version_and_point_format(h.version,pf)
        else:
            for name in names:
                h.add_extra_dim(laspy.ExtraBytesParams(name=name,type="u2"))
        h.add_extra_dim(laspy.ExtraBytesParams(name="sbn_valid",type="u1"))
        for k,b in enumerate(src.chunk_iterator(chunk)):
            x,y=np.asarray(b.x),np.asarray(b.y)
            keep=(x>=area[0])&(x<area[2])&(y>=area[1])&(y<area[3])
            if not keep.any():
                continue
            rgb,ok=mosaic.sample(x[keep],y[keep])
            missing+=int((~ok).sum())
            p=laspy.ScaleAwarePointRecord.zeros(len(ok),header=h)
            p.copy_fields_from(b[keep])
            for name,c in zip(names,rgb):
                p[name]=c.astype("u2")*257
            p["sbn_valid"]=ok
            classes=np.asarray(p.classification)
            for code in np.unique(classes):
                code=int(code)
                if code not in writers:
                    path=out/(str(code)+"-"+CLASSES.get(code,"other")+".laz")
                    writers[code]=stack.enter_context(laspy.open(path,mode="w",header=h))
                part=p[classes==code]
                writers[code].write_points(part)
                counts[str(code)]=counts.get(str(code),0)+len(part)
            event("color",file=item["file"],read=min((k+1)*chunk,item["count"]),total=item["count"])
    return dict(counts=counts,missing_rgb=missing)

def heights(root,out,area,s,dem,chunk,ground,target):
    l,b,r,t=area
    shape=((t-b)//s+1,(r-l)//s+1)
    if math.prod(shape)>25000000:
        raise ValueError("Grid exceeds 25M nodes. Reduce AOI or increase spacing.")
    transform=from_origin(l-s/2,t+s/2,s,s)
    if dem:
        from rasterio.warp import reproject
        z=np.full(shape,np.nan,"f4")
        with rio.open(root/dem) as src:
            reproject(rio.band(src,1),z,dst_transform=transform,dst_crs="EPSG:3067",
                      dst_nodata=np.nan,resampling=Resampling.bilinear)
            z=z*src.scales[0]+src.offsets[0]
    else:
        sums=np.zeros(shape)
        count=np.zeros(shape,"u4")
        for p in sorted(ground):
            with laspy.open(p) as src:
                for a in src.chunk_iterator(chunk):
                    idx=(np.rint((t-np.asarray(a.y))/s).astype(int),
                         np.rint((np.asarray(a.x)-l)/s).astype(int))
                    np.add.at(sums,idx,np.asarray(a.z))
                    np.add.at(count,idx,1)
        z=np.full(shape,np.nan,"f4")
        np.divide(sums,count,out=z,where=count>0)
        # Fill only empty nodes with immediate measured neighbours.
        pad=np.pad(z,1,constant_values=np.nan)
        sums.fill(0)
        count.fill(0)
        for i in range(3):
            for j in range(3):
                a=pad[i:i+shape[0],j:j+shape[1]]
                good=np.isfinite(a)
                np.add(sums,a,out=sums,where=good)
                count+=good
        np.divide(sums,count,out=z,where=np.isnan(z)&(count>0))
    with rio.open(target,"w",driver="GTiff",dtype="float32",count=1,
                  height=shape[0],width=shape[1],transform=transform,crs="EPSG:3067",
                  nodata=np.nan,compress="deflate") as f:
        f.write(z,1)
        f.update_tags(AREA_OR_POINT="Point")
    return z

def mesh(path,box,z,origin,mosaic,pixels):
    l,b,r,t=box
    rows,cols=z.shape
    yy,xx=np.indices(z.shape)
    v=np.stack((l-origin[0]+xx*((r-l)//(cols-1)),z-origin[2],
                origin[1]-t+yy*((t-b)//(rows-1))),-1).reshape(-1,3).astype("<f4")
    a=np.arange(z.size).reshape(z.shape)[:-1,:-1].ravel()
    tri=(a[:,None]+[0,cols,1,1,cols,cols+1]).reshape(-1,3)
    finite=np.isfinite(v[:,1])
    tri=tri[finite[tri].all(1)].astype("<u4")
    info=dict(missing_nodes=int((~finite).sum()),triangles=len(tri))
    if not len(tri):
        return info
    v[~finite,1]=0
    # One texel gutter samples the same imagery on both sides of every edge.
    n=pixels+2
    uv=np.stack((xx/(cols-1),yy/(rows-1)),-1).reshape(-1,2)
    uv=((uv*pixels+1)/n).astype("<f4")
    tex=np.zeros((4,n,n),"u1")
    for start in range(0,n,64):
        y,x=np.mgrid[start:min(n,start+64),0:n]
        rgb,ok=mosaic.sample(l+(x.ravel()-.5)*(r-l)/pixels,t-(y.ravel()-.5)*(t-b)/pixels)
        tex[:3,start:start+len(y)]=rgb.reshape(3,-1,n)
        tex[3,start:start+len(y)]=ok.reshape(-1,n)*255
    info["missing_pixels"]=int((tex[3,1:-1,1:-1]==0).sum())
    glb(path,v,uv,tri,tex)
    return info

def run(root,out,opt):
    root,out=root.resolve(),out.resolve()
    if root.is_relative_to(out) or out.is_relative_to(root):
        raise ValueError('Overlapping source and destination')
    items=inventory(root,opt.dem)
    points=[r for r in items if r["kind"]=="points"]
    if not any(i["kind"]=="rgb" for i in items):
        raise ValueError("Missing RGB imagery")
    if not points or (opt.dem and not any(i["kind"]=="dtm" for i in items)):
        raise ValueError("Missing LiDAR or selected DTM")
    if len({r["sha256"] for r in points})!=len(points):
        raise ValueError("Duplicate LiDAR file content")
    refs={r["vertical"] for r in items if r["kind"] in ("dtm","points")}
    if refs-{None,"EPSG:3900"}:
        raise ValueError("Unsupported vertical reference: "+str(refs))
    extent=opt.aoi or [fn(r["extent"][i] for r in points)
                       for i,fn in enumerate((min,min,max,max))]
    size=opt.tile
    area=[int(fn(x/size))*size for fn,x in zip((math.floor,math.floor,math.ceil,math.ceil),extent)]
    l,b,r,t=area
    if r<=l or t<=b or not any(intersects(area,i["extent"]) for i in points):
        raise ValueError("Empty AOI")
    origin=[(l+r)/2,(b+t)/2,0]
    settings=dict(version=VERSION,inputs=items,area=area,tile=size,step=opt.step,
                  pixels=opt.pixels,dem=opt.dem,software=digest(Path(__file__)),
                  image=os.getenv("SBN_IMAGE","unknown"))
    state=checked(out,"project.json")
    if state.exists():
        project=json.loads(state.read_text())
        if project["settings"]!=json.loads(json.dumps(settings)) and not getattr(opt,'update',False):
            raise ValueError("Settings changed. Pass --update for in-place regeneration.")
        origin=project["origin"]
    else:
        if out.exists() and any(out.iterdir()):
            raise ValueError("Use an empty destination")
        out.mkdir(exist_ok=True,parents=True)
        project=dict(id=str(uuid.uuid4()),origin=origin,settings=settings,created=now())
        save(state,project)
    if opt.inspect:
        event("inventory",**project)
        return
    estimate=sum(p['count'] for p in points)*40+((r-l)//size)*((t-b)//size)*(opt.pixels**2*5+64*(size//opt.step+1)**2)
    if (r-l)//opt.step*((t-b)//opt.step)>25000000:
        raise ValueError('Reduce AOI or grid resolution')
    event('storage',estimated_bytes=estimate)
    cache=BaseCache(out,project,estimate)
    previous=cache.state.get('legacy',{})
    compatible=all(previous.get(k)==json.loads(json.dumps(settings[k])) for k in ('inputs','area','tile','step','dem','pixels'))
    grid=fingerprint('grid1',area,opt.step,opt.dem,
                     [i['sha256'] for i in items if i['kind']==('dtm' if opt.dem else 'points')])
    photos=[i for i in items if i['kind']=='rgb']
    layers=[]
    quality=dict(clouds={},tiles={},vertical_unknown=None in refs,
                 overlaps=[[x["id"],y["id"]] for j,x in enumerate(points)
                           for y in points[:j] if intersects(x["extent"],y["extent"])],
                 duplicates="retain separate source observations")
    with ExitStack() as stack:
        mosaic=Mosaic(root,items,stack)
        for i,item in enumerate(points):
            if not intersects(area,item["extent"]):
                continue
            key=f"clouds/{i}"
            stamp=fingerprint('cloud1',item,area,[a for a in photos if a['file'] in item['images']])
            data=cache.batch(key,stamp,lambda p: clouds(root,p,item,mosaic,area,opt.chunk),compatible)
            quality["clouds"][item["id"]]=data
            for name,h in data["hashes"].items():
                layers.append(dict(id=key+"/"+name,type="points",geometry="PointCloud",format="LAZ",
                    file=key+"/"+name,sha256=h,source=item["id"],classification=int(name.split("-")[0]),
                    classification_origin="source",bounds=item["extent"]))
        event("dtm")
        ground=[out/x['file'] for x in layers if x['classification']==2]
        if not cache.reuse('dtm.tif',grid,compatible):
            cache.put('dtm.tif',grid,lambda target:heights(root,out,area,opt.step,opt.dem,opt.chunk,ground,target),'base')
        with rio.open(out/'dtm.tif') as elevation:
            z=elevation.read(1)
        layers.append(dict(id="dtm",file="dtm.tif",geometry="grid",type="dtm",format="GeoTIFF",
                           sha256=digest(out/"dtm.tif"),bounds=area))
        k=size//opt.step
        for x in range(l,r,size):
            for y in range(b,t,size):
                box=[x,y,x+size,y+size]
                j,i=(x-l)//opt.step,(t-y-size)//opt.step
                key=f"tiles/{x}_{y}"
                part=z[i:i+k+1,j:j+k+1]
                stamp=fingerprint('mesh1',box,origin,opt.pixels,hashlib.sha256(part.tobytes()).hexdigest(),photos)
                data=cache.batch(key,stamp,lambda p:mesh(p/'terrain.glb',box,part,origin,mosaic,opt.pixels),compatible)
                quality["tiles"][key]=data
                if data["triangles"]:
                    layers.append(dict(id=key,tile=key,bounds=box,type="terrain",format="GLB",
                                  geometry="mesh",file=key+"/terrain.glb",sha256=data["hashes"]["terrain.glb"]))
    manifest=dict(schema="sbnorth.spatial",version="0.1.0",id=project["id"],provider="MML",
        source="local",inputs=items,license=None,attribution=None,extent=area,origin=origin,
        horizontal="EPSG:3067",vertical=None if None in refs else "EPSG:3900",target_vertical="EPSG:3900",
        transform="ENU metres; GLB=(E-E0,H-H0,N0-N); no datum transformation",
        history=[dict(time=now(),software="sbnorth-terrain-importer",version=VERSION,
                      image=settings["image"],settings="project.json")],quality=quality,layers=layers)
    stamp=fingerprint('manifest1',settings,quality,layers)
    dest=out/'manifest.json'
    if dest.exists():
        prior=json.loads(dest.read_bytes())
        for field in ('license','attribution','objects','extensions','external_ids','provenance','revision'):
            if field in prior:
                manifest[field]=prior[field]
    cache.put('manifest.json',stamp,lambda p:save(p,manifest),'base')
    if any(project['settings'].get(k)!=v for k,v in json.loads(json.dumps(settings)).items()):
        project['settings'].update(settings)
        save(state,project)
    cache.state.pop('legacy',None)
    cache.prune({'base'})
    cache.save()
    if (out/'generated.json').is_file():
        from assets import Store
        s=Store(out)
        if 'reference.json' in s.files and (out/'reference.json').exists():
            doc=json.loads((out/'reference.json').read_bytes())
            if (doc['extent']!=area or any(not any(l['file']==x['file'] and l['sha256']==x['sha256']
                    for l in layers) for x in doc['layers']) or doc.get('quality',{}).get('step')!=opt.step):
                s.prune({'reference'})
                event('refresh_required')
    peak=Path("/sys/fs/cgroup/memory.peak")
    event("complete",layers=len(layers),peak_bytes=int(peak.read_text()) if peak.is_file() else None)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--aoi",type=int,nargs=4)
    p.add_argument("--tile",type=int,default=1500)
    p.add_argument("--step",type=int,default=5)
    p.add_argument("--pixels",type=int,default=1500)
    p.add_argument("--chunk",type=int,default=250000)
    p.add_argument("--dem")
    p.add_argument("--update",action="store_true")
    p.add_argument("--inspect",action="store_true")
    args=p.parse_args()
    if not (0<args.chunk<=1000000 and 0<args.pixels<=4096 and 0<args.step<=args.tile
            and args.tile%args.step==0 and args.tile//args.step<=1024):
        p.error("Invalid chunk, texture size or tile grid")
    with rio.Env(GDAL_PAM_ENABLED="NO",GDAL_CACHEMAX=256*1024**2,GDAL_NUM_THREADS="2"):
        run(Path("/input"),Path("/output"),args)
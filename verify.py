"""Independent project checks. Run with the host GIS Python."""
from pathlib import Path
import json, struct, sys
import numpy as np
import jsonschema
import laspy
import rasterio as rio
from terrain import digest, world

def validate(root, source=None):
    m=json.loads((root/"manifest.json").read_text())
    schema=json.loads(Path(__file__).with_name("schema.json").read_text())
    jsonschema.Draft202012Validator(schema,format_checker=jsonschema.FormatChecker()).validate(m)
    edges={}
    with rio.open(root/"dtm.tif") as dtm:
        elevation=dtm.read(1)
        step=dtm.res[0]
    print("Missing grid nodes:",int(np.isnan(elevation).sum()))
    checked=points=0
    by_source={}
    for layer in m["layers"]:
        p=root/layer["file"]
        assert p.resolve().is_relative_to(root.resolve()) and digest(p)==layer["sha256"]
        if layer["format"]=="LAZ":
            by_source.setdefault(layer["source"],[]).append(layer)
            with laspy.open(p) as f:
                points+=f.header.point_count
                for a in f.chunk_iterator(200000):
                    assert (np.asarray(a.classification)==layer["classification"]).all()
            continue
        if layer["format"]!="GLB":
            continue
        data=p.read_bytes()
        magic,version,size,n=struct.unpack_from("<4sIII",data)
        assert magic==b"glTF" and version==2 and size==len(data)
        doc=json.loads(data[20:20+n])
        pos=np.frombuffer(data,"<f4",doc["accessors"][0]["count"]*3,28+n).reshape(-1,3)
        idx=np.frombuffer(data,"<u4",doc["accessors"][2]["count"],28+n+doc["bufferViews"][2]["byteOffset"])
        assert idx.max()<len(pos)
        l,b,r,t=layer["bounds"]
        v=pos[np.unique(idx)].astype(float)
        e=v[:,0]+m["origin"][0]
        north=m["origin"][1]-v[:,2]
        assert e.min()>=l and e.max()<=r and north.min()>=b and north.max()<=t
        col=np.rint((e-m["extent"][0])/step).astype(int)
        row=np.rint((m["extent"][3]-north)/step).astype(int)
        assert np.allclose(v[:,1]+m["origin"][2],elevation[row,col],atol=1e-4,rtol=0)
        boundary=(e==l)|(e==r)|(north==b)|(north==t)
        for x,y,z in zip(e[boundary],north[boundary],v[boundary,1]):
            if x in (l,r) or y in (b,t):
                if (x,y) in edges:
                    assert edges[x,y]==z
                    checked+=1
                edges[x,y]=z
    if source:
        for i in m["inputs"]:
            assert digest(source/i["file"])==i["sha256"]
        l,b,r,t=m["extent"]
        assert set(by_source)=={i["id"] for i in m["inputs"] if i.get("kind")=="points"
                                and i["extent"][0]<r and i["extent"][2]>l and i["extent"][1]<t and i["extent"][3]>b}
        for name,layers in by_source.items():
            from contextlib import ExitStack
            with ExitStack() as stack:
                readers={a["classification"]:stack.enter_context(laspy.open(root/a["file"])) for a in layers}
                src=stack.enter_context(laspy.open(source/name))
                for a in src.chunk_iterator(250000):
                    keep=(a.x>=l)&(a.x<r)&(a.y>=b)&(a.y<t)
                    for c in np.unique(np.asarray(a.classification)[keep]):
                        part=a[keep&(np.asarray(a.classification)==c)]
                        result=readers[c].read_points(len(part))
                        for dim in ("X","Y","Z","intensity","classification","return_number"):
                            assert np.array_equal(part[dim],result[dim]),(name,dim)
                assert all(len(f.read_points(1))==0 for f in readers.values())
    print(dict(points=points,shared_vertices=checked,layers=len(m["layers"])))

if __name__=="__main__":
    validate(*map(Path,sys.argv[1:]))
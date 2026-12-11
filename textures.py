"""Check both overlapping texel rows/columns on every adjacent GLB pair."""
from pathlib import Path
import json
import struct
import sys
import warnings
import numpy as np
from rasterio.io import MemoryFile
from rasterio.errors import NotGeoreferencedWarning

def check(root):
    m=json.loads((root/"manifest.json").read_text())
    strips={}
    pairs=0
    for layer in m["layers"]:
        if layer["format"]!="GLB":
            continue
        data=(root/layer["file"]).read_bytes()
        n=struct.unpack_from("<I",data,12)[0]
        doc=json.loads(data[20:20+n])
        view=doc["bufferViews"][doc["images"][0]["bufferView"]]
        start=28+n+view["byteOffset"]
        with MemoryFile(data[start:start+view["byteLength"]]) as f, f.open() as image:
            a=image.read()
        l,b,r,t=layer["bounds"]
        for key,strip in [((l,b,l,t),a[:,:,:2]),((r,b,r,t),a[:,:,-2:]),
                          ((l,t,r,t),a[:,:2,:]),((l,b,r,b),a[:,-2:,:])]:
            if key in strips:
                np.testing.assert_array_equal(strips.pop(key),strip,err_msg=str(key))
                pairs+=1
            else:
                strips[key]=strip.copy()
    print("Matching texture borders:",pairs)
    return pairs

if __name__=="__main__":
    warnings.simplefilter("ignore",NotGeoreferencedWarning)
    check(Path(sys.argv[1]))
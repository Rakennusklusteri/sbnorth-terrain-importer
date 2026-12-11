import json
import unittest
from argparse import Namespace
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
import rasterio as rio
from rasterio.transform import from_origin
from pyproj import CRS
import laspy
import jsonschema
from terrain import inventory, run, world, local, digest
from verify import validate

class Workflow(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"input"
        self.root.mkdir()
        self.out=self.root.parent/"result"
        self.args=Namespace(aoi=None,step=1,tile=4,pixels=4,dem=None,chunk=3,inspect=False)
        for k in (0,4):
            path=self.root/str(k)
            path.mkdir()
            with rio.open(path/"img.tif","w",driver="GTiff",width=4,height=4,
                          count=3,dtype="uint8",crs="EPSG:3067",nodata=0,
                          transform=from_origin(k,4,1,1)) as f:
                rgb=np.full((3,4,4),20+k,"u1")
                rgb[:,0,0]=0
                f.write(rgb)
            h=laspy.LasHeader(point_format=1,version="1.2")
            h.add_crs(CRS(3067))
            a=laspy.LasData(h)
            y,x=np.indices((4,4))
            a.x=x.ravel()+k+.25
            a.y=3.75-y.ravel()
            a.z=np.arange(16)+k
            a.intensity=np.arange(16)+100
            a.classification=np.array([2]*14+[5,6])
            a.write(path/"source.laz")

    def process(self):
        run(self.root,self.out,self.args)
        return json.loads((self.out/"manifest.json").read_text())

    def test_roundtrip(self):
        o=[305000.,6670000.,0.]
        p=[305001.25,6670002.5,23.]
        np.testing.assert_equal(local(p,o),[1.25,23,-2.5])
        np.testing.assert_equal(world(local(p,o),o),p)

    def test_workflow(self):
        m=self.process()
        from textures import check
        self.assertEqual(check(self.out),1)
        self.assertEqual(len(m["quality"]["tiles"]),2)
        self.assertIsNone(m["vertical"])
        validate(self.out,self.root)
        for k in (0,1):
            a=laspy.read(self.out/f"clouds/{k}/2-ground.laz")
            self.assertEqual(a.sbn_valid[0],0)
            self.assertEqual(a.red[1],(20+k*4)*257)
            self.assertEqual(a.intensity[1],101)
        self.assertEqual(self.process()["layers"],m["layers"])
        self.out=self.out.parent/"fresh"
        fresh=self.process()
        self.assertEqual(m["origin"],fresh["origin"])
        self.assertEqual(m["layers"],fresh["layers"])

    def test_partial_coverage_and_corruption(self):
        (self.root/"4/img.tif").unlink()
        m=self.process()
        self.assertEqual(m["quality"]["clouds"]["4/source.laz"]["missing_rgb"],16)
        with (self.out/"clouds/1/2-ground.laz").open("ab") as f:
            f.write(b"corruption")
        with self.assertRaisesRegex(ValueError,"Protected"):
            self.process()

    def test_overlap_priority(self):
        import shutil
        shutil.copy(self.root/"0/img.tif",self.root/"later.tif")
        with rio.open(self.root/"later.tif","r+") as image:
            image.write(np.full((3,4,4),88,"u1"))
        self.process()
        a=laspy.read(self.out/"clouds/0/2-ground.laz")
        self.assertEqual(a.red[0],88*257)
        self.assertEqual(a.red[1],20*257)

    def test_wrong_crs(self):
        with rio.open(self.root/"4/img.tif","r+") as f:
            f.crs="EPSG:4326"
        with self.assertRaises(ValueError):
            inventory(self.root,None)

    def test_dependency_changes(self):
        first=self.process()
        mine=self.out/'clouds/0/imported.laz'
        mine.write_bytes(b'owner')
        self.args.update=True
        dtm=self.out/'dtm.tif'
        stamp=dtm.stat().st_mtime_ns
        with rio.open(self.root/'4/img.tif','r+') as f:
            f.write(np.full((3,4,4),33,'u1'))
        self.process()
        self.assertEqual(stamp,dtm.stat().st_mtime_ns)
        cloud=self.out/'clouds/0/2-ground.laz'
        stamp=cloud.stat().st_mtime_ns
        self.args.step=2
        self.assertEqual(first['origin'],self.process()['origin'])
        self.assertEqual(stamp,cloud.stat().st_mtime_ns)
        self.args.aoi=[4,0,8,4]
        self.assertEqual(first['origin'],self.process()['origin'])
        self.assertFalse(cloud.exists())
        self.assertEqual(mine.read_bytes(),b'owner')

    def test_change_and_duplicate(self):
        self.process()
        self.args.step=2
        with self.assertRaises(ValueError):
            self.process()
        (self.root/"copy.laz").write_bytes((self.root/"4/source.laz").read_bytes())
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            self.process()

    def test_external_dtm(self):
        with rio.open(self.root/"dem.tif","w",driver="GTiff",width=10,height=6,
                      count=1,dtype="float32",crs="EPSG:3067",
                      transform=from_origin(-1,5,1,1)) as f:
            f.write(np.full((6,10),17,"f4"),1)
        self.args.dem="dem.tif"
        self.process()
        with rio.open(self.out/"dtm.tif") as f:
            self.assertTrue((f.read(1)==17).all())

    def test_future_contract(self):
        schema=json.loads(Path("schema.json").read_text())
        m=self.process()
        m.update(provider="synthetic",inputs=[dict(id="fixture",acquired=None)],
                 layers=[dict(id="footprint",type="building",geometry="Polygon",format="GPKG",
                              file="example.gpkg",sha256="0"*64),
                         dict(id="model",type="building",geometry="solid",format="IFC",
                              file="example.ifc",sha256="1"*64)])
        m["objects"]=[dict(id="local-1",revision="2",external_ids={"ryhti:prt":"TEST-ONLY","ifc:guid":"FIXTURE"},
                      representations=["model","footprint"],relationships=[dict(predicate="local:partOf",target="site")],
                      attributes={"label":dict(value="Test",provenance=[dict(source="owner",authority="proposed")])})]
        jsonschema.validate(m,schema)
        m["objects"][0]["external_ids"]={"unqualified":"invalid"}
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(m,schema)

if __name__=="__main__":
    unittest.main()
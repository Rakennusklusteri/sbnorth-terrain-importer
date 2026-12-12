import json
import unittest
import tempfile
from pathlib import Path
from assets import Store, fingerprint

class Lifecycle(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        for name in ('manifest','project'):
            (self.root/(name+'.json')).write_text(json.dumps(dict(id='sample',origin=[1,2,3],horizontal='EPSG:3067')))
        self.store=Store(self.root)

    def test_protect(self):
        p=self.root/'derived'
        p.mkdir()
        (p/'mine').write_text('private')
        for path in ('derived/mine','derived/../project.json','manifest.json','derived//evil'):
            with self.assertRaises(ValueError):
                self.store.put(path,'v',lambda f:f.write_bytes(b''),'t')
        self.assertEqual((p/'mine').read_text(),'private')

    def test_replace(self):
        name='derived/test'
        for i in (0,0,1):
            self.store.put(name,fingerprint(i),lambda p:p.write_text(str(i)),'t')
        self.assertEqual(self.store.report['generated'],2)
        with self.assertRaises(ZeroDivisionError):
            self.store.put(name,'bad',lambda p:1/0,'t')
        self.assertEqual((self.root/name).read_text(),'1')
        self.assertEqual(len(list((self.root/'derived').iterdir())),1)
        Store(self.root).prune({'t'})
        self.assertFalse((self.root/name).exists())

    def test_progressive_export(self):
        from export_static import export
        def put(name):
            return self.store.put(name,'key',lambda p:p.write_bytes(b'asset'),'vegetation')
        viewer=self.root/'viewer'
        (viewer/'lib').mkdir(parents=True)
        for file in ('index.html','lib/babylon.js','lib/babylonjs.loaders.min.js'):
            (viewer/file).write_bytes(b'test')
        tile=dict(tile='tiles/0_0',id='a',type='terrain',geometry='mesh',format='GLB',bounds=[0,0,250,250])
        from assets import sha
        glb=self.root/'tiles/0_0/terrain.glb'
        glb.parent.mkdir(parents=True)
        glb.write_bytes(b'mesh')
        tile.update(file='tiles/0_0/terrain.glb',sha256=sha(glb))
        cells=[dict(code=k,blocks=[put(f'derived/vegetation/tiles/0_0/{k}.bin')]) for k in (3,5)]
        tile['forest']=dict(schema='sbnorth.forest/1',origin=[1,2,3],bounds=tile['bounds'],
                            record=14,levels=[5,20,50,100],tile=tile['tile'],cells=cells)
        doc=dict.fromkeys('schema version horizontal vertical origin grid pixels transform license attribution'.split())
        doc['layers']=[tile]
        self.store.put('reference.json','key',lambda p:p.write_text(json.dumps(doc)),'reference')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'public'
            export(self.root,viewer,out,[tile['tile']],[],['5'],False)
            self.assertEqual([p.name for p in out.rglob('*.bin')],['5.bin'])
            self.assertEqual(len(json.loads((out/'datasets/reference.json').read_bytes())['layers'][0]['forest']['cells']),1)

    def test_capacity(self):
        with self.assertRaises(OSError):
            Store(self.root,2**64)

    def test_derivatives(self):
        import numpy as np
        from reference import gradient
        z=np.arange(100,dtype=float).reshape(10,10)
        z[5,5]=np.nan
        rasters=gradient(z,5,315,45,True,(0,100))
        for rgba in rasters.values():
            self.assertEqual(rgba[3,5,5],0)
            self.assertEqual(rgba[3,2,2],255)
        self.assertTrue((rasters['slope'][:,2,2]==rasters['slope'][:,2,3]).all())

    def test_hierarchy(self):
        from contours import classify
        for z,kind in [(0,'index'),(25,'index'),(125,'index'),(105,'standard'),
                       (107.5,'auxiliary'),(108,'fine'),(108.5,'fine'),(110,'standard')]:
            for sign in (-1,1):
                self.assertEqual(classify(sign*z)[0],kind)
        with self.assertRaises(ValueError):
            classify(2.51)
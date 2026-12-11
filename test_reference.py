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

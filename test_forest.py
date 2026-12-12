import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from progressive import pieces, POINT
from contours import split


class Forest(unittest.TestCase):
    def test_prefixes(self):
        xyz=np.repeat([[0,0,1],[0,0,6],[4,0,4],[0,4,0]],5,axis=0)
        def run():
            return list(pieces(xyz,np.zeros((20,3)),np.arange(20),5))
        blocks=run()
        self.assertEqual(POINT.itemsize,14)
        self.assertEqual([(k,len(v)) for k,v in blocks],[(5,1),(20,3),(50,6),(100,10)])
        full=np.concatenate([v for _,v in blocks])
        self.assertEqual(sorted(full['ordinal']),list(range(20)))
        self.assertEqual(len(set(full['z'][:4])),4)
        self.assertEqual(full.tobytes(),b''.join(v.tobytes() for _,v in run()))

    def test_rounding_at_boundary(self):
        class Feature(dict):
            def GetGeometryRef(self):return self
            def GetPointCount(self):return 3
            def GetPoint(self,i):return [(11,4),(10.0002,5),(11,6)][i]
        class Layer(list):
            def SetSpatialFilterRect(self,*bounds):self.bounds=bounds
        layer=Layer([Feature(height=9,class_='fine')])
        layer[0]['class']='fine'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'strip.json'
            for start in [0,10]:
                split(layer,path,[start,0,start+10,10])
                self.assertIn([10-start,5],json.loads(path.read_bytes())[0][-1])

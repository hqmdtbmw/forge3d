"""Geometry-only synthetic checks, not visual proof."""
import unittest
import numpy as np
from forge.world_camera import TerrainEvidence

class FlatBank:
    def __init__(self):
        self.h=np.zeros((64,64),np.float32)
        self.wet=np.zeros((64,64),np.uint8)
        self.wet[30:34,10:54]=1
        self.h[self.wet.astype(bool)]=-.5
        self.cover=np.zeros_like(self.h)
    def array(self,node,name):
        return {"height":self.h,"water":self.wet,"forest":self.cover,
                "water_vertices":np.array([[-300,0,0],[300,0,0]])}[name]
    def attributes(self,node):
        return {"width_m":1000,"height_m":1000}

class CameraTests(unittest.TestCase):
    def test_proposals_and_projection_are_deterministic(self):
        e=TerrainEvidence(FlatBank())
        a=e.candidates(3,19)
        self.assertEqual(a,e.candidates(3,19))
        self.assertTrue(a)
        c=e.project(a[0],0,0,32,18)
        self.assertEqual(c.shape,(18,32))
        score,metrics=e.score(c)
        self.assertTrue(np.isfinite(score))
        self.assertAlmostEqual(sum(metrics[k] for k in
            ("water","forest","rock","open","outside_or_sky")),1)

if __name__ == "__main__": unittest.main()

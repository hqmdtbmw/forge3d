import unittest
import numpy as np
from forge.world_detail import cell_rng, near_water, camera_clearance
from forge.world_closure import _relative

class DetailTests(unittest.TestCase):
    def test_cell_seed_is_stable_and_spatial(self):
        a=cell_rng(1,"trees",3,-2).random(10)
        np.testing.assert_array_equal(a,cell_rng(1,"trees",3,-2).random(10))
        self.assertFalse(np.array_equal(a,cell_rng(1,"trees",4,-2).random(10)))

    def test_bank_does_not_wrap(self):
        wet=np.zeros((9,9),bool);wet[0,0]=True
        out=near_water(wet,2)
        self.assertTrue(out[0,2] and out[2,0])
        self.assertFalse(out[-1,0] or out[0,-1] or out[2,2])

    def test_gltf_closure_rejects_external_and_traversal(self):
        self.assertEqual(_relative("model","textures/a.png"),"model/textures/a.png")
        self.assertIsNone(_relative("model","data:image/png;base64,AAAA"))
        for uri in ("../other.png","https://example.com/x","%2e%2e/x","/root/x"):
            with self.assertRaises(ValueError):_relative("model",uri)

    def test_camera_clearing_does_not_remove_ground_cover(self):
        d=np.array([0.,2.,11.,12.,25.])
        np.testing.assert_array_equal(camera_clearance("trees",d,12),[False,False,False,True,True])
        np.testing.assert_array_equal(camera_clearance("grass",d,12),[False,True,True,True,True])

if __name__=="__main__":unittest.main()

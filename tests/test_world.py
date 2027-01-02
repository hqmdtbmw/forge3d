import unittest

from forge.world import distill, fixture


class WorldTest(unittest.TestCase):
    def test_exact_reconstruction(self):
        lines = list(fixture(16))
        world = distill(lines)
        rows = [world["palette"][i] for i in world["row_ids"]]
        self.assertEqual(len(rows), 16)
        for z, row in enumerate(rows):
            for x, tile in enumerate(row):
                border = min(x, z, 15-x, 15-z) == 0
                wall = (x == 5 and z >= 3) or (x == 10 and z < 13)
                self.assertEqual(tile == "#", border or wall)
        self.assertEqual(world["start"], (1, 1))
        self.assertNotEqual(world["start"], world["goal"])

    def test_lossy_imports_rejected(self):
        raw = list(fixture(12))
        for change in (["usemtl gold"], ["vt 1 0"], ["v 0.01 0 0"], ["f 1 2 3"]):
            with self.assertRaises(ValueError):
                distill(raw + change)
        for bad in (raw[:-1], raw + raw[8:14], raw[:8] + raw[14:],
                    raw[:8] + ["f 3 4 2 1"] + raw[9:]):
            with self.assertRaises(ValueError):
                distill(bad)

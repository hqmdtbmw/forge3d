import json
from pathlib import Path
import unittest

from forge.product import preview


def recipe(node):
    return json.dumps({"version": 1, "solid": node})


BALL = dict(op="sphere", center=[13, -1, 2], radius=1)
PART = (Path(__file__).resolve().parents[1] / "examples/drilled.crr.json").read_text()


class ProductGate(unittest.TestCase):
    def test_bore_repair_and_independent_pixel_oracle(self):
        shot = preview(PART, size=80)
        self.assertIn("bore hidden", shot.history[0][1])
        self.assertTrue(shot.passed, shot.defects)
        self.assertEqual(shot.axis, 1)
        header, pixels = shot.ppm.split(b"255\n", 1)
        self.assertEqual(header, b"P6\n80 80\n")
        self.assertEqual(len(pixels), 80 * 80 * 3)
        # Independent 2D drawing of the 80 x 60 mm plate with a 20 mm bore.
        for row in range(80):
            for col in range(80):
                x, z = [(p - 39.5) / .78 for p in (col, row)]
                metal = abs(x) < 40 and abs(z) < 30 and x*x + z*z > 100
                self.assertEqual(pixels[3*(80*row+col)] != 245, metal, (row, col))

    def test_placement_and_repeatability(self):
        r = recipe(BALL)
        shot = preview(r, r)
        self.assertTrue(shot.passed, shot.defects)
        a, b = shot.offsets
        self.assertGreater(b[0] - a[0], 2)
        self.assertEqual(a[1], 2)
        self.assertEqual(shot.ppm, preview(r, r).ppm)

    def test_fail_closed(self):
        empty = recipe(dict(op="difference", left=BALL, right=BALL))
        self.assertFalse(preview(empty).passed)
        self.assertIn("cost", preview(PART, budget=1e-12).defects)
        tiny = recipe(dict(BALL, radius=.0001))
        self.assertFalse(preview(recipe(BALL), tiny).passed)

    def test_scale(self):
        for radius in (.0001, 1000):
            self.assertTrue(preview(recipe(dict(BALL, radius=radius)), size=48).passed)

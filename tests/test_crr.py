import json
from pathlib import Path
import unittest

from forge.crr import compile_recipe

ZERO = (0, 0, 0)
X = (1, 0, 0)
Y = (0, 1, 0)
BALL = dict(op="sphere", center=ZERO, radius=1)
BOX = dict(op="box", center=ZERO, size=(2, 2, 2))
TUBE = dict(op="cylinder", center=ZERO, radius=1, height=2)


def solid(node):
    return compile_recipe(json.dumps(dict(version=1, solid=node)))


class TestRecipe(unittest.TestCase):
    def test_drilled_part(self):
        path = Path(__file__).resolve().parents[1] / "examples/drilled.crr.json"
        part = compile_recipe(path.read_text())
        self.assertIsNone(part.hit((0, 1, 0), (0, -1, 0)))
        self.assertAlmostEqual(part.hit((.02, 1, 0), (0, -1, 0)).t, .99)
        walls = part.boundaries(ZERO, X)
        self.assertEqual([b.t for b in walls], [-.04, -.01, .01, .04])
        self.assertEqual([b.normal[0] for b in walls], [-1, 1, -1, 1])

    def test_inside_exit_and_parallel_miss(self):
        for shape in (BOX, BALL, TUBE):
            with self.subTest(shape=shape):
                obj = solid(shape)
                self.assertEqual(obj.hit(ZERO, (0, 2, 0)).t, .5)
                self.assertEqual(obj.hit(ZERO, Y).normal, Y)
                self.assertIsNone(obj.hit((2, 0, 0), Y))
                self.assertIsNone(obj.hit(X, X))
                with self.assertRaises(ValueError):
                    obj.hit(ZERO, ZERO)

    def test_oblique_cylinder_cap_and_side(self):
        a, b = solid(TUBE).boundaries((0, -2, 0), (.4, 1, 0))
        self.assertEqual((a.t, b.t), (1, 2.5))
        self.assertEqual((a.normal, b.normal), ((0, -1, 0), X))

    def test_sphere_tangent_and_translation(self):
        ball = solid(dict(BALL, center=(4, 0, 0)))
        self.assertIsNone(ball.hit(Y, X))
        self.assertEqual(ball.hit(ZERO, X).t, 3)

    def test_shared_faces_and_coincident_cuts(self):
        adjacent = dict(BOX, center=(2, 0, 0))
        pair = solid(dict(op="union", left=BOX, right=adjacent))
        self.assertEqual([b.t for b in pair.boundaries(ZERO, X)], [-1, 3])
        empty = solid(dict(op="difference", left=BOX, right=BOX))
        self.assertIsNone(empty.hit(ZERO, X))

    def test_nested_intersection(self):
        shell = dict(op="difference", left=BOX, right=dict(BALL, radius=.5))
        half = solid(dict(op="intersection", left=shell, right=dict(BOX, center=X)))
        self.assertEqual([b.t for b in half.boundaries(ZERO, X)], [.5, 1])

    def test_invalid_input(self):
        for node in (dict(BALL, radius=v) for v in (True, 0, -1, float("inf"), float("nan"))):
            with self.assertRaises(ValueError):
                solid(node)
        for node in (dict(BOX, size=[1]), dict(TUBE, height=0), dict(BALL, typo=2),
                     dict(op="union", left=BOX), dict(op="mesh")):
            with self.assertRaises(ValueError):
                solid(node)
        for version in ("true", "2", '1,"version":1'):
            with self.assertRaises(ValueError):
                compile_recipe('{"version":' + version + ',"solid":' + json.dumps(BALL) + '}')

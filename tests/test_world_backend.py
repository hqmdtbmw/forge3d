"""Contract tests: the fake backend does not certify rendering quality."""
import tempfile
from pathlib import Path
import unittest

from forge.world_backend import WorldView, UnsupportedFeatures, compile_for_backend
from forge.world_graph import pack_world, load_graph
from test_world_graph import fixture


class BackendTests(unittest.TestCase):
    def test_unsupported_is_rejected_before_backend_called(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            graph=pack_world(fixture(root),root/"graph")
            class Backend:
                called=False
                def capabilities(self): return ["camera"]
                def compile(self,world,options): self.called=True
            b=Backend()
            with self.assertRaises(UnsupportedFeatures) as e:
                compile_for_backend(graph,b)
            self.assertFalse(b.called)
            self.assertIn("heightfield",e.exception.manifest["unsupported_features"])

    def test_read_only_typed_handoff(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            graph=pack_world(fixture(root),root/"graph")
            class Backend:
                def capabilities(self): return load_graph(graph)["native_requirements"]
                def transformations(self,world,options): return []
                def compile(self,world,options):
                    a=world.array("world/terrain","height")
                    self.readonly=not a.flags.writeable
                    return (world.root,a.shape,options)
            b=Backend()
            result, manifest=compile_for_backend(graph,b,{"resolution":[1920,1080]})
            self.assertTrue(b.readonly and manifest["supported"])
            self.assertEqual(result[1],(4,4))

    def test_unverified_quality_loss_is_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            graph=pack_world(fixture(root),root/"graph")
            class Backend:
                called=False
                def capabilities(self): return load_graph(graph)["native_requirements"]
                def transformations(self,world,options):
                    return [{"feature":"water","kind":"loss","detail":"flat substitute"}]
                def compile(self,world,options): self.called=True
            b=Backend()
            with self.assertRaises(UnsupportedFeatures):
                compile_for_backend(graph,b)
            self.assertFalse(b.called)

if __name__ == "__main__": unittest.main()

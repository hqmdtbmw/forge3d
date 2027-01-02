"""Small synthetic fixtures test protocol integrity, not visual realism."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np

from forge.world_assets import MANIFEST, file_hash
from forge.world_graph import (pack_world, load_graph, edit_tree_scale,
                               verify_tree_edit, target_manifest, digest,
                               edit_attributes, verify_attribute_edit)


def fixture(root):
    p = Path(root) / "source"
    p.mkdir()
    h = np.arange(16, dtype=np.float32).reshape(4, 4)
    instances = np.array([[0,0,2,0,1,0,1], [3,3,4,0,1,0,5]], dtype=np.float32)
    np.savez_compressed(p / "world.npz", height=h, original_height=h.copy(),
                        forest=h/16, water=np.zeros((4,4),np.uint8),
                        water_vertices=np.zeros((3,3),np.float32),
                        water_faces=np.array([[0,1,2]],np.int32),
                        **{k:instances.copy() for k in
                           ("trees","grass","ferns","young","broadleaf","rocks")})
    meta = {"protocol":"forge.world-recipe/1","name":"fixture","seed":3,
            "extent":{"xmin":0,"ymin":0,"xmax":4,"ymax":4},
            "height_origin_m":1200,"width_m":4,"height_m":4,
            "camera":{"position":[0,0,1],"look_at":[0,1,1],"lens_mm":22},
            "source_manifest_sha256":file_hash(MANIFEST)[0],
            "world_npz_sha256":file_hash(p/"world.npz")[0]}
    (p/"scene.json").write_text(json.dumps(meta))
    return p


class WorldGraphTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = fixture(self.root)
        self.graph = pack_world(self.source, self.root/"graph")

    def test_deterministic_and_incremental_clean_rebuild(self):
        second = pack_world(self.source, self.root/"second")
        self.assertEqual(load_graph(self.graph), load_graph(second))
        result = edit_tree_scale(self.graph, self.root/"edited", 1.2, (0,0), 1)
        self.assertEqual(set(result["changed_ids"]), {"world/trees", "world/root"})
        result = verify_tree_edit(self.graph, self.root/"edited", 1.2, (0,0), 1, self.source)
        self.assertTrue(result["passed"] and result["full_source_rebuild_checked"])
        self.assertEqual(result["selected_instances"], 1)

    def test_missing_or_changed_objects_fail_closed(self):
        graph = load_graph(self.graph)
        sha = graph["nodes"]["world/terrain"]["payload"]["height"]["object"]
        (self.graph/"objects"/(sha+".npy")).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            load_graph(self.graph)

    def test_dependency_tamper_rejected(self):
        p = self.graph/"graph.json"
        g = json.loads(p.read_text())
        g["nodes"]["world/trees"]["dependencies"]["world/cover"] = "0"*64
        p.write_text(json.dumps(g))
        with self.assertRaises(ValueError):
            load_graph(self.graph)

    def test_source_identity_and_bad_edit_rejected(self):
        with self.assertRaises(ValueError):
            edit_tree_scale(self.graph,self.root/"empty",1.2,(100,100),1)
        with self.assertRaises(ValueError):
            edit_tree_scale(self.graph,self.root/"nan",float("nan"))
        (self.source/"world.npz").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            pack_world(self.source,self.root/"broken")

    def test_unsupported_backend_is_not_silently_downgraded(self):
        graph = load_graph(self.graph)
        loss = target_manifest(graph, [])
        self.assertFalse(loss["supported"])
        self.assertIn("heightfield", loss["unsupported_features"])
        self.assertEqual(loss["conversion_policy"], "reject-unsupported")
        self.assertTrue(target_manifest(graph,graph["native_requirements"])["supported"])

    def test_typed_lighting_and_material_edits_match_clean(self):
        for target, change in (("world/light", {"sun_elevation_deg": 42}),
                               ("world/materials", {"water.roughness": .2}),
                               ("world/camera", {"lens_mm": 35})):
            dest=self.root/target.split("/")[1]
            r=edit_attributes(self.graph,dest,target,change)
            self.assertEqual(set(r["changed_ids"]),{target,"world/root"})
            checked=verify_attribute_edit(self.graph,dest,target,change,self.source)
            self.assertTrue(checked["full_source_rebuild_checked"])
        with self.assertRaises(ValueError):
            edit_attributes(self.graph,self.root/"invalid","world/materials",
                            {"water.roughness": 2})
        with self.assertRaises(ValueError):
            edit_attributes(self.graph,self.root/"bad","world/light",{"exec": "anything"})


if __name__ == "__main__":
    unittest.main()

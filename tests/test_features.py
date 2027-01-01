import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from forge.features import FeatureInventory, inventory_graph, plan_target, scan_obj
from forge.scenegraph import compile_graph

ROOT = Path(__file__).resolve().parents[1]
OBJ = b"""# fixture
mtllib paint.mtl
o part
v 0 0 0
v 1 0 0
v 0 1 0
vt 0 0
vt 1 0
vt 0 1
vn 0 0 1
usemtl red
s 1
f -3/1/1 -2/2/1 -1/3/1
"""


def test_obj_inventory_precedes_normalisation():
    inv = scan_obj(OBJ)
    assert inv.source_sha256 == hashlib.sha256(OBJ).hexdigest()
    assert inv.validation == "scan_only" and inv.unresolved_external
    assert inv.features["obj.positions"] == 3
    assert inv.features["obj.face_texcoords"] == 3
    assert inv.features["obj.face_normals"] == 3
    assert inv.features["obj.relative_indices"] == 3
    assert inv.features["obj.material_assignments"] == 1
    assert inv.features["obj.material_libraries"] == 1
    assert scan_obj(OBJ.replace(b"red", b"blue")).source_sha256 != inv.source_sha256
    with pytest.raises(TypeError):
        inv.features["obj.positions"] = 0


def test_plan_cannot_certify_or_ignore_external_resources():
    inv = scan_obj(OBJ)
    profile = {"id": "example", "capabilities": {k: "exact" for k in inv.features}}
    plan = plan_target(inv, profile)
    assert plan["status"] == "blocked"
    assert "external_resources_unresolved" in plan["blockers"]
    assert not plan["certified"]
    assert all(e["decision"] == "planned_exact" for e in plan["entries"])


def test_loss_policy_is_explicit_and_unknown_never_passes():
    inv = scan_obj(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    profile = {"id": "tri", "capabilities": {"obj.positions": "exact",
                "obj.faces": "approximate", "obj.triangles": "unsupported"}}
    assert plan_target(inv, profile)["status"] == "blocked"
    plan = plan_target(inv, profile, allow_approx=["obj.faces"], allow_drop=["obj.triangles"])
    assert plan["status"] == "planned" and not plan["certified"]
    assert {x["decision"] for x in plan["entries"]} == {"planned_exact", "planned_approximation", "planned_omission"}
    del profile["capabilities"]["obj.positions"]
    assert plan_target(inv, profile, allow_approx=["obj.faces"], allow_drop=["obj.triangles"])["status"] == "blocked"
    with pytest.raises(ValueError):
        plan_target(inv, profile, allow_drop=["obj.misspelled"])
    with pytest.raises(ValueError):
        plan_target(inv, profile, allow_approx=["obj.faces"], allow_drop=["obj.faces"])


def test_bad_source_and_unbounded_lines_fail_closed():
    inv = scan_obj(b"v 0 0 0\nf 1 0 3\n")
    profile = {"id": "bad", "capabilities": {k: "exact" for k in inv.features}}
    assert "obj.invalid_face" in plan_target(inv, profile)["blockers"]
    with pytest.raises(ValueError, match="UTF-8"):
        scan_obj(b"v \xff\n")
    with pytest.raises(ValueError, match="exceeds"):
        scan_obj(b"x" * 1_048_577)
    inv = scan_obj(b"f 1 2 \\")
    assert "obj.incomplete_continuation" in inv.features


def test_ngons_continuations_and_freeform_are_not_silently_lost():
    inv = scan_obj(b"v 0 0 0 1\nv 1 0 0 1 0 0\nf 1 2 \\\n 3 4\ncurv 0 1 1 2\nfoo bar\n")
    for f in ("obj.position_w", "obj.vertex_color", "obj.ngons", "obj.line_continuation", "obj.freeform", "obj.unknown"):
        assert f in inv.features
    with pytest.raises(ValueError):
        plan_target(inv, {"id": "bad", "capabilities": {"obj.faces": []}})


def test_graph_inventory_is_scoped_and_cli(tmp_path):
    graph = compile_graph((ROOT / "examples/semantic-scene.json").read_text())
    inv = inventory_graph(graph)
    assert inv.validation == "compiled"
    assert inv.features["geometry.difference"] == 1
    assert inv.features["scene.instance"] == 2
    assert inv.features["transform.translation"] == 1
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"id": "partial", "capabilities": {"geometry.box": "exact"}}))
    p = subprocess.run([sys.executable, "-m", "forge.features", "scene", "examples/semantic-scene.json",
                        "--target", str(profile)], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 1
    assert json.loads(p.stdout)["status"] == "blocked"
    with pytest.raises(ValueError):
        FeatureInventory("test", "bad", "compiled", {})


def test_nonfinite_obj_values_block_even_if_target_claims_support():
    inv = scan_obj(b"v nan 0 0\nvt inf 0\nvn 0 0 0\nf 1 2 3\n")
    assert "obj.invalid_position" in inv.features
    assert "obj.invalid_texcoord" in inv.features
    profile = {"id": "claims-everything", "capabilities": {k: "exact" for k in inv.features}}
    plan = plan_target(inv, profile)
    assert plan["status"] == "blocked"
    assert "obj.invalid_position" in plan["blockers"]

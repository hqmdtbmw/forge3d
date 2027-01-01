"""Animated GLB export of the bound character."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from forge.animate.glb import _read, round_trip, to_animated_glb
from forge.animate.motion import jump, walk
from forge.animate.skeleton import Biped
from forge.animate.skin import BoundPart, bind, mannequin


@pytest.fixture(scope="module")
def setup():
    b = Biped()
    bd = bind(mannequin(b), b)
    ms = [walk(b, seconds=1.0), jump(b)]
    return b, bd, ms, to_animated_glb(bd, ms)


def test_every_vertex_at_every_frame_comes_back_from_the_file(setup):
    b, bd, ms, glb = setup
    r = round_trip(glb, bd, ms)
    assert r["passed"] and r["max_vertex_error_m"] < 1e-5
    assert r["animations"] == ["walk", "jump"]


def test_parts_stay_separate_and_named(setup):
    b, bd, ms, glb = setup
    gltf, _ = _read(glb)
    parts = [n for n in gltf["nodes"] if "mesh" in n]
    assert {n["name"] for n in parts} == {p.name for p in bd}
    assert any(n["extras"]["garment"] for n in parts if n["name"] == "shirt")


def test_blended_parts_are_refused_not_flattened(setup):
    b, bd, ms, _ = setup
    bad = [BoundPart(p.name, p.vertices, p.faces, p.bone, p.garment,
                     blend=([p.bone], np.ones((len(p.vertices), 1)))) if i == 0 else p for i, p in enumerate(bd)]
    with pytest.raises(ValueError):
        to_animated_glb(bad, ms)


def test_khronos_validator_finds_no_issues(setup, tmp_path):
    """Runs only where node and the gltf-validator package are installed."""
    node = shutil.which("node")
    mod = Path("/tmp/gv/node_modules/gltf-validator")
    if not node or not mod.exists():
        pytest.skip("Khronos glTF validator not installed here")
    b, bd, ms, glb = setup
    f = tmp_path / "char.glb"
    f.write_bytes(glb)
    script = tmp_path / "v.mjs"
    script.write_text("import fs from 'fs'; import { createRequire } from 'module';"
                      f"const v = createRequire('{mod}/')('{mod}');"
                      "const r = await v.validateBytes(new Uint8Array(fs.readFileSync(process.argv[2])));"
                      "console.log(JSON.stringify(r.issues));")
    out = subprocess.run([node, str(script), str(f)], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        pytest.skip("validator did not run: " + out.stderr[:200])
    issues = json.loads(out.stdout)
    assert issues["numErrors"] == 0 and issues["numWarnings"] == 0


def test_garments_face_outward_and_show_both_sides(setup):
    b, bd, ms, glb = setup
    gltf, acc = _read(glb)
    shirt = next(n for n in gltf["nodes"] if n.get("name") == "shirt")
    prim = gltf["meshes"][shirt["mesh"]]["primitives"][0]
    assert gltf["materials"][prim["material"]]["doubleSided"] is True
    V = acc(prim["attributes"]["POSITION"]).astype(float)
    F = acc(prim["indices"]).reshape(-1, 3)
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    c = V[F].mean(axis=1)
    axis_pt = V.mean(axis=0)
    radial = c - axis_pt
    radial[:, 1] = 0
    assert np.mean(np.sum(n * radial, axis=1) > 0) > 0.95     # faces point away from the body

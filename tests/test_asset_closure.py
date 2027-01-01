import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from forge.assets import AssetPathError, AssetRoot, DEPENDENCY_LIMIT, closure_digest
from forge import distill


def model(root, reference="m.mtl"):
    root.mkdir(parents=True, exist_ok=True)
    obj = root / "model.obj"
    obj.write_text(f"mtllib {reference}\no panel\nv 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl red\nf 1 2 3\n")
    return obj


def test_nested_reference_is_allowed_only_inside_explicit_root(tmp_path):
    project = tmp_path / "project"
    obj = model(project / "models", "../materials/m.mtl")
    mats = project / "materials"
    mats.mkdir()
    (mats / "m.mtl").write_text("newmtl red\nKd .8 .1 .2\n")
    with pytest.raises(AssetPathError, match="escapes"):
        distill.load_obj(obj, with_info=True)
    _, info = distill.load_obj(obj, with_info=True, asset_root=project)
    assert info["part_albedo"] == [(.8, .1, .2)]
    assert info["dependencies"][0]["path"] == "materials/m.mtl"
    assert info["source_sha256"] == hashlib.sha256(obj.read_bytes()).hexdigest()
    assert info["fingerprint_protocol"] == "forge.asset-closure/1"


@pytest.mark.parametrize("reference", ["../../outside.mtl", "/etc/passwd", r"C:\outside.mtl",
                                        r"\\server\share\x.mtl", "bad:stream", "NUL.mtl"])
def test_unsafe_reference_never_opened(tmp_path, reference):
    obj = model(tmp_path / "project", reference)
    with pytest.raises(AssetPathError):
        distill.load_obj(obj, with_info=True)


def test_symlink_source_and_dependency_are_rejected(tmp_path):
    root = tmp_path / "root"; root.mkdir()
    outside = tmp_path / "outside.mtl"
    outside.write_text("newmtl red\nKd 1 0 0\n")
    try:
        (root / "m.mtl").symlink_to(outside)
        (root / "linked.obj").symlink_to(outside)
        (root / "dirlink").symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(AssetPathError):
        distill.load_obj(model(root), with_info=True)
    with pytest.raises(AssetPathError):
        distill.load_obj(root / "linked.obj", with_info=True, asset_root=root)
    with pytest.raises(AssetPathError):
        AssetRoot(root).read_dependency("dirlink/outside.mtl")


def test_missing_and_unsupported_materials_do_not_pass(tmp_path):
    obj = model(tmp_path)
    _, missing = distill.load_obj(obj, with_info=True)
    assert missing["dependencies"] == [{"path": "m.mtl", "status": "missing"}]
    assert any("missing material" in x for x in missing["unsupported"])
    (tmp_path / "m.mtl").write_text("newmtl red\nKd .8 .1 .2\nd .5\nNs 30\nmap_Kd tex.png\n")
    _, info = distill.load_obj(obj, with_info=True)
    assert {"d", "Ns", "map_Kd"} <= set(info["unsupported"])
    assert info["fingerprint"] != missing["fingerprint"]
    assert info["dependencies"][0]["sha256"] == hashlib.sha256((tmp_path / "m.mtl").read_bytes()).hexdigest()


def test_fingerprint_binds_names_lengths_and_content(tmp_path):
    obj = model(tmp_path)
    mtl = tmp_path / "m.mtl"
    mtl.write_text("newmtl red\nKd .8 .1 .2\n")
    _, a = distill.load_obj(obj, with_info=True)
    mtl.write_text("newmtl red\nKd .1 .8 .2\n")
    _, b = distill.load_obj(obj, with_info=True)
    assert a["source_sha256"] == b["source_sha256"]
    assert a["fingerprint"] != b["fingerprint"]
    assert closure_digest("a" * 64, 1, [{"path": "a", "bytes": 2}]) != closure_digest(
        "a" * 64, 1, [{"path": "a", "bytes": 1}, {"path": "b", "bytes": 1}])


def test_size_limit_and_nonfinite_material(tmp_path):
    root = AssetRoot(tmp_path)
    big = tmp_path / "big.mtl"
    with big.open("wb") as f:
        f.truncate(DEPENDENCY_LIMIT + 1)
    with pytest.raises(AssetPathError, match="size limit"):
        root.read_dependency("big.mtl")
    obj = model(tmp_path)
    (tmp_path / "m.mtl").write_text("newmtl red\nKd nan 0 0\n")
    with pytest.raises(ValueError, match="non-finite"):
        distill.load_obj(obj, with_info=True)


def test_refuse_to_overwrite_source_or_material_even_via_hardlink(tmp_path):
    obj = model(tmp_path)
    mtl = tmp_path / "m.mtl"
    mtl.write_text("newmtl red\nKd .8 .1 .2\n")
    before = obj.read_bytes()
    with pytest.raises(AssetPathError, match="overwrite"):
        distill.measure(obj, obj)
    with pytest.raises(AssetPathError, match="overwrite"):
        distill.measure(obj, mtl)
    linked = tmp_path / "alias.json"
    try:
        os.link(obj, linked)
    except OSError:
        pytest.skip("hardlinks unavailable")
    with pytest.raises(AssetPathError, match="overwrite"):
        distill.measure(obj, linked)
    assert obj.read_bytes() == before


def test_cli_rejects_escape_before_writing(tmp_path):
    obj = model(tmp_path / "project", "../outside.mtl")
    (tmp_path / "outside.mtl").write_text("newmtl red\nKd 1 0 0\n")
    out = tmp_path / "output.json"
    p = subprocess.run([sys.executable, "-m", "forge.distill", str(obj), "--out", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 2 and "escapes" in p.stderr
    assert not out.exists()


def test_cli_report_cannot_overwrite_source_or_output(tmp_path):
    obj = model(tmp_path)
    (tmp_path / "m.mtl").write_text("newmtl red\nKd .8 .1 .2\n")
    before = obj.read_bytes()
    out = tmp_path / "out.json"
    cmd = [sys.executable, "-m", "forge.distill", str(obj), "--out", str(out), "--report", str(obj)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 2 and obj.read_bytes() == before and not out.exists()
    cmd[-1] = str(out)
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 2 and not out.exists()

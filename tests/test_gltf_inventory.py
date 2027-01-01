import base64
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

import pytest

from forge.assets import AssetPathError
from forge.gltf_inventory import inventory, JSON_CHUNK, BIN_CHUNK

ROOT = Path(__file__).resolve().parents[1]


def write_gltf(root, **fields):
    doc = {"asset": {"version": "2.0"}, **fields}
    path = root / "scene.gltf"
    path.write_text(json.dumps(doc, separators=(",", ":")))
    return path


def glb(doc, binary=None, extra=None):
    raw = json.dumps({"asset": {"version": "2.0"}, **doc}, separators=(",", ":")).encode()
    raw += b" " * ((-len(raw)) % 4)
    chunks = [struct.pack("<II", len(raw), JSON_CHUNK) + raw]
    if binary is not None:
        binary += b"\0" * ((-len(binary)) % 4)
        chunks.append(struct.pack("<II", len(binary), BIN_CHUNK) + binary)
    if extra is not None:
        chunks.append(struct.pack("<II", len(extra), 0x12345678) + extra)
    payload = b"".join(chunks)
    return struct.pack("<4sII", b"glTF", 2, len(payload) + 12) + payload


def test_external_embedded_and_deduplicated_resources(tmp_path):
    (tmp_path / "buffer.bin").write_bytes(b"abcdef")
    (tmp_path / "image 1.png").write_bytes(b"image")
    data = base64.b64encode(b"xy").decode()
    path = write_gltf(tmp_path, buffers=[{"uri": "buffer.bin", "byteLength": 6}],
        bufferViews=[{"buffer": 0, "byteOffset": 1, "byteLength": 2}],
        images=[{"uri": "image%201.png"}, {"uri": "image%201.png"},
                {"uri": "data:image/png;base64," + data},
                {"bufferView": 0, "mimeType": "image/png"}])
    r = inventory(path)
    assert r["core_resources_complete"] and not r["full_asset_fidelity_verified"]
    assert r["external_bytes"] == 11
    assert r["unique_delivery_bytes"] == path.stat().st_size + 11
    assert r["resources"][3]["storage"] == "data-uri"
    assert r["resources"][4]["storage"] == "buffer-view"
    assert r["resources"][0]["sha256"] == hashlib.sha256(b"abcdef").hexdigest()


def test_glb_padding_and_unknown_chunk_are_accounted_for(tmp_path):
    path = tmp_path / "scene.glb"
    path.write_bytes(glb({"buffers": [{"byteLength": 3}],
                          "bufferViews": [{"buffer": 0, "byteLength": 3}],
                          "images": [{"bufferView": 0, "mimeType": "image/png"}]},
                         b"abc", b"abcd"))
    r = inventory(path)
    assert r["source"]["container"] == "glb"
    assert r["resources"][0]["sha256"] == hashlib.sha256(b"abc").hexdigest()
    assert r["external_bytes"] == 0 and r["unique_delivery_bytes"] == path.stat().st_size
    assert r["unknown_glb_chunks"][0]["bytes"] == 4
    assert not r["extension_resources_verified"]


def test_typed_mesh_rig_animation_and_material_inventory(tmp_path):
    path = write_gltf(tmp_path,
        meshes=[{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TANGENT": 2,
             "TEXCOORD_0": 3, "COLOR_0": 4, "JOINTS_0": 5, "WEIGHTS_0": 6, "_CUSTOM": 7},
             "targets": [{"POSITION": 8}], "material": 0}]}],
        materials=[{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "roughnessFactor": .5},
                    "extensions": {"KHR_materials_transmission": {"transmissionFactor": .5}}}],
        skins=[{"joints": [0, 1], "inverseBindMatrices": 9}],
        animations=[{"channels": [{}], "samplers": [{}]}],
        extensionsUsed=["KHR_materials_transmission"])
    r = inventory(path)
    for f in ("geometry.position", "geometry.normal", "geometry.tangent", "geometry.uv",
              "geometry.vertex_color", "geometry.custom_attribute", "rig.skin_attributes",
              "animation.morph_targets", "rig.inverse_bind_matrices", "material.base_color_texture",
              "material.roughness_factor", "animation.channels"):
        assert r["features"][f] >= 1
    assert r["features"]["rig.joints"] == 2
    assert r["extensions_used"] == ["KHR_materials_transmission"]
    assert not r["extension_resources_verified"]


@pytest.mark.parametrize("uri", ["../outside.bin", "%2e%2e/outside.bin", "https://example.com/a.bin",
                                 "file:///etc/passwd", "C:\\outside.bin", "x.bin?query", "x.bin#frag",
                                 "%2fetc%2fpasswd"])
def test_unsafe_external_uris_rejected(tmp_path, uri):
    path = write_gltf(tmp_path, buffers=[{"uri": uri, "byteLength": 1}])
    with pytest.raises((AssetPathError, ValueError)):
        inventory(path)


def test_missing_resources_do_not_claim_complete(tmp_path):
    path = write_gltf(tmp_path, buffers=[{"uri": "missing.bin", "byteLength": 3}],
                      bufferViews=[{"buffer": 0, "byteLength": 2}],
                      images=[{"bufferView": 0, "mimeType": "image/png"}])
    r = inventory(path)
    assert not r["core_resources_complete"]
    assert [x["status"] for x in r["resources"]] == ["missing", "missing"]
    proc = subprocess.run([sys.executable, "-m", "forge.gltf_inventory", str(path)],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 1


def test_buffer_and_view_bounds_and_bad_data_uri(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"abc")
    for fields in (
        {"buffers": [{"uri": "a.bin", "byteLength": 4}]},
        {"buffers": [{"uri": "a.bin", "byteLength": 3}],
         "bufferViews": [{"buffer": 0, "byteOffset": 2, "byteLength": 2}]},
        {"buffers": [{"uri": "data:application/octet-stream;base64,@@@", "byteLength": 1}]},
        {"images": [{"uri": "data:text/plain;base64,YWJj"}]},
        {"images": [{"bufferView": 0}]},
        {"extensionsRequired": ["UNDECLARED"]},
        {"materials": [{"extensions": {"UNDECLARED": {}}}]},
    ):
        with pytest.raises(ValueError):
            inventory(write_gltf(tmp_path, **fields))


def test_invalid_glb_and_nonfinite_json(tmp_path):
    path = tmp_path / "bad.glb"
    for data in (b"not a glb", glb({})[:-1],
                 glb({"buffers": [{"byteLength": 1}]}, b"abcd"),
                 glb({"buffers": [{"uri": "other.bin", "byteLength": 1}]}, b"a")):
        path.write_bytes(data)
        with pytest.raises(ValueError):
            inventory(path)
    path = tmp_path / "bad.gltf"
    path.write_text('{"asset":{"version":"2.0"},"x":1e999}')
    with pytest.raises(ValueError, match="non-finite"):
        inventory(path)
    path.write_text('{"asset":{"version":"2.0"},"asset":{"version":"2.0"}}')
    with pytest.raises(ValueError, match="duplicate"):
        inventory(path)


def test_inventory_output_cannot_overwrite_input_or_resource(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"abc")
    path = write_gltf(tmp_path, buffers=[{"uri": "a.bin", "byteLength": 3}])
    for target in (path, tmp_path / "a.bin"):
        before = target.read_bytes()
        p = subprocess.run([sys.executable, "-m", "forge.gltf_inventory", str(path), "--out", str(target)],
                           cwd=ROOT, capture_output=True, text=True)
        assert p.returncode == 2 and target.read_bytes() == before


def test_external_change_changes_closure_without_changing_source(tmp_path):
    buf = tmp_path / "a.bin"
    buf.write_bytes(b"abc")
    path = write_gltf(tmp_path, buffers=[{"uri": "a.bin", "byteLength": 3}])
    first = inventory(path)
    buf.write_bytes(b"xyz")
    second = inventory(path)
    assert first["source"]["sha256"] == second["source"]["sha256"]
    assert first["inventory_sha256"] != second["inventory_sha256"]


def test_external_symlink_never_followed(tmp_path):
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"abc")
    root = tmp_path / "root"; root.mkdir()
    try:
        (root / "linked.bin").symlink_to(outside)
    except OSError:
        pytest.skip("symlinks unavailable")
    path = write_gltf(root, buffers=[{"uri": "linked.bin", "byteLength": 3}])
    with pytest.raises((AssetPathError, OSError)):
        inventory(path)


def test_embedded_resources_are_not_double_counted(tmp_path):
    payload = base64.b64encode(b"abc").decode()
    path = write_gltf(tmp_path, buffers=[{"uri": "data:application/octet-stream;base64," + payload,
                                          "byteLength": 3}],
                      bufferViews=[{"buffer": 0, "byteLength": 3}],
                      images=[{"bufferView": 0, "mimeType": "image/png"}])
    result = inventory(path)
    assert result["core_resources_complete"]
    assert result["unique_delivery_bytes"] == path.stat().st_size
    assert result["external_bytes"] == 0

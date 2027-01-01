import io
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

from forge.texture_codec import (MAGIC, _dct_decode, _dct_encode, _linear, _pack,
                                 decode, encode, encode_file, quality)
from forge.score.image import delta_e2000, ssim

Image = pytest.importorskip("PIL.Image")
ROOT = Path(__file__).resolve().parents[1]


def png(a, metadata=None):
    out = io.BytesIO()
    Image.fromarray(a).save(out, format="PNG", pnginfo=metadata)
    return out.getvalue()


def test_constant_and_exact_repeating_tile():
    a = np.full((32, 40, 4), [23, 45, 67, 255], dtype=np.uint8)
    a[:, :, 3] = np.arange(40, dtype=np.uint8)
    blob, report = encode(a, "base_color")
    assert report["selected_mode"] == "constant"
    assert report["quality"]["passed"] and report["quality"]["alpha_exact"]
    np.testing.assert_array_equal(decode(blob), a)
    tile = np.array([[[10, 20, 30], [80, 90, 100]], [[120, 130, 140], [200, 210, 220]]], dtype=np.uint8)
    b = np.tile(tile, (17, 19, 1))[:33, :37]
    blob, report = encode(b, "data")
    assert report["selected_mode"] in ("tile", "raw")
    np.testing.assert_array_equal(decode(blob), b)


def test_dct_residual_handles_odd_sizes_and_preserves_quality():
    rng = np.random.default_rng(8)
    a = rng.integers(0, 256, (17, 19, 3), dtype=np.uint8)
    base, packed = _dct_encode(a, 64, .00025)
    b = _dct_decode(packed, a.shape, 64, .00025, base)
    np.testing.assert_array_equal(a, b)
    blob, report = encode(a, "data")
    assert report["quality"]["passed"]
    assert quality(a, decode(blob), "data")["passed"]


def test_striped_color_metrics_match_full_reference():
    rng = np.random.default_rng(4)
    a = rng.integers(0, 256, (257, 12, 3), dtype=np.uint8)
    b = a.copy()
    b[::5, :, 0] = np.minimum(b[::5, :, 0].astype(int) + 3, 255)
    q = quality(a, b, "base_color")
    assert q["ssim"] == pytest.approx(ssim(_linear(a), _linear(b)), abs=1e-12)
    assert q["delta_e_mean"] == pytest.approx(delta_e2000(_linear(a), _linear(b)), abs=1e-10)
    assert q["delta_e_max"] >= q["delta_e_p95"]


def test_localized_color_error_and_normal_rotation_are_not_hidden():
    a = np.full((32, 32, 3), [120, 130, 140], dtype=np.uint8)
    b = a.copy()
    b[0, 0] = [255, 0, 0]
    assert not quality(a, b, "base_color")["passed"]
    n = np.full((32, 32, 3), [128, 128, 255], dtype=np.uint8)
    m = n.copy(); m[0, 0] = [255, 128, 128]
    assert not quality(n, m, "normal")["passed"]


def test_packed_data_and_alpha_are_gated_separately():
    a = np.full((16, 16, 4), [10, 70, 200, 255], dtype=np.uint8)
    b = a.copy(); b[0, 0, 3] = 0
    assert not quality(a, b, "metal_rough")["passed"]
    b = a.copy(); b[0, 0, 1] = 255
    assert not quality(a, b, "metal_rough")["passed"]


def test_png_metadata_locks_source_and_transparency_is_preserved(tmp_path):
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo(); meta.add_text("Copyright", "test owner")
    a = np.full((16, 16, 4), [1, 2, 3, 47], dtype=np.uint8)
    path = tmp_path / "a.png"; path.write_bytes(png(a, meta))
    blob, report = encode_file(path, "base_color")
    assert report["metadata_locked"] and report["selected_mode"] == "source"
    np.testing.assert_array_equal(decode(blob), a)
    # Passing source bytes directly cannot bypass the metadata lock.
    _, r = encode(a, "base_color", source_bytes=path.read_bytes())
    assert r["metadata_locked"] and r["selected_mode"] == "source"


def test_corrupt_payload_and_resource_limits():
    a = np.full((8, 8, 3), 50, dtype=np.uint8)
    blob, _ = encode(a, "data")
    for bad in (b"", blob[:-1], blob + b"x", MAGIC + struct.pack("<I", 999999) + b"x"):
        with pytest.raises((ValueError, zlib.error)):
            decode(bad)
    bad = _pack({"v": 1, "role": "data", "shape": [1, 100000000, 3], "mode": "constant"}, b"abc")
    with pytest.raises(ValueError):
        decode(bad)
    bad = _pack({"v": 1, "role": "data", "shape": [8, 8, 3], "mode": "raw"},
                zlib.compress(b"x" * 100000))
    with pytest.raises(ValueError):
        decode(bad)
    with pytest.raises(ValueError):
        encode(np.zeros((1, 4194304, 3), dtype=np.uint8), "data")


def test_cli_cannot_overwrite_original_or_hardlink(tmp_path):
    import os
    src = tmp_path / "source.png"
    src.write_bytes(png(np.full((8, 8, 3), 10, dtype=np.uint8)))
    link = tmp_path / "link.fgtx"
    try:
        os.link(src, link)
    except OSError:
        pytest.skip("hardlinks unavailable")
    before = src.read_bytes()
    p = subprocess.run([sys.executable, "-m", "forge.texture_codec", "encode", str(src),
                        "--role", "data", "--out", str(link)], cwd=ROOT, capture_output=True)
    assert p.returncode == 2 and src.read_bytes() == before


def test_16bit_or_non_png_not_silently_converted(tmp_path):
    path = tmp_path / "bad.png"
    Image.fromarray(np.zeros((8, 8), dtype=np.uint16)).save(path)
    with pytest.raises(ValueError, match="8-bit"):
        encode_file(path, "data")

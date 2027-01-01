"""Role-aware procedural texture candidates with measured residuals.

FORGE-TEX/1 stores a constant or repeating tile when sufficient, otherwise
tries a constant base plus block-DCT residuals. An exact raw/source fallback
prevents a failed quality gate from being presented as a compression win.
Pillow is optional and only needed for reading original image files.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import struct
import zlib
from pathlib import Path

import numpy as np

from .score.image import _gaussian_blur, _ciede2000, _srgb_to_lab

MAGIC = b"FGTX1\0"
MAX_PIXELS = 4_194_304
MAX_SOURCE = 128 * 1024 * 1024
ROLES = ("base_color", "emissive", "normal", "metal_rough", "occlusion", "data")
COLOR = {"base_color", "emissive"}
POLICY = {
    "color": {"ssim_min": .98, "delta_e_mean_max": 1.0, "delta_e_p95_max": 2., "delta_e_max": 8.},
    "normal": {"angle_mean_max": .5, "angle_p95_max": 2., "angle_max": 10.},
    "data": {"mae_max": 1 / 255, "p95_max": 3 / 255, "absolute_max": 12 / 255},
}

_N = 8
_x = np.arange(_N, dtype=np.float64)
_D = np.cos(np.pi * (2 * _x[None, :] + 1) * _x[:, None] / (2 * _N)) * math.sqrt(2 / _N)
_D[0] /= math.sqrt(2)
_ZIG = sorted(((i, j) for i in range(_N) for j in range(_N)),
              key=lambda p: (p[0] + p[1], p[0] if (p[0] + p[1]) % 2 else -p[0]))


def _pillow():
    try:
        from PIL import Image
        return Image
    except ImportError as exc:
        raise ValueError("install the optional texture extra (Pillow)") from exc


def _shape(shape):
    if (not isinstance(shape, (list, tuple)) or len(shape) != 3 or
            any(type(v) is not int for v in shape) or shape[0] < 1 or shape[1] < 1
            or shape[2] not in (3, 4)
            or ((shape[0]+7)//8*8) * ((shape[1]+7)//8*8) > MAX_PIXELS):
        raise ValueError("expected bounded HxWxRGB/RGBA texture")
    return tuple(shape)


def _image(array):
    a = np.asarray(array)
    _shape(a.shape)
    if a.dtype != np.uint8:
        raise ValueError("texture pixels must be uint8")
    return np.ascontiguousarray(a)


def _read_image(data):
    if len(data) > MAX_SOURCE:
        raise ValueError("source image exceeds byte budget")
    if (len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR"
            or data[24] != 8 or data[25] not in (2, 6)):
        raise ValueError("v1 accepts 8-bit RGB/RGBA PNG textures")
    Image = _pillow()
    with Image.open(io.BytesIO(data)) as im:
        if im.format != "PNG" or im.mode not in ("RGB", "RGBA") or getattr(im, "n_frames", 1) != 1:
            raise ValueError("v1 accepts single-frame RGB/RGBA PNG textures")
        alpha = im.mode == "RGBA" or "transparency" in im.info
        _shape((im.height, im.width, 4 if alpha else 3))
        # Preserve colour profiles and authored text metadata by using source bytes.
        locked = any(k not in ("dpi", "transparency") for k in im.info)
        if alpha and im.mode != "RGBA":
            return np.asarray(im.convert("RGBA")).copy(), locked
        return np.asarray(im).copy(), locked


def _linear(rgb):
    x = rgb.astype(np.float64) / 255.
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def _color_quality(a, b):
    # Gaussian SSIM has radius 5. Overlap strips and score only their centres
    # so interior strip boundaries do not change the metric.
    h, w, _ = a.shape
    ssum = desum = 0.
    errors = np.empty((h, w), dtype=np.float32)
    weights = np.asarray([.2126, .7152, .0722])
    for start in range(0, h, 128):
        stop = min(h, start + 128)
        lo, hi = max(0, start - 5), min(h, stop + 5)
        x = (a[lo:hi, :, :3].astype(np.float64) / 255.) @ weights
        y = (b[lo:hi, :, :3].astype(np.float64) / 255.) @ weights
        mx, my = _gaussian_blur(x), _gaussian_blur(y)
        vx, vy = _gaussian_blur(x*x) - mx*mx, _gaussian_blur(y*y) - my*my
        cov = _gaussian_blur(x*y) - mx*my
        score = ((2*mx*my + .01**2) * (2*cov + .03**2) /
                 ((mx*mx + my*my + .01**2) * (vx + vy + .03**2)))
        ssum += float(score[start-lo:stop-lo].sum())
        ca = a[start:stop, :, :3].astype(np.float64) / 255.
        cb = b[start:stop, :, :3].astype(np.float64) / 255.
        de = _ciede2000(_srgb_to_lab(ca), _srgb_to_lab(cb))
        errors[start:stop] = de
        desum += float(de.sum())
    return {"ssim": ssum / (h*w), "delta_e_mean": desum / (h*w),
            "delta_e_p95": float(np.percentile(errors, 95)), "delta_e_max": float(errors.max())}


def quality(source, decoded, role):
    a, b = _image(source), _image(decoded)
    if a.shape != b.shape or role not in ROLES:
        raise ValueError("texture shape or role mismatch")
    alpha = a.shape[2] == 3 or np.array_equal(a[:, :, 3], b[:, :, 3])
    same = np.array_equal(a[:, :, :3], b[:, :, :3])
    if role in COLOR:
        m = {"ssim": 1., "delta_e_mean": 0., "delta_e_p95": 0., "delta_e_max": 0.} if same else _color_quality(a, b)
        p = POLICY["color"]
        ok = (m["ssim"] >= p["ssim_min"] and m["delta_e_mean"] <= p["delta_e_mean_max"]
              and m["delta_e_p95"] <= p["delta_e_p95_max"] and m["delta_e_max"] <= p["delta_e_max"])
    elif role == "normal":
        angles = []
        invalid = False
        for start in range(0, len(a), 128):
            x = a[start:start+128, :, :3].astype(np.float32) / 127.5 - 1
            y = b[start:start+128, :, :3].astype(np.float32) / 127.5 - 1
            nx = np.linalg.norm(x, axis=2)
            ny = np.linalg.norm(y, axis=2)
            if np.any(nx < .1) or np.any(ny < .1):
                invalid = True
            dot = np.sum(x*y, axis=2) / np.maximum(nx*ny, 1e-12)
            angle = np.degrees(np.arccos(np.clip(dot, -1, 1)))
            angles.append(angle.ravel())
        all_angles = np.concatenate(angles)
        if same:
            all_angles.fill(0)
        m = {"angle_mean": float(all_angles.mean()), "angle_p95": float(np.percentile(all_angles, 95)),
             "angle_max": float(all_angles.max()), "invalid_normals": invalid}
        p = POLICY["normal"]
        ok = not invalid and m["angle_mean"] <= p["angle_mean_max"] and m["angle_p95"] <= p["angle_p95_max"] and m["angle_max"] <= p["angle_max"]
        # Exact source pixels are preserved even when the authored normal is invalid.
        if same:
            ok = True
    else:
        hist = np.zeros(256, dtype=np.int64)
        for start in range(0, len(a), 128):
            diff = np.abs(a[start:start+128, :, :3].astype(np.int16) -
                          b[start:start+128, :, :3].astype(np.int16))
            hist += np.bincount(diff.ravel(), minlength=256)
        count = int(hist.sum())
        p95 = int(np.searchsorted(np.cumsum(hist), math.ceil(.95*count)))
        maximum = int(np.flatnonzero(hist)[-1])
        m = {"mae": float(hist @ np.arange(256)) / (255*count),
             "p95": p95 / 255, "absolute_max": maximum / 255}
        p = POLICY["data"]
        ok = m["mae"] <= p["mae_max"] and m["p95"] <= p["p95_max"] and m["absolute_max"] <= p["absolute_max"]
    return dict(m, alpha_exact=bool(alpha), passed=bool(ok and alpha))


def _pack(header, main, alpha=b""):
    h = json.dumps(dict(header, main_bytes=len(main), alpha_bytes=len(alpha)), sort_keys=True,
                   separators=(",", ":"), allow_nan=False).encode()
    return MAGIC + struct.pack("<I", len(h)) + h + main + alpha


def _alpha(a):
    return zlib.compress(a[:, :, 3].tobytes(), 9) if a.shape[2] == 4 else b""


def _inflate(data, size):
    d = zlib.decompressobj()
    raw = d.decompress(data, size + 1)
    if len(raw) != size or not d.eof or d.unused_data or d.unconsumed_tail:
        raise ValueError("invalid compressed texture payload")
    return raw


def _dct_encode(rgb, keep, step):
    h, w, _ = rgb.shape
    base = np.rint(rgb.mean(axis=(0, 1))).astype(np.uint8)
    x = (rgb.astype(np.float32) - base.astype(np.float32)) / 255.
    ph, pw = (-h) % 8, (-w) % 8
    x = np.pad(x, ((0, ph), (0, pw), (0, 0)), mode="edge")
    hb, wb = x.shape[0]//8, x.shape[1]//8
    blocks = x.reshape(hb, 8, wb, 8, 3).transpose(0, 2, 4, 1, 3)
    coeff = _D @ blocks @ _D.T
    ii, jj = np.asarray(_ZIG[:keep]).T
    q = np.rint(coeff[..., ii, jj] / step)
    if np.max(np.abs(q), initial=0) > 32767:
        raise ValueError("DCT coefficient exceeds int16 budget")
    payload = zlib.compress(q.astype("<i2").tobytes(), 9)
    return base.tolist(), payload


def _dct_decode(main, shape, keep, step, base):
    h, w, _ = shape
    if type(keep) is not int or not 1 <= keep <= 64 or type(step) not in (int, float) or not .00025 <= step <= 1:
        raise ValueError("invalid DCT parameters")
    if not isinstance(base, list) or len(base) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in base):
        raise ValueError("invalid DCT base")
    hb, wb = (h+7)//8, (w+7)//8
    q = np.frombuffer(_inflate(main, hb*wb*3*keep*2), dtype="<i2").reshape(hb, wb, 3, keep)
    coeff = np.zeros((hb, wb, 3, 8, 8), dtype=np.float32)
    ii, jj = np.asarray(_ZIG[:keep]).T
    coeff[..., ii, jj] = q.astype(np.float32) * step
    blocks = _D.T @ coeff @ _D
    x = blocks.transpose(0, 3, 1, 4, 2).reshape(hb*8, wb*8, 3)[:h, :w]
    return np.clip(np.rint(x*255 + np.asarray(base)), 0, 255).astype(np.uint8)


def _header_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate texture header field")
    return obj


def _header_constant(value):
    raise ValueError(f"non-finite texture header value {value}")


def decode(blob):
    if (not isinstance(blob, bytes) or len(blob) > MAX_SOURCE + 65536 + 16
            or not blob.startswith(MAGIC) or len(blob) < len(MAGIC)+4):
        raise ValueError("invalid FORGE texture header")
    n = struct.unpack_from("<I", blob, len(MAGIC))[0]
    off = len(MAGIC)+4
    if n > 65536 or off+n > len(blob):
        raise ValueError("invalid texture header length")
    try:
        head = json.loads(blob[off:off+n], object_pairs_hook=_header_pairs, parse_constant=_header_constant)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("invalid texture header JSON") from exc
    if (not isinstance(head, dict) or type(head.get("v")) is not int
            or head.get("v") != 1 or head.get("role") not in ROLES):
        raise ValueError("unsupported texture protocol or role")
    shape = _shape(head.get("shape"))
    h, w, channels = shape
    main_len, alpha_len = head.get("main_bytes"), head.get("alpha_bytes")
    if (type(main_len) is not int or type(alpha_len) is not int or main_len < 0 or alpha_len < 0
            or off+n+main_len+alpha_len != len(blob)):
        raise ValueError("invalid texture payload lengths")
    main = blob[off+n:off+n+main_len]
    alpha = blob[off+n+main_len:]
    mode = head.get("mode")
    if mode == "source":
        if alpha_len or len(main) > MAX_SOURCE:
            raise ValueError("invalid source payload")
        a, _ = _read_image(main)
        if a.shape != shape:
            raise ValueError("source shape mismatch")
        return a
    if mode == "constant":
        if len(main) != 3:
            raise ValueError("invalid constant payload")
        rgb = np.broadcast_to(np.frombuffer(main, dtype=np.uint8), (h, w, 3)).copy()
    elif mode == "tile":
        tile_shape = _shape(head.get("tile_shape"))
        th, tw, tc = tile_shape
        if th > h or tw > w or tc != 3:
            raise ValueError("invalid tile dimensions")
        tile = np.frombuffer(_inflate(main, th*tw*3), dtype=np.uint8).reshape(th, tw, 3)
        rgb = tile[np.arange(h)[:, None] % th, np.arange(w)[None, :] % tw]
    elif mode == "raw":
        rgb = np.frombuffer(_inflate(main, h*w*3), dtype=np.uint8).reshape(h, w, 3).copy()
    elif mode == "dct":
        rgb = _dct_decode(main, shape, head.get("keep"), head.get("step"), head.get("base"))
    else:
        raise ValueError("unknown texture mode")
    if channels == 4:
        a = np.frombuffer(_inflate(alpha, h*w), dtype=np.uint8).reshape(h, w, 1)
        return np.concatenate((rgb, a), axis=2)
    if alpha_len:
        raise ValueError("unexpected alpha payload")
    return rgb


def _tile(rgb):
    h, w, _ = rgb.shape
    if np.all(rgb == rgb[0, 0]):
        return "constant", bytes(rgb[0, 0]), {}
    periods = [1, 2, 4, 8, 16, 32, 64]
    ys = np.arange(0, h, max(1, h//64))
    xs = np.arange(0, w, max(1, w//64))
    for th, tw in sorted(((y, x) for y in periods for x in periods if y <= h and x <= w),
                         key=lambda p: p[0]*p[1]):
        tile = rgb[:th, :tw]
        if not np.array_equal(rgb[ys[:, None], xs[None, :]], tile[ys[:, None] % th, xs[None, :] % tw]):
            continue
        if np.array_equal(rgb, tile[np.arange(h)[:, None] % th, np.arange(w)[None, :] % tw]):
            return "tile", zlib.compress(tile.tobytes(), 9), {"tile_shape": [th, tw, 3]}
    return None


def encode(array, role, *, source_bytes=None, metadata_locked=False):
    a = _image(array)
    if role not in ROLES:
        raise ValueError("unknown texture role")
    if source_bytes is not None and (not isinstance(source_bytes, bytes) or len(source_bytes) > MAX_SOURCE):
        raise ValueError("invalid source bytes")
    h, w, channels = a.shape
    head = {"v": 1, "role": role, "shape": [h, w, channels]}
    rgb = a[:, :, :3]
    alpha = _alpha(a)
    candidates = []

    def consider(mode, main, extra=None, alpha_payload=alpha):
        blob = _pack(dict(head, mode=mode, **(extra or {})), main, alpha_payload)
        reconstructed = decode(blob)
        q = quality(a, reconstructed, role)
        candidates.append({"mode": mode, "bytes": len(blob), "quality": q,
                           **({"parameters": extra} if extra else {})})
        return blob if q["passed"] else None

    best = None
    if source_bytes is not None:
        # Check the provided source is the same decoded image before using it.
        original, locked = _read_image(source_bytes)
        metadata_locked = metadata_locked or locked
        if original.shape != a.shape or not np.array_equal(original, a):
            raise ValueError("source bytes do not match supplied pixels")
        best = consider("source", source_bytes, alpha_payload=b"")
    if not metadata_locked:
        raw = consider("raw", zlib.compress(rgb.tobytes(), 9))
        if raw is not None and (best is None or len(raw) < len(best)):
            best = raw
        tile = _tile(rgb)
        if tile:
            mode, data, extra = tile
            candidate = consider(mode, data, extra)
            if candidate is not None and (best is None or len(candidate) < len(best)):
                best = candidate
        # Try progressively richer residuals. Quality decides, not the ratio.
        for keep, step in (() if tile and tile[0] == "constant" else
                           ((10, .02), (28, .008), (64, .004))):
            try:
                base, data = _dct_encode(rgb, keep, step)
            except ValueError as exc:
                candidates.append({"mode": "dct", "parameters": {"keep": keep, "step": step},
                                   "skipped": str(exc)})
                continue
            candidate = consider("dct", data, {"keep": keep, "step": step, "base": base})
            if candidate is not None and (best is None or len(candidate) < len(best)):
                best = candidate
    if best is None:
        raise ValueError("no passing representation; provide original source bytes")
    header_len = struct.unpack_from("<I", best, len(MAGIC))[0]
    selected = json.loads(best[len(MAGIC)+4:len(MAGIC)+4+header_len])["mode"]
    result = {"protocol": "forge.texture-fit/0", "role": role, "shape": list(a.shape),
              "color_space": "srgb" if role in COLOR else "linear-data",
              "selected_mode": selected, "encoded_bytes": len(best),
              "encoded_sha256": hashlib.sha256(best).hexdigest(), "source_bytes": len(source_bytes) if source_bytes else None,
              "size_improved": len(best) < len(source_bytes) if source_bytes else None,
              "metadata_locked": metadata_locked,
              "policy": POLICY["color" if role in COLOR else "normal" if role == "normal" else "data"],
              "candidates": candidates,
              "quality": quality(a, decode(best), role), "full_material_verified": False}
    return best, result


def encode_file(path, role):
    path = Path(path)
    with path.open("rb") as f:
        data = f.read(MAX_SOURCE + 1)
    if len(data) > MAX_SOURCE:
        raise ValueError("source image exceeds byte budget")
    a, locked = _read_image(data)
    blob, report = encode(a, role, source_bytes=data, metadata_locked=locked)
    report["source_sha256"] = hashlib.sha256(data).hexdigest()
    return blob, report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("encode")
    e.add_argument("source", type=Path)
    e.add_argument("--role", choices=ROLES, required=True)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--report", type=Path)
    args = p.parse_args(argv)
    try:
        def same(a, b):
            return a.resolve() == b.resolve() or (a.exists() and b.exists() and os.path.samefile(a, b))
        if same(args.source, args.out) or (args.report and
                (same(args.report, args.source) or same(args.report, args.out))):
            raise ValueError("outputs must not overwrite source or each other")
        blob, report = encode_file(args.source, args.role)
        args.out.write_bytes(blob)
        text = json.dumps(report, indent=2, allow_nan=False) + "\n"
        if args.report:
            args.report.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if report["quality"]["passed"] else 1
    except (ValueError, OSError, zlib.error) as exc:
        p.exit(2, f"texture codec: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())

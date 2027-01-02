"""Render, compare with a reference image, score, adjust, repeat.

    python -m forge.fit SCENE.json REFERENCE.png --out fitted.json [--rounds 8] [--json report.json]

FORGE renders the scene from the reference's camera, scores the render against
the reference with the Reality Score image axis (PSNR, SSIM, CIEDE2000), then
solves for what would make it match:
- the sky's radiance, from the reference's background pixels (least squares);
- each material's albedo, per channel, from the pixels it covers, by least
  squares against the light FORGE computed there. Light depends on the other
  surfaces' albedos (light bounces), so the light is re-baked and the solve
  repeated until the score stops improving.

Each round is a closed-form update, not a blind search, so a few rounds are
enough. The camera and the geometry are taken as given; fitting those is a
separate challenge. The loop reports the score and the time of every round.

What this is NOT: proof that FORGE looks real. On a real photo the gate is the
photo match challenge (ENG-002), which stays FAIL until real photos are scored.
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
import time
import zlib
from dataclasses import replace
from pathlib import Path

import numpy as np

from .render.scene import Material, Scene
from .runtime import FastRuntime, bake
from .score.image import linear_to_srgb
from .score.reality import score_image


def srgb_to_linear(x: np.ndarray) -> np.ndarray:
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _read_png(data: bytes) -> np.ndarray:
    """8-bit RGB or RGBA, non-interlaced PNG to (H, W, 3) uint8, no dependencies."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, w = 8, b"", None
    while pos < len(data):
        n, tag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or ctype not in (2, 6) or interlace:
                raise ValueError("only 8-bit RGB/RGBA non-interlaced PNGs are read without ffmpeg")
            ch = 3 if ctype == 2 else 4
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = w * ch
    out = np.zeros((h, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int32)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = np.frombuffer(raw, np.uint8, stride, y * (stride + 1) + 1).astype(np.int32)
        if f == 0:
            cur = line
        elif f == 2:
            cur = (line + prev) & 255
        else:                                    # Sub, Average, Paeth need the left neighbour
            cur = np.zeros(stride, dtype=np.int32)
            for x in range(stride):
                a = cur[x - ch] if x >= ch else 0
                b = prev[x]
                c = prev[x - ch] if x >= ch else 0
                if f == 1:
                    p = a
                elif f == 3:
                    p = (a + b) >> 1
                else:
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    p = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                cur[x] = (line[x] + p) & 255
        out[y] = cur
        prev = cur
    return out.reshape(h, w, ch)[..., :3]


def read_image(path: Path) -> np.ndarray:
    """Any image to linear radiance (H, W, 3): PNGs directly, anything else through ffmpeg."""
    path = Path(path)
    data = path.read_bytes()
    try:
        px = _read_png(data)
    except ValueError:
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "csv=p=0", str(path)],
                               capture_output=True, text=True, check=True).stdout.strip().split(",")
        w, h = int(probe[0]), int(probe[1])
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        px = np.frombuffer(raw, np.uint8)[: w * h * 3].reshape(h, w, 3)
    return srgb_to_linear(px.astype(np.float64) / 255.0)


def _with(scene: Scene, albedos: np.ndarray, sky: np.ndarray) -> Scene:
    mats = [replace(m, albedo=tuple(float(v) for v in a)) for m, a in zip(scene.materials, albedos)]
    return replace(scene, materials=mats, environment=tuple(float(v) for v in sky))


def fit(scene: Scene, reference: np.ndarray, rounds: int = 8, samples: int = 32, tol: float = 0.005,
        fit_sky: bool = True, log=None) -> dict:
    """Fit sky radiance and material albedos so FORGE's render matches `reference`
    (linear, H x W x 3). Returns the best scene and the score of every round."""
    h, w = reference.shape[:2]
    sc = replace(scene, camera=replace(scene.camera, width=w, height=h))
    ref = np.asarray(reference, dtype=np.float64)
    albedo = np.array([m.albedo for m in sc.materials], dtype=np.float64)
    sky = np.asarray(sc.environment, dtype=np.float64)
    rows, best = [], None
    for r in range(rounds + 1):
        t0 = time.perf_counter()
        cur = _with(sc, albedo, sky)
        b = bake(cur, samples=samples, seed=0)    # same seed every round: changes come from the fit, not noise
        img, idx = FastRuntime(cur, b).render(with_ids=True)
        img = img.astype(np.float64)
        ax = score_image(img, ref)
        row = {"round": r, "score": round(100 * ax.score, 2),
               **{k: round(float(v), 4) for k, v in ax.metrics.items()},
               "seconds": round(time.perf_counter() - t0, 3),
               "sky": sky.round(4).tolist(), "albedo": albedo.round(4).tolist()}
        rows.append(row)
        if log:
            log(f"round {r}: Reality image score {row['score']}, dE {row['delta_e2000']}, "
                f"SSIM {row['ssim']}, {row['seconds']} s")
        if best is None or row["score"] > best[0]["score"]:
            best = (row, cur)
        if r == rounds or (r > 0 and row["score"] - rows[-2]["score"] < 100 * tol * 0.01):
            break
        # solve: sky from the background, then each material against the light FORGE computed
        new_sky = sky.copy()
        bg = idx < 0
        if fit_sky and bg.sum() >= 16:
            new_sky = np.maximum(ref[bg].mean(0), 1e-4)
        mat = np.where(idx >= 0, sc.object_material[np.maximum(idx, 0)], -1)
        new_alb = albedo.copy()
        for m in range(len(albedo)):
            px = mat == m
            if px.sum() < 16:
                continue
            light = img[px] / np.maximum(albedo[m], 1e-6) * (new_sky / sky)   # light scales with the sky
            num, den = (light * ref[px]).sum(0), (light * light).sum(0)
            new_alb[m] = np.clip(num / np.maximum(den, 1e-12), 0.0, 0.98)
        albedo, sky = new_alb, new_sky
    row, cur = best
    return {"scene": cur, "best_round": row["round"], "rounds": rows,
            "before": rows[0], "after": row,
            "note": "appearance fit only (sky and albedo); camera and geometry taken as given"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.fit", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", type=Path)
    ap.add_argument("reference", type=Path)
    ap.add_argument("--out", type=Path, help="write the fitted scene here")
    ap.add_argument("--rounds", type=int, default=8)
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    sc = Scene.from_dict(json.loads(a.scene.read_text()))
    r = fit(sc, read_image(a.reference), rounds=a.rounds, samples=a.samples, log=print)
    if a.out:
        from .compile import _scene_to_dict
        a.out.write_text(json.dumps(_scene_to_dict(r["scene"]), indent=2))
    print(f"before {r['before']['score']} (dE {r['before']['delta_e2000']}) -> after {r['after']['score']} "
          f"(dE {r['after']['delta_e2000']}) in {len(r['rounds'])} renders")
    if a.json:
        a.json.write_text(json.dumps({k: v for k, v in r.items() if k != "scene"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

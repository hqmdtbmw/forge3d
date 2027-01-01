"""Movie export from the baked runtime: frames go straight to the encoder.

    python -m forge.movie SCENE.json --seconds 10 --width 640 --height 360 --out movie.mp4

The law's bar is a 1-hour video in about 30 minutes, so movie export has to run
at twice real time or better, encoding included. Three things make that
possible without a GPU:
- the light is already baked, so each frame is one ray per pixel and a lookup;
- frames are independent, so they render in parallel on every CPU core;
- frames are piped to ffmpeg as raw pixels, with no image files in between.
The reported real-time factor is measured on the whole path, from the first
frame rendered to the finished, encoded file on disk.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np


_W = {}


def _init(scene_dict, bake_state):
    from .render.scene import Scene
    from .runtime import FastRuntime
    sc = Scene.from_dict(scene_dict)
    _W["scene"] = sc
    _W["rt"] = FastRuntime(sc, bake_state)


def _frame(args):
    from .compile import orbit_camera
    i, n = args
    sc = _W["scene"]
    return i, _W["rt"].render_srgb8(orbit_camera(sc, 360.0 * i / n)).tobytes()


def export_movie(scene, bake_state, out: Path, seconds: float = 10.0, fps: int = 24,
                 workers: int | None = None, use_native: bool = True) -> dict:
    """Render a turntable of `seconds` at `fps` and encode it. Returns timings."""
    from .compile import _scene_to_dict
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is needed for movie export")
    n = int(round(seconds * fps))
    w, h = scene.camera.width, scene.camera.height
    workers = workers or os.cpu_count() or 1
    t0 = time.perf_counter()
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14",
                            "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    renderer = "python"
    native = None
    if use_native:
        try:
            from .runtime_native import NativeRuntime
            from .runtime import FastRuntime
            native = NativeRuntime(FastRuntime(scene, bake_state))
            renderer = "native"
        except RuntimeError:
            native = None
    if native is not None:   # the C kernel already uses every core for each frame
        from .compile import orbit_camera
        for i in range(n):
            enc.stdin.write(native.render_srgb8(orbit_camera(scene, 360.0 * i / n)).tobytes())
    else:
        with ProcessPoolExecutor(workers, initializer=_init, initargs=(_scene_to_dict(scene), bake_state)) as pool:
            for _, data in pool.map(_frame, [(i, n) for i in range(n)], chunksize=max(1, n // (workers * 4))):
                enc.stdin.write(data)
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    wall = time.perf_counter() - t0
    check = encode_check(scene, bake_state, out, n, w, h, frame=n // 3)
    return {"renderer": renderer, "encode_check": check, "frames": n, "fps": fps, "video_seconds": seconds, "wall_seconds": round(wall, 3),
            "realtime_factor": round(seconds / wall, 2), "workers": workers, "resolution": [w, h],
            "one_hour_video_minutes": round(60 / (seconds / wall), 1), "bytes": out.stat().st_size}


def _srgb8_to_linear(px: np.ndarray) -> np.ndarray:
    c = px.astype(np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encode_check(scene, bake_state, path: Path, n: int, w: int, h: int, frame: int) -> dict:
    """Decode one frame of the finished file and compare it with the frame as
    rendered: proves the encoder's compression is invisible (Delta E <= 1,
    SSIM >= 0.98), so the fast export is not a quality trade."""
    from .compile import orbit_camera
    from .runtime import FastRuntime
    from .score import delta_e2000, ssim
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", f"select=eq(n\\,{frame})",
                          "-vframes", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    decoded = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3)
    src = FastRuntime(scene, bake_state).render_srgb8(orbit_camera(scene, 360.0 * frame / n))
    a, b = _srgb8_to_linear(decoded), _srgb8_to_linear(src)
    q = {"frame": frame, "ssim": round(ssim(a, b), 4), "delta_e2000": round(delta_e2000(a, b), 3)}
    q["invisible"] = q["ssim"] >= 0.98 and q["delta_e2000"] <= 1.0
    return q


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.movie", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", type=Path)
    ap.add_argument("--out", type=Path, default=Path("movie.mp4"))
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--workers", type=int)
    ap.add_argument("--python", action="store_true", help="use the Python runtime instead of the native one")
    a = ap.parse_args(argv)
    from .perfect import perfect
    from .perfect.repair import rebuild
    from .render.scene import Scene
    from .runtime import bake
    from dataclasses import replace
    src = Scene.from_dict(json.loads(a.scene.read_text()))
    small = perfect(rebuild(src, camera=replace(src.camera, width=64, height=max(2, round(64 * a.height / a.width)))))
    sc = rebuild(small.scene, camera=replace(small.scene.camera, width=a.width, height=a.height))
    t = time.perf_counter()
    b = bake(sc, samples=128)
    bake_s = time.perf_counter() - t
    r = export_movie(sc, b, a.out, a.seconds, workers=a.workers, use_native=not a.python)
    print(f"bake {bake_s:.1f} s (once), then {r['frames']} frames at {a.width}x{a.height} encoded in "
          f"{r['wall_seconds']} s ({r['renderer']} renderer, {r['workers']} cores): x{r['realtime_factor']} real time "
          f"(1 h of video in {r['one_hour_video_minutes']} min; target x2)")
    c = r["encode_check"]
    print(f"encoded frame {c['frame']} vs rendered: SSIM {c['ssim']}, Delta E {c['delta_e2000']} -> "
          f"{'invisible' if c['invisible'] else 'VISIBLE'}")
    return 0 if r["realtime_factor"] >= 2.0 and c["invisible"] else 1


if __name__ == "__main__":
    sys.exit(main())

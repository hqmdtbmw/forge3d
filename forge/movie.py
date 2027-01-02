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
from collections import deque
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np


_W = {}


def _init(scene_dict, bake_state):
    from .render.scene import Scene
    from .runtime import FastRuntime
    sc = Scene.from_dict(scene_dict)
    _W["scene"] = sc
    _W["rt"] = FastRuntime(sc, bake_state)


BATCH = 4   # frames per task; at most BATCH * 2 * workers frames are ever held in memory


def _forkserver_available():
    """A forkserver needs Unix sockets. Restricted runtimes may deny them."""
    import multiprocessing as mp
    import socket
    if "forkserver" not in mp.get_all_start_methods() or not hasattr(socket, "AF_UNIX"):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM):
            return True
    except OSError:
        return False


def _frames(args):
    """Render frames [i0, i1) of n; one task per small batch keeps task overhead low."""
    from .compile import orbit_camera
    i0, i1, n = args
    sc = _W["scene"]
    return b"".join(_W["rt"].render_srgb8(orbit_camera(sc, 360.0 * i / n)).tobytes() for i in range(i0, i1))


# Colour: convert RGB to YUV with the BT.709 matrix, exact rounding and full
# chroma interpolation, and tag the file so players convert back with the same
# matrix. ffmpeg's default (BT.601, fast rounding, untagged) alone costs about
# dE 0.9-1.0 before any compression; this brings that floor to ~0.7.
COLOUR_IN = ["-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int"]
COLOUR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
               "-color_range", "tv"]


# H.264 quality. With the colour conversion above, CRF 18 keeps every checked
# frame invisible (dE < 0.9, measured at 320x180 up to 1920x1080) at about half
# the bytes of CRF 14.
CRF = 18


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
                            "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", *COLOUR_IN, "-c:v", "libx264", "-preset", "ultrafast",
                            "-crf", str(CRF), "-pix_fmt", "yuv420p", *COLOUR_TAGS, str(out)], stdin=subprocess.PIPE)
    renderer = "python"
    native = None
    if use_native:
        try:
            from .runtime_native import NativeRuntime
            from .runtime import FastRuntime
            native = NativeRuntime(FastRuntime(scene, bake_state), threads=workers)
            renderer = "native"
        except (RuntimeError, OSError):
            native = None
    if native is not None:   # the C kernel spreads each frame over `workers` threads
        from .compile import orbit_camera
        for i in range(n):
            enc.stdin.write(native.render_srgb8(orbit_camera(scene, 360.0 * i / n)).tobytes())
    else:
        import multiprocessing as mp
        # A forkserver avoids forking a threaded numerical runtime. On
        # socket-restricted hosts, use threads instead of silently abandoning
        # export or falling back to an unsafe fork. Both paths retain the
        # identical bounded, ordered frame stream and pixel renderer.
        import multiprocessing as mp
        import threading
        if _forkserver_available():
            pool_factory = ProcessPoolExecutor(workers, mp_context=mp.get_context("forkserver"),
                initializer=_init, initargs=(_scene_to_dict(scene), bake_state))
            render_batch = _frames
        else:
            from .runtime import FastRuntime
            from .compile import orbit_camera
            local = threading.local()
            def render_batch(bounds):
                if not hasattr(local, "rt"):
                    local.rt = FastRuntime(scene, bake_state)
                i0, i1, count = bounds
                return b"".join(local.rt.render_srgb8(orbit_camera(scene, 360.0 * i / count)).tobytes()
                                for i in range(i0, i1))
            renderer = "python-threads-socket-fallback"
            pool_factory = ThreadPoolExecutor(workers)
        with pool_factory as pool:
            batch, window = BATCH, workers * 2
            pending = deque()
            for i0 in range(0, n, batch):
                pending.append(pool.submit(render_batch, (i0, min(n, i0 + batch), n)))
                if len(pending) >= window:
                    enc.stdin.write(pending.popleft().result())
            while pending:
                enc.stdin.write(pending.popleft().result())
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    wall = time.perf_counter() - t0
    # first, a middle and the last frame: the worst of the three is the result
    checks = [encode_check(scene, bake_state, out, n, w, h, frame=f) for f in sorted({0, n // 3, n - 1})]
    check = max(checks, key=lambda q: q["delta_e2000"])
    check = {**check, "ssim": min(q["ssim"] for q in checks), "frames_checked": [q["frame"] for q in checks],
             "invisible": all(q["invisible"] for q in checks)}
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
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path),
                          "-vf", f"select=eq(n\\,{frame}),scale=in_color_matrix=bt709:in_range=tv:"
                                 "flags=accurate_rnd+full_chroma_int",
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
    ap.add_argument("--json", type=Path, help="write the measured report here")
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
    passed = r["realtime_factor"] >= 2.0 and c["invisible"]
    if a.json:
        a.json.write_text(json.dumps({**r, "bake_seconds": round(bake_s, 3), "resolution": [a.width, a.height],
                                      "out": str(a.out), "passed": passed}, indent=2, default=float))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

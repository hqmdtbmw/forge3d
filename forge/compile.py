"""Universal compile: one FORGE scene, every target, measured.

    python -m forge.compile SCENE.json --out build/ [--targets film,video,runtime]

Every target comes from the same source and passes through the perfection loop
first, so the caller needs no skill. Each target is judged against the film
render (converged path tracing) with the Reality Score image metrics:

- film     converged path-traced still (PNG): the quality reference
- runtime  light baked into the recipe, then one ray per pixel: measures package
           size, frame rate on this machine, and quality vs film; plus a
           degradation table (render fewer pixels for weaker devices) where only
           degradations that stay invisible are allowed
- video    turntable rendered by the runtime from new viewpoints, encoded with
           ffmpeg when available; a frame is checked against a path-traced render
           of the same view, which proves the bake holds off the original camera

Invisible means mean CIEDE2000 <= 1 and SSIM >= 0.98 against the film frame.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from .imageio import write_png
from .perfect import perfect
from .perfect.defects import subject_bounds
from .render import render
from .render.scene import Camera, Scene
from .runtime import BakeUnsupported, bake, bake_bytes, render_baked, save_package
from .score import delta_e2000, psnr, ssim

INVISIBLE_DE = 1.0
INVISIBLE_SSIM = 0.98
SCALES = (1.0, 0.75, 0.5, 0.35, 0.25)


def hardware() -> str:
    cpu = platform.processor() or ""
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    import os
    return f"{cpu or 'unknown CPU'}, {os.cpu_count()} threads, no GPU used, numpy {np.__version__}"


def _quality(img, ref):
    q = {"psnr_db": psnr(img, ref), "ssim": ssim(img, ref), "delta_e2000": delta_e2000(img, ref)}
    q["invisible"] = q["delta_e2000"] <= INVISIBLE_DE and q["ssim"] >= INVISIBLE_SSIM
    return q


def _fps(fn, repeats=5):
    fn()  # warm up
    t0 = time.perf_counter()
    for _ in range(repeats):
        fn()
    return repeats / (time.perf_counter() - t0)


def orbit_camera(scene: Scene, angle_deg: float) -> Camera:
    c = scene.camera
    centre = np.asarray(c.look_at, dtype=np.float64)
    eye = np.asarray(c.position, dtype=np.float64) - centre
    a = np.radians(angle_deg)
    rot = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    return replace(c, position=tuple(centre + rot @ eye))


def compile_scene(scene: Scene, out: Path, targets=("film", "runtime", "video"), film_spp=512,
                  bake_samples=128, frames=48, seed=0) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    report = {"hardware": hardware(), "resolution": [scene.camera.width, scene.camera.height], "targets": {}}
    t0 = time.perf_counter()
    # Repair on a small preview of the same aspect (arrangement, camera, light and
    # materials don't depend on resolution), then compile at full resolution.
    w, h = scene.camera.width, scene.camera.height
    pw = 64
    small = _with_camera(scene, replace(scene.camera, width=pw, height=max(2, round(pw * h / w))))
    res = perfect(small)
    scene = _with_camera(res.scene, replace(res.scene.camera, width=w, height=h))
    report["perfection"] = {"passed": res.passed, "shot_score": round(res.shot_score, 2),
                            "repairs": res.repairs, "remaining": [d.detail for d in res.remaining]}
    report["source_bytes"] = len(json.dumps(_scene_to_dict(scene), separators=(",", ":")).encode())

    t = time.perf_counter()
    film = render(scene, spp=film_spp, seed=seed + 1, pixel_centres=True)
    film_s = time.perf_counter() - t
    if "film" in targets:
        write_png(out / "film.png", film)
    report["targets"]["film"] = {"file": "film.png" if "film" in targets else None, "spp": film_spp,
                                 "seconds": round(film_s, 3)}

    if "runtime" in targets or "video" in targets:
        try:
            t = time.perf_counter()
            b = bake(scene, samples=bake_samples, seed=seed + 2)
            bake_s = time.perf_counter() - t
        except BakeUnsupported as e:
            report["targets"]["runtime"] = {"supported": False, "reason": str(e)}
            b = None
        if b is not None:
            pkg_bytes = save_package(out / "runtime", scene, b)
            frame = render_baked(scene, b)
            write_png(out / "runtime.png", frame)
            rows = []
            for s in SCALES:
                img = render_baked(scene, b, scale=s)
                q = _quality(img, film)
                rows.append({"scale": s, "fps": round(_fps(lambda: render_baked(scene, b, scale=s)), 1),
                             **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in q.items()}})
            allowed = [r for r in rows if r["invisible"]]
            report["targets"]["runtime"] = {
                "supported": True, "bake_bytes": bake_bytes(b), "bake_seconds": round(bake_s, 3),
                "package": "runtime/", "package_bytes": pkg_bytes,
                "quality_vs_film": rows[0], "degradation": rows,
                "fastest_invisible": max(allowed, key=lambda r: r["fps"]) if allowed else None}

            if "video" in targets:
                vdir = out / "frames"
                vdir.mkdir(exist_ok=True)
                t = time.perf_counter()
                for i in range(frames):
                    cam = orbit_camera(scene, 360.0 * i / frames)
                    write_png(vdir / f"{i:04d}.png", render_baked(scene, b, camera=cam))
                vid_s = time.perf_counter() - t
                check_cam = orbit_camera(scene, 135.0)
                pt = render(_with_camera(scene, check_cam),
                            spp=film_spp, seed=seed + 3, pixel_centres=True)
                q = _quality(render_baked(scene, b, camera=check_cam), pt)
                mp4 = None
                if shutil.which("ffmpeg"):
                    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24",
                                        "-i", str(vdir / "%04d.png"), "-pix_fmt", "yuv420p",
                                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", str(out / "turntable.mp4")])
                    mp4 = "turntable.mp4" if r.returncode == 0 else None
                report["targets"]["video"] = {
                    "frames": frames, "seconds": round(vid_s, 3), "file": mp4 or "frames/",
                    "new_view_check": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in q.items()}}
    report["seconds"] = round(time.perf_counter() - t0, 3)
    return report


def _with_camera(scene: Scene, cam: Camera) -> Scene:
    from .perfect.repair import rebuild
    return rebuild(scene, camera=cam)


def _scene_to_dict(scene: Scene) -> dict:
    return {"camera": dict(scene.camera.__dict__), "materials": [{"albedo": list(m.albedo)} for m in scene.materials],
            "spheres": [{"center": list(s.center), "radius": s.radius, "material": s.material} for s in scene.spheres],
            "planes": [{"point": list(p.point), "normal": list(p.normal), "material": p.material} for p in scene.planes],
            "environment": list(scene.environment)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.compile", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", type=Path)
    ap.add_argument("--out", type=Path, default=Path("build"))
    ap.add_argument("--targets", default="film,runtime,video")
    ap.add_argument("--width", type=int, default=160)
    ap.add_argument("--height", type=int, default=120)
    ap.add_argument("--film-spp", type=int, default=512)
    a = ap.parse_args(argv)
    sc = Scene.from_dict(json.loads(a.scene.read_text()))
    sc.camera.width, sc.camera.height = a.width, a.height
    rep = compile_scene(sc, a.out, tuple(a.targets.split(",")), film_spp=a.film_spp)
    (a.out / "report.json").write_text(json.dumps(rep, indent=2, default=float))
    rt = rep["targets"].get("runtime", {})
    print(f"hardware: {rep['hardware']}")
    print(f"source recipe: {rep['source_bytes']:,} bytes; perfection gate "
          f"{'passed' if rep['perfection']['passed'] else 'FAILED'} ({rep['perfection']['shot_score']})")
    print(f"film: {rep['targets']['film']['spp']} spp in {rep['targets']['film']['seconds']} s")
    if rt.get("supported"):
        q = rt["quality_vs_film"]
        print(f"runtime: package {rt['package_bytes']:,} bytes, {q['fps']} fps at {a.width}x{a.height}, "
              f"vs film SSIM {q['ssim']}, Delta E {q['delta_e2000']} -> {'invisible' if q['invisible'] else 'VISIBLE'}")
        for r in rt["degradation"]:
            print(f"  scale {r['scale']:<5} {r['fps']:>7} fps  SSIM {r['ssim']:<7} Delta E {r['delta_e2000']:<7} "
                  f"{'invisible' if r['invisible'] else 'visible: not allowed'}")
    elif rt:
        print(f"runtime: not supported yet: {rt['reason']}")
    v = rep["targets"].get("video")
    if v:
        c = v["new_view_check"]
        print(f"video: {v['frames']} frames -> {v['file']}; unseen view vs path tracing SSIM {c['ssim']}, "
              f"Delta E {c['delta_e2000']} -> {'invisible' if c['invisible'] else 'VISIBLE'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

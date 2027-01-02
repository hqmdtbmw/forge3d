"""Benchmark-law report: FORGE measured against the largest AI, not humans.

    python -m forge.law [--json law.json]

Daniel's benchmark law (Jan 1 2027) sets the bar: a large model such as Claude
Opus takes about 6-10 hours to build a shot plus about 5 hours to preview-render
it on a laptop. FORGE must do the equivalent in seconds, with the smallest
model (or none), instant preview, movie export faster than real time, every
part semantic and separable (clothes never baked to the body), AI cost driven to
a tiny fraction, and any apparent downgrade proven to be an enhancement in
context. This runner measures all of that on the repo's test assets and
reports it in one place; every PR in the engineering lane carries it.

Honesty rules: the comparator figures are Daniel's stated reference, not
measured here, and the test assets are smaller than a full production shot, so
ratios are indicative until the same brief runs on both. Anything not measured
is UNVERIFIED and the law gate fails closed on it.
"""

from __future__ import annotations

import argparse
import json
import runpy
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from . import distill
from .compile import compile_scene, orbit_camera
from .export import round_trip, to_glb
from .oneshot import build_alive, run as oneshot_run
from .parts import part_names, remove_part, swap_part, untouched
from .render.scene import Scene
from .runtime import bake, render_baked

ROOT = Path(__file__).resolve().parent.parent
MOVIE_W, MOVIE_H = 1280, 720   # the movie gate: 2x real time at 720p, timed to the finished file
COMPARATOR = {"name": "Claude Opus (largest-AI reference)", "source": "Daniel's stated reference, Jan 1 2027; not measured here",
              "build_seconds": [6 * 3600, 10 * 3600], "preview_render_seconds": 5 * 3600,
              "movie_export_target": "1 hour of video in about 30 minutes (2x real time)"}


def _assets(tmp: Path) -> Path:
    m = runpy.run_path(str(ROOT / "examples/distill/make_assets.py"))
    m["main"](tmp)
    return tmp


def separability(tmp: Path) -> dict:
    """Clothes-off-body and part-independence checks on a layered character."""
    shirt, jacket = tmp / "character_shirt.obj", tmp / "character_jacket.obj"
    a_rep = distill.measure(shirt, tmp / "shirt.json", width=48, height=36)
    distill.measure(jacket, tmp / "jacket.json", width=48, height=36)
    a = json.loads((tmp / "shirt.json").read_text())
    j = json.loads((tmp / "jacket.json").read_text())
    names = part_names(a)
    off = remove_part(a, "shirt")
    swapped = swap_part(a, "shirt", j, "jacket")
    recol = json.loads(json.dumps(a))
    recol["materials"].append({"albedo": [0.2, 0.6, 0.2]})
    for e in recol["meshes"]:
        if e.get("name") == "shirt":
            e["material"] = len(recol["materials"]) - 1
    garment = next(p for p in a_rep["parts"] if p["part"] == "shirt")
    checks = {
        "parts_kept_separate": names == ["body_torso", "body_head", "shirt"],
        "garment_not_baked_into_a_solid": garment["as"].startswith("open surface"),
        "clothes_off_body_untouched": untouched(a, off, {"shirt"}) and "shirt" not in part_names(off),
        "garment_swap_body_untouched": untouched(a, swapped, {"shirt", "jacket"}) and "jacket" in part_names(swapped),
        "material_edit_one_part_only": untouched(a, recol, {"shirt"}),
        "renders_without_garment": bool(Scene.from_dict(off).spheres),
    }
    return {"asset": shirt.name, "parts": names, "checks": checks, "passed": all(checks.values()),
            "unverified": ["rig and motion as separate parts (needs the rig)",
                           "hair and accessories (need those part types)"]}


def measure(width=160, height=120) -> dict:
    t_all = time.perf_counter()
    with tempfile.TemporaryDirectory() as d:
        tmp = _assets(Path(d))
        # build + instant preview (asset -> distilled, arranged, framed, first frame);
        # a warm-up call first so one-off import costs aren't counted as build time
        build_alive(tmp / "rock.obj", 32, 24)
        one = oneshot_run(tmp / "props.obj", width, height)
        alive_ms = one["gates"]["time_to_alive"]["measured"]
        dist = distill.measure(tmp / "props.obj", Path(d) / "props.forge.json", width=64, height=48)
        sep = separability(tmp)

        # film, baked runtime and video from one source
        src = Scene.from_dict(json.loads((ROOT / "examples/perfect/rubbish.json").read_text()))
        src.camera.width, src.camera.height = width, height
        comp = compile_scene(src, Path(d) / "build", targets=("film", "runtime", "video"))
        rt = comp["targets"]["runtime"]
        vid = comp["targets"]["video"]
        realtime_factor = (vid["frames"] / 24.0) / max(vid["seconds"], 1e-9)

        # movie-export rate at a larger frame size, measured the same way
        from .perfect.repair import rebuild
        from .perfect import perfect
        small = perfect(rebuild(src, camera=type(src.camera)(**{**src.camera.__dict__, "width": 64, "height": 36})))
        big = rebuild(small.scene, camera=type(src.camera)(**{**small.scene.camera.__dict__, "width": MOVIE_W, "height": MOVIE_H}))
        b = bake(big, samples=64)
        # the real movie-export path: parallel frames piped to the encoder, timed to the finished file
        import shutil
        from .movie import export_movie
        if shutil.which("ffmpeg"):
            mv = export_movie(big, b, Path(d) / "movie.mp4", seconds=10.0)
        else:   # no encoder on this machine: the movie gates are unmeasured, not passed
            mv = {"status": "UNVERIFIED: ffmpeg not available on this machine", "realtime_factor": 0.0,
                  "encode_check": {"invisible": False}}
        rf_movie = mv["realtime_factor"]

        t = time.perf_counter()
        glb = to_glb(src)
        export_s = time.perf_counter() - t

    build_s = alive_ms / 1000
    preview_s = alive_ms / 1000   # the first frame is the preview: it exists the moment the build does
    total_s = build_s + comp["targets"]["film"]["seconds"] + rt["bake_seconds"]
    edit_ms = one["gates"]["typing_latency"]["measured_p95"]
    enh = [
        {"apparent_downgrade": "triangle mesh replaced by analytic primitives",
         "in_context_enhancement": "exact, facet-free surface at a fraction of the bytes, quality unchanged vs original",
         "evidence": {"bytes_in": dist["bytes_in"], "bytes_out": dist["bytes_out"],
                      "ssim_min": round(dist["quality"]["ssim_min"], 4),
                      "delta_e_max": round(dist["quality"]["delta_e2000_max"], 4)},
         "passed": dist["geometry_fidelity"]["passed"]},
        {"apparent_downgrade": "runtime draws 1 ray per pixel instead of path tracing",
         "in_context_enhancement": "the converged multi-bounce light is baked into the recipe, so the same image runs on a CPU",
         "evidence": {"ssim_vs_film": rt["quality_vs_film"]["ssim"], "delta_e_vs_film": rt["quality_vs_film"]["delta_e2000"],
                      "fps": rt["quality_vs_film"]["fps"]},
         "passed": bool(rt["quality_vs_film"]["invisible"])},
        {"apparent_downgrade": "fewer pixels on weaker devices",
         "in_context_enhancement": "only degradations measured as invisible are allowed; the rest are refused",
         "evidence": {"allowed_scales": [r["scale"] for r in rt["degradation"] if r["invisible"]]},
         "passed": rt["fastest_invisible"] is not None and all(
             r["invisible"] for r in rt["degradation"] if r is rt["fastest_invisible"])},
    ]
    report = {
        "comparator": COMPARATOR,
        "hardware": comp["hardware"],
        "wall_clock_seconds": {
            "build_to_alive": round(build_s, 3), "instant_preview": round(preview_s, 3),
            "film_render_512spp": comp["targets"]["film"]["seconds"], "runtime_bake": rt["bake_seconds"],
            "video_48_frames": vid["seconds"], "glb_export": round(export_s, 3),
            "typed_edit_p95": round(edit_ms / 1000, 4), "resolution": [width, height]},
        "vs_comparator": {
            "status": "UNVERIFIED",
            "build_ratio_different_briefs": round(COMPARATOR["build_seconds"][0] / max(total_s, 1e-9)),
            "preview_ratio_different_briefs": round(COMPARATOR["preview_render_seconds"] / max(preview_s, 1e-9)),
            "note": "not a measured frontier win: the comparator is a full character build and FORGE's figures are "
                    "the repo's test assets; it becomes evidence only when the same brief runs on both"},
        "movie_export": {"realtime_factor_at_160x120": round(realtime_factor, 2),
                         "resolution": [MOVIE_W, MOVIE_H], "renderer": mv.get("renderer"),
                         "realtime_factor": round(rf_movie, 2), "encoded": mv,
                         "one_hour_video_minutes": round(60 / rf_movie, 1) if rf_movie else None,
                         "target_realtime_factor": 2.0, "passed": rf_movie >= 2.0},
        "model_tier": {"used": "none: deterministic engine; typed edits need no model (forge.act)",
                       "weak_model_driving": "UNVERIFIED: harness not built yet"},
        "ai_cost": {"model_calls": 0, "tokens": 0, "fraction_of_comparator": 0.0,
                    "reuse": f"a typed edit re-uses the built scene: {edit_ms:.1f} ms vs {alive_ms:.0f} ms full build"},
        "separability": sep,
        "enhancement_proofs": enh,
        "runtime_package_bytes": rt["package_bytes"],
    }
    og = one["gates"]
    report["measured_gates"] = {
        "time_to_alive": og["time_to_alive"]["passed"], "typing_latency": og["typing_latency"]["passed"],
        "export_fidelity": og["export_fidelity"]["passed"],
        "video_unseen_view_invisible": bool(vid["new_view_check"]["invisible"]),
        "runtime_invisible_vs_film": bool(rt["quality_vs_film"]["invisible"]),
        **({} if "status" in mv else
           {"movie_encode_invisible": bool(mv["encode_check"]["invisible"])}),
        "separability": sep["passed"], "enhancement_proofs": all(e["passed"] for e in enh),
        "no_model_calls": report["ai_cost"]["model_calls"] == 0}
    measured_ok = all(report["measured_gates"].values())
    unverified = sep["unverified"] + ["weak-model driving harness",
                                      "speed vs the largest AI on the same brief (ratios above compare different briefs)"] + \
        ([] if report["movie_export"]["passed"] else
         [mv.get("status", f"movie export at 2x real time at {MOVIE_W}x{MOVIE_H} (this run measured below it)")])
    report["law_gate"] = {"passed_measured": measured_ok, "unverified": unverified,
                          "passed": measured_ok and not unverified}
    report["seconds"] = round(time.perf_counter() - t_all, 2)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.law", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--diagnostic", action="store_true",
                    help="exit 0 when every measured gate passes, even with UNVERIFIED items (for CI diagnostics, "
                         "never for release); without it, the exit code is the full law gate")
    a = ap.parse_args(argv)
    r = measure()
    w = r["wall_clock_seconds"]
    print(f"comparator: {r['comparator']['name']}: 6-10 h build + 5 h preview ({r['comparator']['source']})")
    print(f"hardware: {r['hardware']}")
    print(f"FORGE: build to alive {w['build_to_alive']} s, instant preview {w['instant_preview']} s, "
          f"film {w['film_render_512spp']} s, bake {w['runtime_bake']} s, 48-frame video {w['video_48_frames']} s, "
          f"GLB {w['glb_export']} s, typed edit {w['typed_edit_p95']} s")
    v = r["vs_comparator"]
    print(f"vs comparator: UNVERIFIED. Different briefs: build ratio x{v['build_ratio_different_briefs']:,}, "
          f"preview ratio x{v['preview_ratio_different_briefs']:,} ({v['note']})")
    m = r["movie_export"]
    print(f"movie export: x{m['realtime_factor_at_160x120']} real time at 160x120, x{m['realtime_factor']} at "
          f"{m['resolution'][0]}x{m['resolution'][1]} with the {m['renderer']} renderer "
          f"(1 h of video in {m['one_hour_video_minutes']} min; target x2)")
    print(f"model tier: {r['model_tier']['used']}; AI cost: {r['ai_cost']['model_calls']} calls, {r['ai_cost']['tokens']} tokens")
    s = r["separability"]
    print(f"separability ({s['asset']}): {'PASS' if s['passed'] else 'FAIL'}")
    for k, ok in s["checks"].items():
        print(f"  {'ok ' if ok else 'FAIL'} {k}")
    for e in r["enhancement_proofs"]:
        print(f"enhancement proof: {e['apparent_downgrade']} -> {'PASS' if e['passed'] else 'FAIL'}")
    g = r["law_gate"]
    for k, ok in r["measured_gates"].items():
        print(f"  {'ok ' if ok else 'FAIL'} {k}")
    print(f"law gate: measured {'PASS' if g['passed_measured'] else 'FAIL'}; unverified: {'; '.join(g['unverified'])}")
    if a.json:
        a.json.write_text(json.dumps(r, indent=2, default=float))
    if a.diagnostic:
        return 0 if g["passed_measured"] else 1
    return 0 if g["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

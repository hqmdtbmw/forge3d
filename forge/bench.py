"""Reality benchmark runner.

    python -m forge.bench                      # run built-in baselines on every scene
    python -m forge.bench --scene sphere-drop  # one scene
    python -m forge.bench score --scene sphere-drop --candidate out.csv --run "my_solver out.csv"
                                               # run any solver and time it here (preferred)
    python -m forge.bench score --scene sphere-drop --candidate out.csv --seconds 0.4
                                               # or give a self-reported time; with
                                               # neither, timing is marked unverified

Candidates: renders as .npy (H, W, 3) linear radiance; trajectories as .csv
with columns t, x1, y1, z1, x2, ... (header optional). Any tool, any language.
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from .physics import Body, simulate_event_driven, simulate_naive_euler
from .reference import furnace_reference
from .reference.collide import cradle_reference, midair_collision_reference
from .reference.drop import bouncing_sphere_reference
from .render import Scene, render
from .score import combine, score_cost, score_image, score_trajectory

SCENES_DIR = Path(__file__).resolve().parent / "scenes"  # packaged with forge


def load_manifests(scenes_dir: Path = SCENES_DIR) -> dict:
    out = {}
    for p in sorted(scenes_dir.glob("*.json")):
        m = json.loads(p.read_text())
        for key in ("id", "kind", "reference", "budget_seconds"):
            if key not in m:
                raise ValueError(f"{p.name}: missing '{key}'")
        if m["kind"] not in ("render", "trajectory"):
            raise ValueError(f"{p.name}: unknown kind {m['kind']!r}")
        out[m["id"]] = m
    if not out:
        raise FileNotFoundError(f"no scene manifests found in {scenes_dir}")
    return out


def reference_for(m: dict) -> np.ndarray:
    ref = m["reference"]
    if ref["type"] == "analytic-furnace":
        return furnace_reference(Scene.from_dict(m["scene"]))
    if ref["type"] == "analytic-bounce":
        cols = [None]
        for b in m["bodies"]:
            x, y, z = b["position"]
            tr = bouncing_sphere_reference(h0=y, radius=b["radius"], e=b["restitution"], g=m["g"],
                                           duration=m["duration"], rate_hz=m["rate_hz"], x=x, z=z)
            cols[0] = tr[:, :1]
            cols.append(tr[:, 1:])
        return np.hstack(cols)
    if ref["type"] == "analytic-midair-collision":
        return midair_collision_reference(m["bodies"][0], m["bodies"][1], m["g"], m["duration"], m["rate_hz"])
    if ref["type"] == "analytic-cradle":
        return cradle_reference(m["bodies"], m["duration"], m["rate_hz"])
    if ref["type"] == "file":
        return load_candidate(Path(ref["path"]))
    raise ValueError(f"unknown reference type {ref['type']!r}")


def load_candidate(path: Path) -> np.ndarray:
    if path.suffix == ".npy":
        return np.load(path, allow_pickle=False)
    if path.suffix == ".csv":
        first = path.read_text().splitlines()[:1]
        skip = 0
        if first:
            try:
                [float(v) for v in first[0].split(",")]
            except ValueError:
                skip = 1  # a header row, e.g. "t,x,y,z"; 1e-05 still parses as data
        return np.loadtxt(path, delimiter=",", skiprows=skip, ndmin=2)
    raise ValueError(f"unsupported candidate file {path.suffix!r} (use .npy or .csv)")


def score_candidate(m: dict, candidate: np.ndarray, seconds: float | None, reference: np.ndarray | None = None):
    reference = reference_for(m) if reference is None else reference
    s = m.get("score", {})
    if m["kind"] == "render":
        axis = score_image(candidate, reference, s.get("gates"))
    else:
        radii = [b["radius"] for b in m["bodies"]]
        axis = score_trajectory(candidate, reference, radii, s.get("length_scale", max(radii)), s.get("gates"))
    return combine(m["id"], [axis, score_cost(seconds, m["budget_seconds"])], s.get("weights"))


def baselines(m: dict) -> dict:
    """Built-in solvers/renderers to score on a scene: name -> callable()."""
    if m["kind"] == "render":
        sc = Scene.from_dict(m["scene"])
        b = m.get("baseline", {})
        return {"pathtracer": lambda: render(sc, spp=b.get("spp", 64), seed=b.get("seed", 0), pixel_centres=True)}
    bodies = [Body(tuple(b["position"]), b["radius"], tuple(b.get("velocity", (0, 0, 0))), b["restitution"])
              for b in m["bodies"]]
    kw = dict(duration=m["duration"], rate_hz=m["rate_hz"], g=m["g"])
    return {"event-driven": lambda: simulate_event_driven(bodies, **kw),
            "naive-euler": lambda: simulate_naive_euler(bodies, **kw)}


def run(scene_ids: list[str] | None = None) -> list[dict]:
    manifests = load_manifests()
    ids = scene_ids or list(manifests)
    results = []
    for sid in ids:
        if sid not in manifests:
            raise SystemExit(f"unknown scene {sid!r}; have: {', '.join(manifests)}")
        m = manifests[sid]
        ref = reference_for(m)
        for name, fn in baselines(m).items():
            t0 = time.perf_counter()
            out = fn()
            dt = time.perf_counter() - t0
            rep = score_candidate(m, out, dt, ref).to_dict()
            rep["solver"] = name
            results.append(rep)
    return results


def run_timed(cmd: list[str]) -> float:
    """Run a candidate's command as a child process and return its wall time.
    The harness measures, so the cost axis doesn't depend on the candidate's word."""
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, check=False)
    dt = time.perf_counter() - t0
    if proc.returncode != 0:
        raise SystemExit(f"candidate command failed with exit code {proc.returncode}")
    return dt


def _fmt(rep: dict) -> str:
    axes = {a["axis"]: a for a in rep["axes"]}
    main = axes.get("image") or axes.get("physics")
    key = {k: (f"{v:.3g}" if isinstance(v, float) else v) for k, v in main["metrics"].items()}
    failed = [g for a in rep["axes"] for g, ok in a["gates"].items() if not ok]
    status = "PASS" if rep["passed"] else "FAIL (" + ", ".join(failed) + ")"
    secs = axes["cost"]["metrics"]["seconds"]
    when = f"{secs:.3f}s" if secs is not None else "untimed"
    return (f"{rep['scene']:<28} {rep['solver']:<13} {rep['reality_score']:>6.1f}  {status:<34} "
            f"{when:<7} {key}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="forge.bench", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="run", choices=["run", "score", "list"])
    ap.add_argument("--scene", action="append", help="scene id (repeatable)")
    ap.add_argument("--candidate", type=Path, help="score: .npy render or .csv trajectory")
    ap.add_argument("--seconds", type=float, default=None,
                    help="score: self-reported wall time; omitted means timing is unverified")
    ap.add_argument("--run", help="score: command that writes --candidate; the harness times it end to end")
    ap.add_argument("--json", type=Path, help="write the full report here")
    a = ap.parse_args(argv)

    if a.command == "list":
        for sid, m in load_manifests().items():
            print(f"{sid:<28} {m['kind']:<10} {m.get('description', '')}")
        return 0
    if a.command == "score":
        if not a.scene or len(a.scene) != 1 or not a.candidate:
            ap.error("score needs exactly one --scene and a --candidate")
        if a.run and a.seconds is not None:
            ap.error("give --run or --seconds, not both")
        if a.seconds is not None and (not math.isfinite(a.seconds) or a.seconds < 0):
            ap.error("--seconds must be a finite, non-negative number")
        m = load_manifests()[a.scene[0]]
        seconds = a.seconds
        if a.run:
            seconds = run_timed(shlex.split(a.run))
        rep = score_candidate(m, load_candidate(a.candidate), seconds).to_dict()
        rep["timing"] = "measured" if a.run else ("self-reported" if a.seconds is not None else "unverified")
        rep["solver"] = a.candidate.name
        results = [rep]
    else:
        results = run(a.scene)
    print(f"{'scene':<28} {'solver':<13} {'score':>6}  {'gates':<34} time    key metrics")
    for r in results:
        print(_fmt(r))
    if a.json:
        a.json.write_text(json.dumps(results, indent=2, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())

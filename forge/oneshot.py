"""One-shot gate: upload -> alive, typed edits -> instant, export -> faithful.

    python -m forge.oneshot ASSET.obj [--json report.json]

The law: someone hands an agent the repo and a reference, says "make it 3D,
alive, exactly perfect", and it is right the first time, in under a second,
driven by any model, even a weak or blind one, because the engine carries the
vision and the physics. This runner measures the parts that exist today and
reports the rest as UNVERIFIED, which counts as a fail. Nothing is assumed.

Measured now:
- time_to_alive_ms: foreign asset -> distilled, arranged, framed, first frame
- typing_latency_ms: typed adjustment -> physically valid scene -> visible frame
- export_fidelity: GLB round trip vs source (SSIM, Delta E, colours)
Unverified until their inputs exist (see docs/one-shot.md):
- identity_vs_reference: needs the character reference and an independent scorer
- animation_defects: measured on the engine's procedural biped (walk and jump
  must have 0 defects, and every typical-pipeline baseline must be caught)
- character_rig_binding: needs this character's mesh skinned to the rig
- weak_model_one_shot: needs a harness where a small model drives forge.act
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from . import distill
from .act import ActionError, timed_apply
from .export import round_trip, to_glb
from .perfect import repair as R
from .render.preview import shade
from .render.scene import Camera, Scene

GATES = {"time_to_alive_ms": 1000.0, "typing_latency_p95_ms": 100.0}
EDITS = ["make the big ball red", "move the small ball left 0.2", "ball 1 bigger", "add a blue ball",
         "remove the blue ball", "brighter", "make all grey", "move ball 1 right"]


def build_alive(asset: Path, width=160, height=120):
    """Asset -> arranged, framed scene and its first frame, with timings."""
    t0 = time.perf_counter()
    parts = distill.load_obj(asset)
    sd, records = distill.distill(parts)
    t_distill = time.perf_counter() - t0
    sc = Scene.from_dict(sd)
    sc = R.rebuild(sc, camera=Camera(width=width, height=height))
    for fix in (R.add_ground, R.fix_materials, R.settle, R.auto_camera):
        sc, _ = fix(sc)
    frame = shade(sc)
    return sc, frame, records, t_distill * 1000, (time.perf_counter() - t0) * 1000


def run(asset: Path, width=160, height=120) -> dict:
    sc, frame, records, distill_ms, alive_ms = build_alive(asset, width, height)
    from .perfect.defects import detect_camera, subject_mask
    visible = bool(subject_mask(sc).any())
    framing = [d.detail for d in detect_camera(sc)]
    lat, log = [], []
    for e in EDITS:
        try:
            sc2, _, msg, ms = timed_apply(sc, e)
            sc = sc2
            lat.append(ms)
            log.append({"typed": e, "did": msg, "ms": round(ms, 2)})
        except ActionError as err:
            log.append({"typed": e, "refused": str(err)})
    glb = to_glb(sc)
    ex = round_trip(sc, glb, width=96, height=72)
    p95 = float(np.percentile(lat, 95)) if lat else float("inf")
    gates = {
        "time_to_alive": {"measured": round(alive_ms, 1), "limit_ms": GATES["time_to_alive_ms"],
                          "subject_visible": visible, "framing_defects": framing,
                          "passed": alive_ms <= GATES["time_to_alive_ms"] and visible and not framing},
        "typing_latency": {"measured_p95": round(p95, 2), "limit_ms": GATES["typing_latency_p95_ms"],
                           "passed": p95 <= GATES["typing_latency_p95_ms"] and len(lat) == len(EDITS)},
        "export_fidelity": {"ssim": round(ex["ssim"], 4), "delta_e2000": round(ex["delta_e2000"], 3),
                            "glb_bytes": ex["bytes"], "passed": ex["passed"]},
        "identity_vs_reference": {"status": "UNVERIFIED", "passed": False,
                                  "needs": "the character reference image and an independent identity scorer"},
        "animation_defects": _animation_gate(),
        "character_rig_binding": _binding_gate(),
        "weak_model_one_shot": {"status": "UNVERIFIED", "passed": False,
                                "needs": "a harness where a small model drives forge.act from the brief"},
    }
    return {"asset": asset.name, "parts": [{"part": r["part"], "as": r["as"]} for r in records],
            "distill_ms": round(distill_ms, 1), "gates": gates, "edits": log,
            "one_shot_passed": all(g["passed"] for g in gates.values())}


def _binding_gate() -> dict:
    """Binding works and is measured on the engine's mannequin; this character's own
    mesh is still unverified (the one-shot input here is not a character)."""
    from .animate.motion import jump, walk
    from .animate.skeleton import Biped
    from .animate.skin import bind, mannequin, surface_report
    b = Biped()
    bd = bind(mannequin(b), b)
    reps = [surface_report(bd, m, every=4) for m in (walk(b), jump(b))]
    return {"status": "UNVERIFIED", "passed": False,
            "needs": "this character's own mesh (the reference character) bound the same way",
            "measured_on_mannequin": {r["motion"]: r["defect_frames"] for r in reps},
            "mannequin_passed": all(r["passed"] for r in reps)}


def _animation_gate() -> dict:
    """Walk and jump from forge.animate with zero defects, and each defective baseline caught."""
    import time as _time
    from .animate.defects import report
    from .animate.motion import BASELINES, baseline, jump, walk
    t0 = _time.perf_counter()
    clean = [walk(), jump()]
    gen_ms = (_time.perf_counter() - t0) * 1000
    reps = [report(m) for m in clean]
    caught = {k: not report(baseline(k))["passed"] for k in BASELINES}
    return {"measured_on": "the engine's procedural biped (not yet this character's mesh)",
            "walk_defects": reps[0]["defects"], "jump_defects": reps[1]["defects"],
            "generate_ms": round(gen_ms, 1), "baselines_caught": caught,
            "passed": all(r["passed"] for r in reps) and all(caught.values())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.oneshot", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("asset", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--diagnostic", action="store_true",
                    help="exit 0 when every measured gate passes, leaving unverified gates out")
    a = ap.parse_args(argv)
    rep = run(a.asset)
    for name, g in rep["gates"].items():
        if g.get("status") == "UNVERIFIED":
            print(f"  UNVERIFIED  {name}: needs {g['needs']}")
        else:
            detail = {k: v for k, v in g.items() if k != "passed"}
            print(f"  {'PASS' if g['passed'] else 'FAIL':<10}  {name}: {detail}")
    print(f"one-shot gate: {'PASS' if rep['one_shot_passed'] else 'NOT YET (unverified gates count as fails)'}")
    if a.json:
        a.json.write_text(json.dumps(rep, indent=2, default=float))
    if a.diagnostic:   # unverified gates are reported, not passed
        return 0 if all(g["passed"] for g in rep["gates"].values() if g.get("status") != "UNVERIFIED") else 1
    return 0 if rep["one_shot_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

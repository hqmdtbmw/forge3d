"""python -m forge.animate: check the engine's walk and jump for defects, and prove
every detector catches the mistake it exists for. Exits 0 only if the walk and
jump have zero defects and every defective baseline is caught."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .defects import report
from .motion import BASELINES, baseline, jump, walk


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.animate", description=__doc__)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--glb", type=Path, help="also write the mannequin walking and jumping as an animated GLB")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    clean = [walk(), jump()]
    gen_ms = (time.perf_counter() - t0) * 1000
    out = {"generate_ms": round(gen_ms, 1), "clean": [report(m) for m in clean], "baselines": {}}
    for r in out["clean"]:
        print(f"{r['motion']:<22} {r['seconds']:>4} s  defects {r['defects']}  {'PASS' if r['passed'] else 'FAIL'}")
    ok = all(r["passed"] for r in out["clean"])
    for k in BASELINES:
        r = report(baseline(k))
        out["baselines"][k] = r
        caught = not r["passed"]
        ok &= caught
        print(f"baseline {r['motion']:<22} {'caught' if caught else 'MISSED'}: {r['defect_frames_by_kind']}")
    from .skeleton import Biped
    from .skin import bind, mannequin, surface_report
    b = Biped()
    bd = bind(mannequin(b), b)
    out["mannequin"] = [surface_report(bd, m) for m in clean]
    for r in out["mannequin"]:
        print(f"mannequin {r['motion']:<12} surface defects {r['defect_frames']}  {'PASS' if r['passed'] else 'FAIL'}")
        ok &= r["passed"]
    if a.glb:
        from .glb import round_trip, to_animated_glb
        glb = to_animated_glb(bd, clean, {"shirt": (0.15, 0.35, 0.7)})
        a.glb.write_bytes(glb)
        rt = round_trip(glb, bd, clean)
        out["glb"] = rt
        ok &= rt["passed"]
        print(f"animated GLB {a.glb.name}: {rt['bytes']:,} bytes, animations {rt['animations']}, "
              f"{len(rt['parts'])} separate parts, largest vertex error {rt['max_vertex_error_m']:.1e} m "
              f"{'PASS' if rt['passed'] else 'FAIL'}")
    print(f"walk + jump generated in {gen_ms:.1f} ms; gate {'PASS' if ok else 'FAIL'}")
    if a.json:
        a.json.write_text(json.dumps(out, indent=2, default=float))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

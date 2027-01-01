"""python -m forge.perfect SCENE.json [--out shot.png] [--json report.json] [--budget 60]"""

import argparse
import json
import sys
from pathlib import Path

from ..imageio import write_png
from ..render.scene import Scene
from .loop import perfect


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="forge.perfect", description="Repair and render any scene to the perfection gate.")
    ap.add_argument("scene", type=Path)
    ap.add_argument("--out", type=Path, help="write the finished shot as PNG")
    ap.add_argument("--json", type=Path, help="write the full report as JSON")
    ap.add_argument("--budget", type=float, default=60.0, help="seconds")
    ap.add_argument("--keep-camera", action="store_true", help="lock the scene's camera as a creative choice: never moved; the shot fails if it can't meet the gate")
    a = ap.parse_args(argv)
    data = json.loads(a.scene.read_text())
    res = perfect(Scene.from_dict(data), budget_seconds=a.budget, keep_camera=a.keep_camera)
    rep = res.to_dict()
    print(f"{'PASS' if res.passed else 'FAIL'}  shot score {rep['shot_score']}  ({res.spp} spp, {rep['seconds']} s)")
    print(f"found {len(res.defects_found)} defects:")
    for d in res.defects_found:
        print(f"  - {d.detail}")
    print("repairs:")
    for r in res.repairs:
        print(f"  - {r}")
    for d in res.remaining:
        print(f"  STILL WRONG: {d.detail}")
    if a.out:
        write_png(a.out, res.image)
    if a.json:
        a.json.write_text(json.dumps(rep, indent=2, default=float))
    return 0 if res.passed else 1


if __name__ == "__main__":
    sys.exit(main())

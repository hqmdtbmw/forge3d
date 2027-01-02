"""Run a nonvisual Blender integration regression, never a realism proof."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import platform
import sys
import time

from .blender_adapter import apply_actions, execute, plan_scene
from .reference_verifier import repair_loop
from .scenegraph import canonical, compile_graph


def measure(scene,blender):
    graph=compile_graph(Path(scene).read_text(encoding="utf-8"))
    if "ball" not in graph.nodes or graph.nodes["ball"].kind!="sphere":
        raise ValueError("study expects the repository semantic-scene fixture")
    with tempfile.TemporaryDirectory(prefix="forge-blender-study-") as td:
        root=Path(td)
        receipt=execute(graph,root/"baseline",blender=blender,width=64,height=48,samples=4)
        changed=apply_actions(graph,{"protocol":"forge.blender-edit/1","source_hash":graph.source_hash,
            "actions":[{"op":"solid.set","id":"ball","params":{"radius":.03}}]}).graph
        patch={"op":"set","node":"ball","path":["params","radius"],"value":
               graph.nodes["ball"].spec()["params"]["radius"]}
        started=time.perf_counter()
        loop=repair_loop(changed,root/"baseline/render.png",root/"loop",blender=blender,samples=4,
                         candidates=[{"source_hash":changed.source_hash,"patches":[patch]}],
                         limits={"max_rmse":0,"min_ssim":1,"max_delta_e":0})
        loop_seconds=time.perf_counter()-started
        if (not receipt["structural_pass"] or not loop["passed"] or
                len(loop["runs"])!=2 or loop["runs"][0]["passed"]):
            raise ValueError("Blender diagnostic did not reject and repair the perturbation")
        return {"protocol":"forge.blender-regression-study/1","source_hash":graph.source_hash,
            "blender_version":receipt["blender_version"],"worker_sha256":receipt["worker_sha256"],
            "resolution":[64,48],"samples":4,"source":"repository analytic CSG regression fixture",
            "structural_pass":receipt["structural_pass"],
            "blender_geometry":receipt["geometry_probes"],
            "independent_glb_geometry":receipt["glb_verification"],
            "vertical_fov_deg":receipt["vertical_fov_deg"],
            "reference_runs":[{"index":r["index"],"passed":r["passed"],
                "metrics":r["score"]["metrics"],"geometry_passed":r["geometry_passed"]}
                for r in loop["runs"]],
            "selected":loop["selected"],"wall_seconds":receipt["wall_seconds"],
            "reference_loop_seconds":loop_seconds,
            "runtime":{"python":sys.version.split()[0],"platform":sys.platform,"machine":platform.machine()},
            "benchmark_law":{"model_tier":"none; deterministic verifier",
              "model_calls_in_verifier":0,"proposal_cost":"not measured",
              "largest_ai_comparator":"not measured","energy":"not measured",
              "build_preview_video_export":"one local build only; video not measured",
              "separability":"canonical solid/material/instance IDs; GLB bakes CSG",
              "quality_enhancement":"no quality gain claimed"},
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparison":False,
            "note":"Synthetic analytic regression only; no reference photograph, character, physical capture, "
                   "frontier comparison or production visual proof. No render is presented as a proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",type=Path,required=True);p.add_argument("--blender",default="blender")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=measure(a.scene,a.blender)
    with a.out.open("x",encoding="utf-8") as f:
        f.write(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")


if __name__=="__main__":main()

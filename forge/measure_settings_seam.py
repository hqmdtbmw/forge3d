"""Measure real camera/exposure repair -> semantic settings round trips."""
import argparse
import json
import math
from pathlib import Path
import platform
import statistics
import time

from .render import render
from .scenegraph import compile_graph
from .scenegraph_edits import apply_patches
from .scene_evidence import bind_scene,reconcile_engine_repair


def measure(source,runs=100):
    from .perfect import repair
    if runs<20:raise ValueError("at least 20 runs required")
    graph=compile_graph(Path(source).read_text())
    bad={"position":[0,0,4],"look_at":[0,0,5],"up":[0,1,0],
         "fov_deg":40,"width":24,"height":18}
    graph=apply_patches(graph,[
        {"op":"set","node":"$scene","path":["camera"],"value":bad},
        {"op":"set","node":"$scene","path":["environment"],"value":[.1,.1,.1]}],
        expected_source_hash=graph.source_hash).graph
    samples=[];roots=set();geometry_unchanged=True
    for _ in range(runs):
        binding=bind_scene(graph,native_only=True)
        t=time.perf_counter_ns()
        framed,_=repair.auto_camera(binding.scene)
        image=render(framed,spp=2,seed=7,pixel_centres=True)
        lit,_=repair.auto_exposure(framed,image)
        result=reconcile_engine_repair(graph,binding,lit,expected_source_hash=graph.source_hash)
        samples.append((time.perf_counter_ns()-t)/1e6)
        roots.add(result.graph.source_hash)
        geometry_unchanged &= not bool(result.graph.rebuilt)
        rebound=bind_scene(result.graph,native_only=True)
        if rebound.scene.camera!=lit.camera or rebound.scene.environment!=lit.environment:
            raise ValueError("camera/environment round trip failed")
        if compile_graph(result.document).source_hash!=result.graph.source_hash:
            raise ValueError("clean compile mismatch")
    s=sorted(samples);p=lambda q:s[math.ceil(q*len(s))-1]
    return {"protocol":"forge.settings-seam-timing/1","n":runs,"source_hash":graph.source_hash,
        "result_hashes":sorted(roots),"geometry_reused":geometry_unchanged,
        "scope":"engine auto_camera + 2-spp preview + auto_exposure + graph reconciliation",
        "min_ms":s[0],"median_ms":statistics.median(s),"p95_ms":p(.95),"p99_ms":p(.99),
        "max_ms":s[-1],"samples_ms":samples,"deterministic":len(roots)==1,
        "visible_frame_timing":None,"physical_device":False,"model_calls":0,
        "tokens":0,"api_cost_usd":0,"frontier_comparison":None,"platform":platform.platform()}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scene",default="examples/semantic-balls.json")
    p.add_argument("--runs",type=int,default=100);p.add_argument("--json",type=Path)
    a=p.parse_args();r=measure(a.scene,a.runs)
    if a.json:a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="samples_ms"},indent=2))
    return 0 if r["deterministic"] and r["geometry_reused"] else 1

if __name__=="__main__":raise SystemExit(main())

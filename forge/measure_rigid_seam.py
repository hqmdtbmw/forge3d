"""Measure real rigid-box settling and semantic reconstruction."""
import argparse
import json
import math
from pathlib import Path
import platform
import statistics
import time
from .scenegraph import compile_graph
from .scene_evidence import bind_scene,reconcile_engine_repair


def measure(source,runs=100):
    from .perfect import repair
    if runs<20:raise ValueError("at least 20 runs required")
    graph=compile_graph(Path(source).read_text())
    samples=[];roots=set()
    for _ in range(runs):
        b=bind_scene(graph,native_only=True)
        t=time.perf_counter_ns()
        settled,_=repair.settle(b.scene)
        result=reconcile_engine_repair(graph,b,settled,expected_source_hash=graph.source_hash)
        samples.append((time.perf_counter_ns()-t)/1e6)
        rebound=bind_scene(result.graph,native_only=True)
        if abs(rebound.scene.boxes[0].center[1]-rebound.scene.boxes[0].half[1])>1e-9:
            raise ValueError("box did not round-trip onto ground")
        roots.add(result.graph.source_hash)
    s=sorted(samples);p=lambda q:s[math.ceil(q*len(s))-1]
    return {"protocol":"forge.rigid-seam-timing/1","n":runs,"source_hash":graph.source_hash,
      "result_hashes":sorted(roots),"scope":"engine settle + semantic reconcile + clean verification",
      "min_ms":s[0],"median_ms":statistics.median(s),"p95_ms":p(.95),"p99_ms":p(.99),
      "max_ms":s[-1],"samples_ms":samples,"deterministic":len(roots)==1,
      "visible_frame_timing":None,"physical_device":False,"model_calls":0,"tokens":0,
      "api_cost_usd":0,"frontier_comparison":None,"platform":platform.platform()}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scene",default="examples/semantic-box-ground.json")
    p.add_argument("--runs",type=int,default=100);p.add_argument("--json",type=Path)
    a=p.parse_args();r=measure(a.scene,a.runs)
    if a.json:a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="samples_ms"},indent=2))
    return 0 if r["deterministic"] else 1

if __name__=="__main__":raise SystemExit(main())

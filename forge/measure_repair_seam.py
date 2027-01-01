"""Measure real engine ground/settle -> semantic repair, not visible latency."""
import argparse
import json
import math
from pathlib import Path
import platform
import statistics
import time

from .scenegraph import compile_graph
from .scene_evidence import bind_scene,reconcile_sphere_repair


def measure(source,runs=100):
    from .perfect import repair, defects
    if runs<20:raise ValueError("at least 20 runs required")
    doc=json.loads(Path(source).read_text())
    next(n for n in doc["nodes"] if n["id"]=="ball.left")["params"]["translation"][1]=1.
    base=compile_graph(doc)
    samples=[];roots=set();changed=set()
    for _ in range(runs):
        binding=bind_scene(base,native_only=True)
        t=time.perf_counter_ns()
        grounded,_=repair.add_ground(binding.scene)
        settled,_=repair.settle(grounded)
        result=reconcile_sphere_repair(base,binding,settled,expected_source_hash=base.source_hash)
        samples.append((time.perf_counter_ns()-t)/1e6)
        rebound=bind_scene(result.graph,native_only=True)
        if len(rebound.scene.planes)!=1 or defects.detect_geometry(rebound.scene):
            raise ValueError("ground or geometry repair did not survive graph round trip")
        roots.add(result.graph.source_hash)
        changed.update(result.graph.rebuilt)
    s=sorted(samples);p=lambda q:s[math.ceil(q*len(s))-1]
    return {"protocol":"forge.repair-seam-timing/1","n":runs,"source_hash":base.source_hash,
        "repaired_hashes":sorted(roots),"changed_ids":sorted(changed),
        "scope":"engine add_ground + settle + semantic reconcile + clean verification",
        "min_ms":s[0],"median_ms":statistics.median(s),"p95_ms":p(.95),"p99_ms":p(.99),
        "max_ms":s[-1],"samples_ms":samples,"deterministic":len(roots)==1,
        "p95_target_ms":50,"p95_passed":p(.95)<=50,"visible_frame_timing":None,
        "physical_device":False,"model_calls":0,"tokens":0,"api_cost_usd":0,
        "frontier_comparison":None,"platform":platform.platform()}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scene",default="examples/semantic-balls.json")
    p.add_argument("--runs",type=int,default=100);p.add_argument("--json",type=Path)
    a=p.parse_args();r=measure(a.scene,a.runs)
    if a.json:a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="samples_ms"},indent=2))
    return 0 if r["p95_passed"] and r["deterministic"] else 1

if __name__=="__main__":raise SystemExit(main())

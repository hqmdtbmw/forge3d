"""Measure typed graph edits or the real legacy action bridge, not display latency."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import platform
import statistics
import time

from .scenegraph import compile_graph
from .scenegraph_edits import apply_patches
from .graph_actions import apply_graph


def measure(source, runs=100, legacy=False):
    if runs < 20:
        raise ValueError("at least 20 runs required")
    doc=json.loads(Path(source).read_text())
    base=compile_graph(doc)
    samples=[]
    for _ in range(runs):
        t=time.perf_counter_ns()
        if legacy:
            result,_=apply_graph(base,"make ball 1 blue",expected_source_hash=base.source_hash)
        else:
            result=apply_patches(base,[{"op":"set","node":"ball.left",
                "path":["params","translation"],"value":[-0.6,0,0]}],
                expected_source_hash=base.source_hash)
        ms=(time.perf_counter_ns()-t)/1e6
        clean=compile_graph(result.document)
        if result.graph.source_hash!=clean.source_hash or any(
            result.graph.nodes[k].content_hash!=clean.nodes[k].content_hash for k in clean.nodes):
            raise ValueError("incremental result differs from clean compile")
        samples.append(ms)
    s=sorted(samples)
    p=lambda q:s[math.ceil(q*len(s))-1]
    report={"protocol":"forge.scene-seam-timing/1","scope":
        ("legacy action + native scene lowering + patch compilation" if legacy else
         "typed patch validation + incremental graph compilation"),
        "source_hash":base.source_hash,"n":runs,"min_ms":s[0],
        "median_ms":statistics.median(s),"p95_ms":p(.95),"p99_ms":p(.99),"max_ms":s[-1],
        "samples_ms":samples,"clean_rebuild_verified":True,
        "p95_target_ms":50,"p95_passed":p(.95)<=50,
        "visible_frame_timing":None,"physical_device":False,
        "model_calls":0,"tokens":0,"api_cost_usd":0,"frontier_comparison":None,
        "platform":platform.platform()}
    return report


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scene",default="examples/semantic-balls.json")
    p.add_argument("--runs",type=int,default=100)
    p.add_argument("--legacy",action="store_true",help="requires forge.act from the engine lane")
    p.add_argument("--json",type=Path)
    a=p.parse_args()
    r=measure(a.scene,a.runs,a.legacy)
    out=json.dumps(r,indent=2,allow_nan=False)+"\n"
    if a.json:a.json.write_text(out)
    print(json.dumps({k:v for k,v in r.items() if k!="samples_ms"},indent=2))
    return 0 if r["p95_passed"] else 1

if __name__=="__main__":raise SystemExit(main())

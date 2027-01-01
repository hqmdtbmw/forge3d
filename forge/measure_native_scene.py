"""Measure native semantic preview parity and CPU time; not display latency."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import time
import numpy as np
from .graph_render import GraphScene,preview
from .native_scene import NativeSemanticScene
from .scenegraph import compile_graph


def measure(source,library,runs=20):
    if runs<20:raise ValueError("at least 20 runs required")
    graph=compile_graph(Path(source).read_text(encoding="utf-8"))
    ref=GraphScene(graph);native=NativeSemanticScene(graph,library)
    a,b=preview(ref),preview(native)
    error=float(np.max(np.abs(a-b)))
    from .render.camera import primary_rays
    o,d=primary_rays(ref.camera)
    rt,ri=ref.intersect(o,d);nt,ni=native.intersect(o,d)
    mismatch=int(np.count_nonzero(ri!=ni))
    both=(ri>=0)&(ni>=0)
    distance=float(np.max(np.abs(rt[both]-nt[both]))) if both.any() else None
    samples={"reference":[],"native":[]}
    scenes={"reference":ref,"native":native}
    # Alternate order to reduce systematic first/second bias.
    for i in range(runs):
        for name in (("reference","native") if i%2==0 else ("native","reference")):
            t=time.perf_counter_ns();image=preview(scenes[name])
            samples[name].append((time.perf_counter_ns()-t)/1e6)
            if not np.isfinite(image).all():raise ValueError("nonfinite preview")
    def stats(values):
        s=sorted(values);p=lambda q:s[math.ceil(q*len(s))-1]
        return dict(min_ms=s[0],median_ms=statistics.median(s),p95_ms=p(.95),
                    p99_ms=p(.99),max_ms=s[-1],samples_ms=values)
    gates={"visible_geometry":bool(np.any(ri>=0)),"hit_ids":mismatch==0,
           "distance":distance is not None and distance<=1e-9,
           "linear_preview":error<=1e-8}
    return dict(protocol="forge.native-semantic-preview/1",source_hash=graph.source_hash,
        library_sha256=hashlib.sha256(Path(library).read_bytes()).hexdigest(),
        resolution=[ref.camera.width,ref.camera.height],instances=len(ref.instances),runs=runs,
        platform=platform.platform(),scope="warm CPU direct-light preview, not screen presentation",
        hit_id_mismatches=mismatch,max_distance_error=distance,max_linear_error=error,
        timings={k:stats(v) for k,v in samples.items()},gates=gates,passed=all(gates.values()),
        physical_device=False,frontier_comparison=None,model_calls=0,tokens=0,api_cost_usd=0,
        energy_joules=None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scene",default="examples/semantic-native-csg.json")
    p.add_argument("--library",required=True,type=Path)
    p.add_argument("--runs",type=int,default=20)
    p.add_argument("--json",type=Path,required=True)
    a=p.parse_args();r=measure(a.scene,a.library,a.runs)
    a.json.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="timings"},indent=2))
    print(json.dumps({k:{x:y for x,y in v.items() if x!="samples_ms"}
                      for k,v in r["timings"].items()},indent=2))
    return 0 if r["passed"] else 1

if __name__=="__main__":raise SystemExit(main())

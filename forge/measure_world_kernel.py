"""Measure CPU work only. Physical visible-frame evidence is deliberately absent."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
from .scenegraph import compile_graph, digest
from .kernel_transactions import commit, camera_cut


def run_one(source, action):
    from .graph_render import GraphScene, preview
    graph=compile_graph(Path(source).read_text())
    t=time.perf_counter_ns()
    if action=="build":
        # The initial source compilation is part of build, not setup.
        graph=compile_graph(Path(source).read_text())
    elif action=="edit":
        result=commit(graph,[{"op":"set","node":"coat.material","path":["params","albedo"],
                              "value":[.2,.6,.3]}],expected_source_hash=graph.source_hash)
        graph=result.graph
    elif action=="camera":
        camera=graph.scene_settings()["camera"]
        camera["position"]=[4,3,6]
        graph=camera_cut(graph,camera).graph
    else:
        raise ValueError("unknown action")
    scene=GraphScene(graph)
    image=preview(scene)
    elapsed=(time.perf_counter_ns()-t)/1e6
    # Hash and validity checking are outside the timing interval.
    if not image.size:
        raise ValueError("empty image")
    return {"cpu_ms":elapsed,"source_hash":graph.source_hash,
            "image_hash":hashlib.sha256(image.tobytes()).hexdigest(),
            "resolution":[scene.camera.width,scene.camera.height],
            "instances":len(scene.instances)}


def stats(v):
    s=sorted(v);p=lambda q:s[math.ceil(q*len(s))-1]
    return {"min_ms":s[0],"median_ms":statistics.median(s),"p95_ms":p(.95),
            "p99_ms":p(.99),"max_ms":s[-1],"samples_ms":v}


def measure(source, runs=20):
    if runs<20:
        raise ValueError("at least 20 runs per cohort")
    source=str(Path(source).resolve())
    cohorts={};identities={}
    for action in ("build","edit","camera"):
        cold=[];warm=[];ids=set()
        for _ in range(runs):
            t=time.perf_counter_ns()
            proc=subprocess.run([sys.executable,"-m","forge.measure_world_kernel","--worker",action,
                                 "--source",source],capture_output=True,text=True,check=True)
            cold.append((time.perf_counter_ns()-t)/1e6)
            r=json.loads(proc.stdout)
            ids.add((r["source_hash"],r["image_hash"],tuple(r["resolution"]),r["instances"]))
        for _ in range(runs):
            r=run_one(source,action);warm.append(r["cpu_ms"])
            ids.add((r["source_hash"],r["image_hash"],tuple(r["resolution"]),r["instances"]))
        if len(ids)!=1:
            raise ValueError(action+": nondeterministic result")
        cohorts["process_cold_"+action]=stats(cold)
        cohorts["in_process_"+action]=stats(warm)
        sh,ih,res,n=next(iter(ids))
        identities[action]={"source_hash":sh,"image_hash":ih,"resolution":list(res),"instances":n}
    return {"protocol":"forge.kernel-cpu-diagnostic/1","runs_per_cohort":runs,
      "input_sha256":hashlib.sha256(Path(source).read_bytes()).hexdigest(),
      "platform":platform.platform(),"cohorts":cohorts,"identities":identities,
      "scope":"CPU preview, not display presentation; process-cold includes interpreter and imports",
      "physical_device":False,"visible_frame_ms":None,"settled_visible_ms":None,
      "frontier_comparison":None,"energy_joules":None,"model_calls":0,"tokens":0,
      "api_cost_usd":0,"physical_proof_passed":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",default="examples/canonical-world.json")
    p.add_argument("--runs",type=int,default=20)
    p.add_argument("--worker",choices=("build","edit","camera"))
    p.add_argument("--json",type=Path)
    a=p.parse_args()
    if a.worker:
        print(json.dumps(run_one(a.source,a.worker)));return 0
    report=measure(a.source,a.runs)
    if a.json:a.json.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({**report,"cohorts":{k:{x:y for x,y in v.items() if x!="samples_ms"}
                           for k,v in report["cohorts"].items()}},indent=2))
    return 0

if __name__=="__main__":raise SystemExit(main())

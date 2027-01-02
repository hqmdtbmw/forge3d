"""Compare checkpoint camera cuts with full clean-verified cuts on a pinned asset."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import tempfile
import time

import numpy as np
from .dissection import DissectionJournal
from .fast_camera import CameraCheckpoint,audit
from .gltf_streams import bind
from .kernel_transactions import camera_cut
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def stats(values):
    a=sorted(values);q=lambda p:a[math.ceil(p*len(a))-1]
    return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
            "p99_ms":q(.99),"max_ms":a[-1]}


def measure(source,runs=20):
    if type(runs)!=int or not 20<=runs<=100:raise ValueError("20–100 paired cuts required")
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-fast-camera-study-") as td:
        j=DissectionJournal(Path(td)/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        lo,hi=np.asarray(base.all_bounds()[base.outputs[0]],float);center=(lo+hi)/2
        radius=float(np.linalg.norm(hi-lo)/2)
        camera={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),"look_at":center.tolist(),
                "up":[0,1,0],"fov_deg":40,"width":128,"height":96}
        doc=graph_document(base)
        doc["nodes"] += [
            {"id":"study.camera","kind":"camera","params":camera,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];graph=compile_graph(doc)
        t=time.perf_counter();index=CameraCheckpoint(graph);prep=(time.perf_counter()-t)*1000
        rows=[];full_ms=[];fast_ms=[]
        for i in range(runs):
            cam=dict(camera,position=(center+radius*np.array([-2.-i*.01,.8,3.5])).tolist())
            t=time.perf_counter();full=camera_cut(graph,cam);slow=(time.perf_counter()-t)*1000
            t=time.perf_counter();fast,work=index.cut(cam,expected_source_hash=graph.source_hash)
            quick=(time.perf_counter()-t)*1000
            equal=(full.graph.source_hash==fast.graph.source_hash and
                   all(full.graph.nodes[k].content_hash==fast.graph.nodes[k].content_hash for k in graph.nodes))
            rows.append({"run":i+1,"full_ms":slow,"checkpoint_ms":quick,"equal":equal,
                         "result_hash":fast.graph.source_hash,"work":work})
            full_ms.append(slow);fast_ms.append(quick)
        checked=audit(graph,fast)
        a,b=stats(full_ms),stats(fast_ms)
        report={"protocol":"forge.fast-camera-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"vertices":sum(len(n.spec()["params"]["vertices"])
                    for n in graph.nodes.values() if n.kind in ("mesh","surface")),
                "nodes":len(graph.nodes),"runs_per_cohort":runs,"checkpoint_preparation_ms":prep,
                "full":a,"checkpoint":b,"median_speedup":a["median_ms"]/b["median_ms"],
                "rows":rows,"clean_replay_audit":checked,"all_equal":all(r["equal"] for r in rows),
                "host_compile_1s_gate":b["p95_ms"]<=1000 and b["p99_ms"]<=1000,
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Compiler only; checkpoint preparation is a full compile. Source SHA-256 still hashes "
                        "the canonical suffix per cut. No rendering, optical timing or AI cost measurement."}
        return dict(report,evidence_hash=digest(report))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=20)
    a=p.parse_args();r=measure(a.source_root,a.runs)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["all_equal"] and r["clean_replay_audit"]["verified"] else 2)


if __name__=="__main__":main()

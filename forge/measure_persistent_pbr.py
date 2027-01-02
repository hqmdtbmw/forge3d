"""Paired fresh-process / warm-process study on the pinned CC0 helmet.

The timer covers the host render call and output publication, not input
reconstruction, screen presentation, or physical device latency.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import tempfile
import time

import numpy as np
from PIL import Image
from . import blender_pbr
from .dissection import DissectionJournal
from .gltf_streams import bind
from .kernel_transactions import camera_cut
from .measure_gltf_seed import PIN,BASE,COMMIT
from .persistent_pbr import PersistentRenderer,SERVER
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document
from .world_runtime import evaluate_world


def stats(values):
    a=sorted(values);q=lambda p:a[math.ceil(p*len(a))-1]
    return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
            "p99_ms":q(.99),"max_ms":a[-1]}


def measure(source,*,runs=20,blender="blender"):
    if type(runs)!=int or not 20<=runs<=100:raise ValueError("20–100 paired runs required")
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-persistent-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        lo,hi=np.asarray(base.all_bounds()[base.outputs[0]],float);center=(lo+hi)/2
        radius=float(np.linalg.norm(hi-lo)/2)
        cam={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),"look_at":center.tolist(),
             "up":[0,1,0],"fov_deg":40,"width":128,"height":96}
        doc=graph_document(base)
        doc["nodes"] += [
            {"id":"study.camera","kind":"camera","params":cam,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];world=compile_graph(doc)
        cut=camera_cut(world,dict(cam,position=(center+radius*np.array([-2.,.8,3.5])).tolist())).graph
        frames=[evaluate_world(g,blobs=j.blobs).projection for g in (world,cut)]
        def pixels(path):
            with Image.open(path) as im:return np.asarray(im.convert("RGBA")).copy()
        def sha_pixels(p):return hashlib.sha256(p.tobytes()).hexdigest()
        rows=[];warm_times=[];cold_times=[];first=None;different_views=None
        with PersistentRenderer(blender=blender) as server:
            startup=server.startup_seconds
            for i in range(runs):
                g=frames[i%2];config={"width":128,"height":96,"samples":4}
                cold_dir=tmp/("cold-"+str(i));warm_dir=tmp/("warm-"+str(i))
                t=time.perf_counter()
                cold=blender_pbr.render(g,j.blobs,cold_dir,blender=blender,**config)
                cold_ms=(time.perf_counter()-t)*1000
                t=time.perf_counter()
                warm=server.render(g,j.blobs,warm_dir,**config)
                warm_ms=(time.perf_counter()-t)*1000
                a=pixels(cold_dir/"canonical.png");b=pixels(warm_dir/"canonical.png")
                delta=np.abs(a.astype(np.int16)-b.astype(np.int16))
                changed=int(np.any(delta!=0,axis=2).sum());maximum=int(delta.max())
                if i==0:first=a.copy()
                if i==1:different_views=int(np.any(first!=a,axis=2).sum())
                rows.append({"run":i+1,"view":i%2,"source_hash":g.source_hash,
                    "plan_equal":cold["plan_hash"]==warm["plan_hash"],
                    "cold_ms":cold_ms,"warm_ms":warm_ms,"warm_stage_ms":warm["stage_seconds"]*1000,
                    "warm_roundtrip_ms":warm["roundtrip_seconds"]*1000,
                    "changed_pixels":changed,"max_channel_error":maximum,
                    "cold_pixels_sha256":sha_pixels(a),"warm_pixels_sha256":sha_pixels(b)})
                cold_times.append(cold_ms);warm_times.append(warm_ms)
                import shutil
                shutil.rmtree(cold_dir);shutil.rmtree(warm_dir)
        equal=all(r["plan_equal"] and r["changed_pixels"]==0 for r in rows)
        cold_stats=stats(cold_times);warm_stats=stats(warm_times)
        report={"protocol":"forge.persistent-pbr-study/1","source":BASE,"source_commit":COMMIT,
            "source_sha256":PIN,"worker_sha256":hashlib.sha256(blender_pbr.WORKER.read_bytes()).hexdigest(),
            "server_sha256":hashlib.sha256(SERVER.read_bytes()).hexdigest(),
            "runs_per_cohort":runs,"resolution":[128,96],"samples":4,
            "vertices":sum(len(n.spec()["params"]["vertices"]) for n in world.nodes.values()
                           if n.kind in ("mesh","surface")),
            "startup_ms":startup*1000,"cold_process":cold_stats,"warm_process":warm_stats,
            "process_speedup_median":cold_stats["median_ms"]/warm_stats["median_ms"],
            "pixel_parity":equal,"view_changed_pixels":different_views,"rows":rows,
            "host_render_1s_gate":all(s[k]<=1000 for s in (cold_stats,warm_stats) for k in ("p95_ms","p99_ms")),
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
            "scope":"Paired host render calls on precompiled projections; process-cold is not OS-cold. "
                    "Warm startup is reported separately. No image/scene reuse, optical timing, "
                    "physical-device, AI cost or realism claim."}
        return dict(report,evidence_hash=digest(report))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=20)
    p.add_argument("--blender",default="blender");a=p.parse_args()
    result=measure(a.source_root,runs=a.runs,blender=a.blender)
    with a.out.open("x") as f:json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if result["pixel_parity"] and result["view_changed_pixels"] else 2)


if __name__=="__main__":main()

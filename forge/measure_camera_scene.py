"""Paired real-asset camera renders: fresh scene vs in-memory scene."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import tempfile
import time

import numpy as np
from PIL import Image
from .camera_plan_checkpoint import CameraPlanCheckpoint
from .camera_scene_renderer import CameraSceneRenderer,SERVER
from . import blender_pbr
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
from .persistent_pbr import PersistentRenderer
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def stats(values):
    a=sorted(values);q=lambda p:a[math.ceil(p*len(a))-1]
    return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
            "p99_ms":q(.99),"max_ms":a[-1]}


def measure(source,runs=20,blender="blender"):
    if type(runs)!=int or not 20<=runs<=30:raise ValueError("20–30 paired renders required")
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-scene-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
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
        doc["outputs"]=["study.world"];world=compile_graph(doc)
        def pixels(path):
            with Image.open(path) as im:return np.asarray(im.convert("RGB")).copy()
        rows=[];full_ms=[];fast_ms=[]
        t=time.perf_counter();plan=CameraPlanCheckpoint(world,j.blobs,width=128,height=96,samples=4)
        plan_preparation=(time.perf_counter()-t)*1000
        try:
            with PersistentRenderer(blender=blender) as rebuild,CameraSceneRenderer(
                world,j.blobs,width=128,height=96,samples=4,blender=blender) as scene:
                setup={"plan_preparation_ms":plan_preparation,"rebuild_process_start_ms":rebuild.startup_seconds*1000,
                       "scene_total_preparation_ms":scene.preparation_seconds*1000,
                       "scene_process_start_ms":scene.startup_seconds*1000,
                       "scene_load_ms":scene.scene_load_seconds*1000}
                for i in range(runs):
                    cam=dict(camera,position=(center+radius*np.array([-2.-i*.01,.8,3.5])).tolist())
                    a=tmp/"rebuild";b=tmp/"scene"
                    t=time.perf_counter();slow=plan.render_cut(rebuild,cam,a,expected_source_hash=world.source_hash)
                    ms1=(time.perf_counter()-t)*1000
                    t=time.perf_counter();fast=scene.render_camera(cam,b,expected_source_hash=world.source_hash)
                    ms2=(time.perf_counter()-t)*1000
                    x=pixels(a/"canonical.png");y=pixels(b/"canonical.png")
                    delta=np.abs(x.astype(np.int16)-y.astype(np.int16))
                    rows.append({"run":i+1,"rebuild_ms":ms1,"scene_ms":ms2,
                        "plan_equal":slow["plan_hash"]==fast["plan_hash"],
                        "source_equal":slow["source_hash"]==fast["source_hash"],
                        "world_hash":fast["source_hash"],"plan_hash":fast["plan_hash"],
                        "changed_pixels":int(np.any(delta!=0,axis=2).sum()),"max_channel_error":int(delta.max()),
                        "rgb_sha256":hashlib.sha256(y.tobytes()).hexdigest()})
                    full_ms.append(ms1);fast_ms.append(ms2);shutil.rmtree(a);shutil.rmtree(b)
                version=fast["worker"]["blender_version"]
        finally:plan.close()
        a,b=stats(full_ms),stats(fast_ms)
        equal=all(r["plan_equal"] and r["source_equal"] and r["changed_pixels"]==0 for r in rows)
        result={"protocol":"forge.camera-scene-study/1","source":BASE,"source_commit":COMMIT,
            "source_sha256":PIN,"server_sha256":hashlib.sha256(SERVER.read_bytes()).hexdigest(),
            "worker_sha256":hashlib.sha256(blender_pbr.WORKER.read_bytes()).hexdigest(),
            "vertices":sum(len(n.spec()["params"]["vertices"]) for n in world.nodes.values()
                           if n.kind in ("mesh","surface")),
            "runs_per_cohort":runs,"resolution":[128,96],"samples":4,"setup":setup,"blender":version,
            "rebuild":a,"in_memory_scene":b,"median_speedup":a["median_ms"]/b["median_ms"],
            "rows":rows,"pixel_exact":equal,
            "prepared_host_1s_gate":b["p95_ms"]<=1000 and b["p99_ms"]<=1000,
            "host_profile":{"platform":platform.platform(),"architecture":platform.machine(),
                "python":platform.python_version(),"logical_cpu_count":os.cpu_count()},
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
            "model_tier":"UNMEASURED","ai_cost":"UNMEASURED",
            "scope":"Paired host camera-cut-to-render publication, prestarted workers. Rebuild path "
                    "loads the scene each job; in-memory path changes only camera and renders anew. "
                    "Preparation is separate; no optical or physical-device evidence."}
        return dict(result,evidence_hash=digest(result))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=20)
    p.add_argument("--blender",default="blender");a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("output must be a new path")
    r=measure(a.source_root,a.runs,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["pixel_exact"] else 2)


if __name__=="__main__":main()

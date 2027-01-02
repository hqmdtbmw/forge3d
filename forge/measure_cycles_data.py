"""Paired camera-only renders with and without Cycles persistent render data."""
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
from .camera_scene_renderer import CameraSceneRenderer,SERVER
from . import blender_pbr
from .dissection import DissectionJournal
from .gltf_streams import bind
from .measure_gltf_seed import PIN,BASE,COMMIT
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
    with tempfile.TemporaryDirectory(prefix="forge-cycles-data-study-") as td:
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
        rows=[];plain_times=[];persistent_times=[]
        with CameraSceneRenderer(world,j.blobs,width=128,height=96,samples=4,blender=blender,
                                 persistent_data=False) as plain, CameraSceneRenderer(
            world,j.blobs,width=128,height=96,samples=4,blender=blender,persistent_data=True) as cached:
            setup={"plain_preparation_ms":plain.preparation_seconds*1000,
                   "persistent_preparation_ms":cached.preparation_seconds*1000,
                   "plain_load_ms":plain.scene_load_seconds*1000,
                   "persistent_load_ms":cached.scene_load_seconds*1000}
            for i in range(runs):
                cam=dict(camera,position=(center+radius*np.array([-2.-i*.01,.8,3.5])).tolist())
                a=tmp/"plain";b=tmp/"persistent"
                def run(renderer,path):
                    t=time.perf_counter()
                    result=renderer.render_camera(cam,path,expected_source_hash=world.source_hash)
                    return result,(time.perf_counter()-t)*1000
                if i%2==0:
                    x,ms1=run(plain,a);y,ms2=run(cached,b);order="plain-first"
                else:
                    y,ms2=run(cached,b);x,ms1=run(plain,a);order="persistent-first"
                p=pixels(a/"canonical.png");q=pixels(b/"canonical.png")
                d=np.abs(p.astype(np.int16)-q.astype(np.int16))
                rows.append({"run":i+1,"order":order,"plain_ms":ms1,"persistent_ms":ms2,
                    "plan_equal":x["plan_hash"]==y["plan_hash"],"source_equal":x["source_hash"]==y["source_hash"],
                    "plain_mode":x["worker"]["persistent_data"],"persistent_mode":y["worker"]["persistent_data"],
                    "plain_peak_rss_bytes":x["worker"]["peak_rss_bytes"],
                    "persistent_peak_rss_bytes":y["worker"]["peak_rss_bytes"],
                    "changed_pixels":int(np.any(d!=0,axis=2).sum()),"max_channel_error":int(d.max()),
                    "world_hash":y["source_hash"],"plan_hash":y["plan_hash"],
                    "rgb_sha256":hashlib.sha256(q.tobytes()).hexdigest()})
                plain_times.append(ms1);persistent_times.append(ms2);shutil.rmtree(a);shutil.rmtree(b)
            version=y["worker"]["blender_version"]
        a,b=stats(plain_times),stats(persistent_times)
        equal=all(r["plan_equal"] and r["source_equal"] and r["changed_pixels"]==0 and
                  r["plain_mode"] is False and r["persistent_mode"] is True for r in rows)
        report={"protocol":"forge.cycles-persistent-data-study/1","source":BASE,"source_commit":COMMIT,
            "source_sha256":PIN,"server_sha256":hashlib.sha256(SERVER.read_bytes()).hexdigest(),
            "worker_sha256":hashlib.sha256(blender_pbr.WORKER.read_bytes()).hexdigest(),
            "vertices":sum(len(n.spec()["params"]["vertices"]) for n in world.nodes.values()
                           if n.kind in ("mesh","surface")),
            "runs_per_cohort":runs,"resolution":[128,96],"samples":4,"blender":version,"setup":setup,
            "plain":a,"persistent_data":b,"median_speedup":a["median_ms"]/b["median_ms"],
            "rows":rows,"pixel_exact":equal,"prepared_host_1s_gate":b["p95_ms"]<=1000 and b["p99_ms"]<=1000,
            "host_profile":{"platform":platform.platform(),"architecture":platform.machine(),
                            "python":platform.python_version(),"logical_cpu_count":os.cpu_count()},
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
            "model_tier":"UNMEASURED","ai_cost":"UNMEASURED",
            "scope":"Paired host camera-cut-to-render publication on two preloaded Blender scenes. "
                    "Cycles persistent data is on only in the second process; run order alternates. Every frame is rendered anew. "
                    "Peak RSS is process-lifetime high-water where supported; no optical or physical evidence."}
        return dict(report,evidence_hash=digest(report))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=20)
    p.add_argument("--blender",default="blender");a=p.parse_args()
    if a.out.exists() or a.out.is_symlink():p.error("output must be a new path")
    r=measure(a.source_root,a.runs,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["pixel_exact"] else 2)


if __name__=="__main__":main()

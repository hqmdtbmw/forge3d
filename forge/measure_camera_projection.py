"""Paired full-world vs checkpoint camera projection on a pinned real asset."""
import argparse
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import statistics
import tempfile
import time

import numpy as np
from PIL import Image
from . import blender_pbr
from .camera_projection_checkpoint import CameraProjectionCheckpoint,audit_projection
from .dissection import DissectionJournal
from .gltf_streams import bind
from .kernel_transactions import camera_cut
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document
from .world_runtime import evaluate_world


def stats(values):
    a=sorted(values);q=lambda p:a[math.ceil(p*len(a))-1]
    return {"min_ms":a[0],"median_ms":statistics.median(a),"p95_ms":q(.95),
            "p99_ms":q(.99),"max_ms":a[-1]}


def measure(source,runs=20,blender="blender"):
    if type(runs)!=int or not 20<=runs<=100:raise ValueError("20–100 paired cuts required")
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-project-camera-study-") as td:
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
        t=time.perf_counter();checkpoint=CameraProjectionCheckpoint(graph,j.blobs)
        prep=(time.perf_counter()-t)*1000
        rows=[];full_ms=[];fast_ms=[]
        for i in range(runs):
            cam=dict(camera,position=(center+radius*np.array([-2.-i*.01,.8,3.5])).tolist())
            t=time.perf_counter();full=camera_cut(graph,cam)
            projection=evaluate_world(full.graph,blobs=j.blobs).projection
            slow=(time.perf_counter()-t)*1000
            t=time.perf_counter();fast=checkpoint.cut(cam,expected_source_hash=graph.source_hash)
            quick=(time.perf_counter()-t)*1000
            equal=(full.graph.source_hash==fast.transaction.graph.source_hash and
                   projection.source_hash==fast.projection.source_hash and
                   set(projection.nodes)==set(fast.projection.nodes) and all(
                    projection.nodes[k].content_hash==fast.projection.nodes[k].content_hash for k in projection.nodes))
            rows.append({"run":i+1,"full_ms":slow,"checkpoint_ms":quick,"equal":equal,
                "world_hash":fast.transaction.graph.source_hash,"projection_hash":fast.projection.source_hash,
                "work":fast.work})
            full_ms.append(slow);fast_ms.append(quick)
        audit=audit_projection(graph,fast,j.blobs)
        render_rows=[]
        for label,scene in (("full",projection),("checkpoint",fast.projection)):
            t=time.perf_counter()
            receipt=blender_pbr.render(scene,j.blobs,Path(td)/label,blender=blender,width=128,height=96,samples=4)
            with Image.open(Path(td)/label/"canonical.png") as im:
                pixels=np.asarray(im.convert("RGB")).copy()
            render_rows.append((pixels,receipt["plan_hash"],(time.perf_counter()-t)*1000,
                                receipt["worker"]["blender_version"]))
        delta=np.abs(render_rows[0][0].astype(np.int16)-render_rows[1][0].astype(np.int16))
        parity={"pixel_exact":bool(not np.any(delta)),"changed_pixels":int(np.any(delta!=0,axis=2).sum()),
                "max_channel_error":int(delta.max()),"plan_equal":render_rows[0][1]==render_rows[1][1],
                "full_render_ms":render_rows[0][2],"checkpoint_render_ms":render_rows[1][2],
                "resolution":[128,96],"samples":4,"blender_version":render_rows[0][3]}
        a,b=stats(full_ms),stats(fast_ms)
        result={"protocol":"forge.camera-projection-study/1","source":BASE,"source_commit":COMMIT,
            "source_sha256":PIN,"vertices":sum(len(n.spec()["params"]["vertices"])
                for n in graph.nodes.values() if n.kind in ("mesh","surface")),
            "runs_per_cohort":runs,"checkpoint_preparation_ms":prep,"full":a,"checkpoint":b,
            "median_speedup":a["median_ms"]/b["median_ms"],"all_equal":all(r["equal"] for r in rows),
            "independent_audit":audit,"render_parity":parity,"rows":rows,
            "host_compile_projection_1s_gate":b["p95_ms"]<=1000 and b["p99_ms"]<=1000,
            "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
            "model_tier":"UNMEASURED","ai_cost":"UNMEASURED",
            "host_profile":{"platform":platform.platform(),"architecture":platform.machine(),
                            "python":platform.python_version(),"logical_cpu_count":os.cpu_count(),
                            "openblas_threads":os.environ.get("OPENBLAS_NUM_THREADS","uncontrolled"),
                            "physical_device":"UNMEASURED"},
            "scope":"20 paired world camera transaction plus executable projection calls; preparation separate. "
                    "One additional real RGB render pair checks pixel parity. No optical, device, "
                    "frontier or AI-cost claim. Camera-only edits at fixed world time."}
        return dict(result,evidence_hash=digest(result))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--runs",type=int,default=20)
    p.add_argument("--blender",default="blender")
    a=p.parse_args();r=measure(a.source_root,a.runs,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["all_equal"] and r["independent_audit"]["verified"] and
                     r["render_parity"]["pixel_exact"] and r["render_parity"]["plan_equal"] else 2)


if __name__=="__main__":main()

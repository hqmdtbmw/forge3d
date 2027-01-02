"""Pinned real-asset camera-cut and edit study; not a physical/realism proof."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
import time

import numpy as np
from PIL import Image

from .camera_pbr import render_world
from .blender_pbr import WORKER
from .dissection import DissectionJournal
from .gltf_streams import bind
from .kernel_transactions import camera_cut,commit
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def measure(source,blender="blender",renders=None):
    root=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=h:
            raise ValueError("pinned source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-camera-study-") as td:
        tmp=Path(td);out=Path(renders).absolute() if renders else tmp/"renders"
        out.mkdir(parents=True,exist_ok=False)
        j=DissectionJournal(tmp/"journal");base,_=bind(root/"SciFiHelmet.gltf",root,j.blobs)
        lo,hi=np.asarray(base.all_bounds()[base.outputs[0]],dtype=float)
        center=(lo+hi)/2;radius=float(np.linalg.norm(hi-lo)/2)
        if not math.isfinite(radius) or radius<=0:raise ValueError("invalid source bounds")
        cam={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),
             "look_at":center.tolist(),"up":[0,1,0],"fov_deg":40,"width":192,"height":144}
        doc=graph_document(base)
        doc["nodes"] += [
            {"id":"study.camera","kind":"camera","params":cam,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];world=compile_graph(doc)
        target=dict(cam,position=(center+radius*np.array([-2.,.8,3.5])).tolist())
        t=time.perf_counter();cut=camera_cut(world,target);cut_compile=time.perf_counter()-t
        mat=next(n for n in world.nodes.values() if n.kind=="pbr_material")
        original=mat.spec()["params"]["roughness"]
        t=time.perf_counter()
        edit=commit(cut.graph,[{"op":"set","node":mat.id,"path":["params","roughness"],
                               "value":.12 if original>.3 else .85}],
                    expected_source_hash=cut.graph.source_hash)
        edit_compile=time.perf_counter()-t
        if edit.graph.scene_settings()["camera"]!=target:raise ValueError("edit lost camera")
        protected=[k for k,n in world.nodes.items() if n.kind in ("mesh","surface","instance")]
        if any(world.nodes[k].spec()!=edit.graph.nodes[k].spec() for k in protected):
            raise ValueError("geometry changed during camera/material edit")
        rows=[]
        for label,g in (("initial",world),("cut",cut.graph),("edited",edit.graph)):
            t=time.perf_counter()
            receipt=render_world(g,j.blobs,out/label,blender=blender,width=192,height=144,samples=8)
            elapsed=time.perf_counter()-t
            raw=(out/label/"canonical.png").read_bytes()
            rows.append({"label":label,"world_hash":g.source_hash,"image_sha256":hashlib.sha256(raw).hexdigest(),
                         "wall_seconds":elapsed,"projection":receipt["projection_check"],
                         "camera_hash":receipt["camera_hash"],"lighting_mode":receipt["lighting_mode"]})
        def pixels(label):
            with Image.open(out/label/"canonical.png") as im:return np.asarray(im.convert("RGB"),float)
        a,b,c=(pixels(k) for k in ("initial","cut","edited"))
        def diff(x,y):return {"changed_pixels":int(np.any(x!=y,axis=2).sum()),
                               "rmse_8bit":float(np.sqrt(np.mean((x-y)**2)))}
        cut_diff=diff(a,b);edit_diff=diff(b,c)
        passed=(all(r["projection"]["max_normalized_xy_error"]<=2e-5 and
                    r["projection"]["in_frame_scene_samples"]>0 for r in rows) and
                cut_diff["changed_pixels"]>0 and edit_diff["changed_pixels"]>0)
        report={"protocol":"forge.canonical-camera-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"worker_sha256":hashlib.sha256(WORKER.read_bytes()).hexdigest(),
                "license":"CC0-1.0","source_bytes":sum((root/k).stat().st_size for k in PIN),
                "vertices":sum(len(n.spec()["params"]["vertices"]) for n in world.nodes.values()
                               if n.kind in ("mesh","surface")),
                "geometry_and_instance_specs_preserved":len(protected),
                "camera_cut_compile_seconds":cut_compile,"material_edit_compile_seconds":edit_compile,
                "resolution":[192,144],"samples":8,"rows":rows,"cut_difference":cut_diff,
                "edit_difference":edit_diff,"passed":passed,"physical_timed_instant":"FAIL",
                "realism":"FAIL","frontier_comparator":"UNMEASURED","physical_device":"UNMEASURED",
                "scope":"Pinned real artist asset, sampled camera projection and persistent edit only. "
                        "Uniform environment, CPU Cycles; pixel differences are not realism scores or optical timing."}
        return dict(report,evidence_hash=digest(report))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--blender",default="blender")
    p.add_argument("--renders",type=Path);a=p.parse_args()
    r=measure(a.source_root,a.blender,a.renders)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()

"""Real pinned asset, rendered-reference regression; not real-world realism."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

import numpy as np
from . import multiview_verifier as mv
from .dissection import DissectionJournal
from .gltf_streams import bind
from .kernel_transactions import camera_cut,commit
from .measure_gltf_seed import PIN,BASE,COMMIT
from .persistent_pbr import PersistentRenderer
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def measure(source,blender="blender",bundle_path=None):
    source=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((source/name).read_bytes()).hexdigest()!=h:raise ValueError("source mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-multiview-study-") as td:
        root=Path(td);j=DissectionJournal(root/"journal")
        asset,_=bind(source/"SciFiHelmet.gltf",source,j.blobs)
        lo,hi=np.asarray(asset.all_bounds()[asset.outputs[0]],float);center=(lo+hi)/2
        radius=float(np.linalg.norm(hi-lo)/2)
        cam={"position":(center+radius*np.array([1.5,.8,3.5])).tolist(),"look_at":center.tolist(),
             "up":[0,1,0],"fov_deg":40,"width":128,"height":96}
        doc=graph_document(asset)
        doc["nodes"] += [{"id":"study.camera","kind":"camera","params":cam,"inputs":[]},
            {"id":"study.sky","kind":"environment","params":{"radiance":[.5,.5,.5]},"inputs":[]},
            {"id":"study.world","kind":"world","params":{"time_seconds":0},
             "inputs":[doc["outputs"][0],"study.camera","study.sky"]}]
        doc["outputs"]=["study.world"];truth=compile_graph(doc)
        other=dict(cam,position=(center+radius*np.array([-2.,.8,3.5])).tolist())
        views=[]
        with PersistentRenderer(blender=blender) as renderer:
            for i,c in enumerate((cam,other)):
                scene=truth if i==0 else camera_cut(truth,c).graph
                out=root/("reference-"+str(i))
                renderer.render(scene,j.blobs,out,width=128,height=96,samples=4,camera_mode="canonical")
                path=out/"canonical.png"
                views.append({"id":"view"+str(i),"role":"fit" if i==0 else "holdout","camera":c,
                              "reference_sha256":mv.sha(path.read_bytes()),"path":path})
        mat=next(n.id for n in truth.nodes.values() if n.kind=="pbr_material")
        original=truth.nodes[mat].spec()["params"]["base_color"]
        base=commit(truth,[{"op":"set","node":mat,"path":["params","base_color"],"value":[0,1,0,1]}],
                    expected_source_hash=truth.source_hash).graph
        proposal={"source_hash":base.source_hash,"patches":[
            {"op":"set","node":mat,"path":["params","base_color"],"value":original}]}
        start=time.perf_counter()
        report=mv.run(base,j.blobs,views,root/"result",proposals=[proposal],samples=4,blender=blender,
                      limits={"max_rmse":.001,"min_ssim":.999,"max_delta_e":.1})
        render_seconds=time.perf_counter()-start
        start=time.perf_counter();verified=mv.verify_bundle(base,j.blobs,root/"result",expected_hash=report["report_hash"])
        audit_seconds=time.perf_counter()-start
        archive=None
        if bundle_path is not None:
            archive=mv.bundle(base,j.blobs,root/"result",bundle_path,expected_hash=report["report_hash"])
            if not mv.audit_archive(bundle_path,expected_hash=report["report_hash"])["verified"]:
                raise ValueError("portable archive verification failed")
        result={"protocol":"forge.multiview-study/1","source":BASE,"source_commit":COMMIT,"source_sha256":PIN,
            "reference_origin":"Blender renders of the pinned CC0 asset; not independent photographs",
            "vertices":sum(len(n.spec()["params"]["vertices"]) for n in truth.nodes.values() if n.kind in ("mesh","surface")),
            "resolution":[128,96],"samples":4,"views":2,"fit_candidates":2,
            "render_and_score_seconds":render_seconds,"independent_audit_seconds":audit_seconds,
            "selected":report["selected"],"fit_scores":[r["views"][0]["score"]["metrics"] for r in report["fit"]],
            "holdout_scores":[r["score"]["metrics"] for r in report["holdout"]],
            "report_hash":report["report_hash"],"verified":verified["verified"],"passed":report["passed"],
            "archive":archive,"physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
            "scope":"Rendered-reference regression only; no independent real-world identity or realism evidence."}
        return dict(result,evidence_hash=digest(result))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--bundle",type=Path)
    p.add_argument("--blender",default="blender");a=p.parse_args()
    if a.out.exists() or a.out.is_symlink() or (a.bundle and (a.bundle.exists() or a.bundle.is_symlink())):
        p.error("outputs must be new paths")
    result=measure(a.source_root,a.blender,a.bundle)
    with a.out.open("x") as f:json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if result["verified"] and result["passed"] else 2)


if __name__=="__main__":main()

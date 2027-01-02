"""Compare real Blender renders of a pinned source and canonical PBR lowering."""
import argparse
import json
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image

from . import blender_pbr,gltf_streams,mesh_streams
from .dissection import DissectionJournal
from .kernel_transactions import commit
from .reference_verifier import compare
from .measure_gltf_seed import PIN,BASE,COMMIT


def _foreground(path):
    with Image.open(path) as im:a=np.asarray(im.convert("RGB"),dtype=float)
    bg=np.median(np.concatenate((a[:4,:4].reshape(-1,3),a[:4,-4:].reshape(-1,3),
                                a[-4:,:4].reshape(-1,3),a[-4:,-4:].reshape(-1,3))),axis=0)
    mask=np.max(np.abs(a-bg),axis=2)>10
    return {"fraction":float(mask.mean()),"rgb_std":float(a.std(axis=(0,1)).mean()),
            "background_rgb":bg.tolist()}


def measure(root,blender="blender",*,renders=None):
    import hashlib
    root=Path(root)
    for name,sha in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-blender-pbr-study-") as td:
        tmp=Path(td);j=DissectionJournal(tmp/"journal")
        graph,e=gltf_streams.bind(root/"SciFiHelmet.gltf",root,j.blobs)
        out=Path(renders).absolute() if renders else tmp/"renders"
        out.mkdir(parents=True,exist_ok=False)
        views=[(1.4,-2.,1.1),(-1.5,-1.,.8),(.5,-1.,2.)]
        rows=[]
        for i,view in enumerate(views):
            dest=out/("view-"+str(i))
            receipt=blender_pbr.render(graph,j.blobs,dest,blender=blender,width=256,height=256,
                samples=16,view=view,reference=root/"SciFiHelmet.gltf",reference_root=root)
            score=compare(dest/"canonical.png",dest/"reference.png")
            fg=_foreground(dest/"reference.png")
            nonblank=.10<=fg["fraction"]<=.90 and fg["rgb_std"]>=5
            rows.append({"view":view,"score":score,"foreground":fg,"nonblank":nonblank,
                         "plan_hash":receipt["plan_hash"],"reference_evidence":receipt["reference_evidence"]})
        # Deliberately change the material to prove the image gate detects a regression.
        mat=next(n.id for n in graph.nodes.values() if n.kind=="pbr_material")
        bad=commit(graph,[{"op":"set","node":mat,"path":["params","base_color"],
                         "value":[0.,0.,0.,1.]}],expected_source_hash=graph.source_hash).graph
        negative=out/"negative"
        blender_pbr.render(bad,j.blobs,negative,blender=blender,width=256,height=256,samples=16,view=views[0])
        neg=compare(negative/"canonical.png",out/"view-0"/"reference.png")
        geom=next(n for n in graph.nodes.values() if n.kind=="surface")
        streams=geom.spec()["params"]["streams"]
        uv=mesh_streams.read("TEXCOORD_0",streams["TEXCOORD_0"],j.blobs,decoded=False).copy()
        if uv.dtype.str!="<f4" or streams["TEXCOORD_0"]["normalized"]:
            raise ValueError("negative control requires float UVs")
        uv[:,0]=1-uv[:,0]
        streams["TEXCOORD_0"]=mesh_streams.store("TEXCOORD_0",uv,False,j.blobs)
        bad_uv=commit(graph,[{"op":"set","node":geom.id,"path":["params","streams"],"value":streams}],
                      expected_source_hash=graph.source_hash).graph
        blender_pbr.render(bad_uv,j.blobs,out/"negative-uv",blender=blender,width=256,height=256,
                           samples=16,view=views[0])
        neg_uv=compare(out/"negative-uv"/"canonical.png",out/"view-0"/"reference.png")
        return {"protocol":"forge.blender-pbr-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"graph_hash":graph.source_hash,"binding_hash":e["evidence_hash"],
                "views":rows,"negative_control":neg,"negative_uv_control":neg_uv,
                "negative_rejected":not neg["passed"] and not neg_uv["passed"],
                "passed":all(r["score"]["passed"] and r["nonblank"] for r in rows)
                         and not neg["passed"] and not neg_uv["passed"],
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Aligned CPU Cycles renders against Blender glTF import; three camera views, "
                        "one asset, 256x256/16 spp. Not physical display timing or general realism."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--blender",default="blender");p.add_argument("--out",type=Path,required=True)
    p.add_argument("--renders",type=Path);a=p.parse_args()
    r=measure(a.source_root,a.blender,renders=a.renders)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()

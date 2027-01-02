"""Deterministic, revision-bound render/reference comparison and repair selection.

Metrics are image evidence, not a physical, identity or production realism
certificate. Proposed repairs are typed kernel patches supplied by the caller.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from .blender_adapter import execute, file_hash
from .scenegraph import canonical, compile_graph
from .scenegraph_edits import apply_patches
from .score.image import ssim, delta_e2000

MAX_PNG_BYTES=64*1024*1024
MAX_PIXELS=2048*2048


def _linear(x):
    x=np.asarray(x,dtype=np.float64)
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def read_png(path):
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("PNG verification requires Pillow: install .[blender]") from exc
    path=Path(path)
    if path.stat().st_size>MAX_PNG_BYTES:raise ValueError("PNG exceeds byte budget")
    with Image.open(path) as im:
        if im.format!="PNG" or im.width*im.height>MAX_PIXELS or min(im.size)<8:
            raise ValueError("invalid PNG format or dimensions")
        if im.info.get("icc_profile"):
            raise ValueError("convert ICC-tagged reference to sRGB explicitly")
        # Input contract is sRGB; do not silently reinterpret unusual gamma.
        if "gamma" in im.info and abs(im.info["gamma"]-0.45455)>0.001:
            raise ValueError("convert non-sRGB gamma explicitly")
        rgba=np.asarray(im.convert("RGBA"),dtype=np.float64)/255.
    return _linear(rgba[...,:3]),rgba[...,3]


def thresholds(value=None):
    defaults={"max_rmse":.02,"min_ssim":.97,"max_delta_e":2.,"min_iou":None}
    if value is None:return defaults
    if not isinstance(value,dict) or set(value)-set(defaults):
        raise ValueError("unknown reference threshold")
    out=dict(defaults,**value)
    for k,v in out.items():
        if v is None and k=="min_iou":continue
        if type(v) not in (int,float) or not math.isfinite(v) or v<0:
            raise ValueError("invalid reference threshold")
    if out["min_ssim"]>1 or (out["min_iou"] is not None and out["min_iou"]>1):
        raise ValueError("invalid similarity threshold")
    return out


def compare(candidate,reference,*,limits=None):
    t=thresholds(limits)
    a,aa=read_png(candidate);b,ba=read_png(reference)
    if a.shape!=b.shape:raise ValueError("reference resolution mismatch; no implicit resize")
    # Composite in linear space over a specified neutral background.
    bg=np.array([.18,.18,.18])
    a=a*aa[...,None]+bg*(1-aa[...,None])
    b=b*ba[...,None]+bg*(1-ba[...,None])
    rmse=float(np.sqrt(np.mean((a-b)**2)))
    structural=ssim(a,b)
    de=delta_e2000(a,b)
    iou=None
    ref_mask=ba>=.5
    if np.any(ba<.5) and np.any(ref_mask):
        mask=aa>=.5
        iou=float(np.count_nonzero(mask & ref_mask)/np.count_nonzero(mask | ref_mask))
    gates={"rmse":rmse<=t["max_rmse"],"ssim":structural>=t["min_ssim"],
           "delta_e":de<=t["max_delta_e"]}
    if t["min_iou"] is not None:gates["alpha_iou"]=iou is not None and iou>=t["min_iou"]
    return {"protocol":"forge.reference-score/1","candidate":file_hash(candidate),
            "reference":file_hash(reference),"resolution":[a.shape[1],a.shape[0]],
            "metrics":{"linear_rmse":rmse,"ssim":structural,"mean_delta_e2000":de,"alpha_iou":iou},
            "thresholds":t,"gates":gates,"passed":all(gates.values()),
            "scope":"single aligned sRGB view; not identity, unseen geometry, motion or physical realism"}


def repair_loop(graph, reference, output, *, candidates=(), blender="blender",
                width=None,height=None,samples=8,limits=None,max_candidates=8):
    """Evaluate bounded, independent patch proposals against one pinned reference."""
    if not isinstance(candidates,(list,tuple)) or len(candidates)>max_candidates or not 0<=max_candidates<=8:
        raise ValueError("invalid candidate budget")
    ref_rgb,_=read_png(reference)
    h,w=ref_rgb.shape[:2]
    width=w if width is None else width;height=h if height is None else height
    if (width,height)!=(w,h):raise ValueError("render and reference dimensions must match")
    t=thresholds(limits)
    root=Path(output).absolute()
    if root.exists():raise FileExistsError(root)
    root.mkdir(parents=True)
    runs=[];best=None
    try:
        for i in range(len(candidates)+1):
            if i==0:
                candidate=graph;patches=[]
            else:
                proposal=candidates[i-1]
                if (not isinstance(proposal,dict) or set(proposal)!={"source_hash","patches"}
                        or proposal["source_hash"]!=graph.source_hash):
                    raise ValueError("candidate must bind the original source hash")
                patches=proposal["patches"]
                candidate=apply_patches(graph,patches,expected_source_hash=graph.source_hash).graph
            folder=root/f"run-{i:02d}"
            receipt=execute(candidate,folder,blender=blender,width=width,height=height,
                            samples=samples,artifacts=("png",))
            score=compare(folder/"render.png",reference,limits=t)
            eligible=receipt["structural_pass"]
            passed=eligible and score["passed"]
            row={"index":i,"source_hash":candidate.source_hash,"patches":patches,
                 "geometry_passed":eligible,"score":score,"passed":passed}
            runs.append(row)
            # A stable, explicit lexicographic choice; ties retain the earlier run.
            rank=(not passed,score["metrics"]["linear_rmse"],-score["metrics"]["ssim"],i)
            if eligible and (best is None or rank<best[0]):best=(rank,i)
            if passed:break
        result={"protocol":"forge.reference-loop/1","base_hash":graph.source_hash,
                "reference":file_hash(reference),"runs":runs,
                "selected":None if best is None else best[1],
                "passed":any(r["passed"] for r in runs),"physical_proof":False,
                "realism_pass":False,"model_calls_in_verifier":0,"proposal_cost":"not measured",
                "note":"Only supplied independent patches were tested; no identity or physical proof."}
        (root/"loop.json").write_bytes(canonical(result))
        return result
    except BaseException:
        # Preserve partial runs as diagnostics; never emit a passing receipt.
        (root/"incomplete.txt").write_text("Reference loop did not complete.\n")
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate",type=Path);p.add_argument("reference",type=Path)
    p.add_argument("--limits",type=Path)
    a=p.parse_args()
    limits=json.loads(a.limits.read_text()) if a.limits else None
    r=compare(a.candidate,a.reference,limits=limits)
    print(json.dumps(r,indent=2,allow_nan=False))
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":
    main()

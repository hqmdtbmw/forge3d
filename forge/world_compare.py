"""Pixel and edge comparison for same-view reference renders.

Exact equality is the default gate. This does not establish photographic
realism or justify any perceptual loss; independent held-out review is separate.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from .world_assets import file_hash
from .world_graph import digest

def compare(a,b):
    with Image.open(a) as im: x=np.asarray(im.convert("RGB"),dtype=np.int16)
    with Image.open(b) as im: y=np.asarray(im.convert("RGB"),dtype=np.int16)
    if x.shape!=y.shape:raise ValueError("render dimensions differ")
    d=np.abs(x-y);changed=np.any(d!=0,axis=2)
    # Max tile error exposes small local failures hidden by whole-image MAE.
    tile=[]
    for r in range(0,x.shape[0],64):
        for c in range(0,x.shape[1],64):
            tile.append(float(d[r:r+64,c:c+64].mean()))
    lx=x.mean(2);ly=y.mean(2)
    edge=float(np.mean(np.abs(np.diff(lx,axis=0)-np.diff(ly,axis=0))))+float(
        np.mean(np.abs(np.diff(lx,axis=1)-np.diff(ly,axis=1))))
    return {"source_sha256":file_hash(a)[0],"candidate_sha256":file_hash(b)[0],
            "resolution":[x.shape[1],x.shape[0]],"pixels":int(changed.size),
            "changed_pixels":int(changed.sum()),"mean_abs_rgb":float(d.mean()),
            "max_abs_rgb":int(d.max()),"p99_abs_rgb":float(np.percentile(d,99)),
            "max_64px_tile_mean_abs":max(tile),"edge_difference":edge,
            "exact":not bool(changed.any())}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--pair",nargs=2,action="append",required=True)
    p.add_argument("--out",required=True)
    a=p.parse_args()
    pairs=[compare(*p) for p in a.pair]
    report={"protocol":"forge.render-comparison/1","pairs":pairs,
            "exact_all":all(x["exact"] for x in pairs),
            "realism":"not evaluated","held_out_coverage":"not established by this tool"}
    report["sha256"]=digest(report)
    Path(a.out).write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if report["exact_all"] else 1

if __name__=="__main__":raise SystemExit(main())

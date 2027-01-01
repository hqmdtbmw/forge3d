"""Deterministic near-field detail compiler for a newly chosen camera.

An ordinary camera edit does not move the world. This explicit operation
regenerates detail in a region from the same measured land-cover and elevation.
Cell seeds are world-space stable, so overlapping regions reuse the same layout.
It is not a renderer or a claim that generated plants are surveyed specimens.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import tempfile
import numpy as np
from .world_assets import file_hash
from .world_graph import digest, _safe_new_directory


def cell_rng(seed, kind, x, y):
    key=f"{seed}:{kind}:{x}:{y}".encode()
    return np.random.default_rng(int.from_bytes(hashlib.sha256(key).digest()[:8],"little"))


def near_water(wet, radius=6):
    # No wraparound: source tile edges must not leak wetness to the other side.
    nr,nc=wet.shape;out=np.zeros((nr,nc),dtype=bool)
    for dy in range(-radius,radius+1):
        for dx in range(-radius,radius+1):
            if dx*dx+dy*dy>radius*radius:continue
            y0,y1=max(0,dy),min(nr,nr+dy)
            x0,x1=max(0,dx),min(nc,nc+dx)
            out[y0:y1,x0:x1] |= wet[y0-dy:y1-dy,x0-dx:x1-dx]
    return out


def camera_clearance(kind, distance, clearance_m):
    """Keep trunks and canopy away from a deliberately placed camera."""
    return distance >= clearance_m if kind in ("trees", "young", "broadleaf") else distance > 1


def compile_detail(source, destination, camera, seed=20270101, clearance_m=12.):
    source=Path(source)
    meta=json.loads((source/"scene.json").read_text())
    if file_hash(source/"world.npz")[0]!=meta["world_npz_sha256"]:
        raise ValueError("source world hash mismatch")
    if (not isinstance(camera,dict) or set(camera)!={"position","look_at","lens_mm"}
        or len(camera["position"])!=3 or len(camera["look_at"])!=3
        or not np.isfinite([*camera["position"],*camera["look_at"],camera["lens_mm"]]).all()
        or camera["position"]==camera["look_at"] or camera["lens_mm"]<=0):
        raise ValueError("invalid camera")
    with np.load(source/"world.npz",allow_pickle=False) as z:
        a={k:z[k] for k in z.files}
    h,cover,wet=a["height"],a["forest"],a["water"].astype(bool)
    nr,nc=h.shape;w,ht=meta["width_m"],meta["height_m"]
    dy,dx=ht/(nr-1),w/(nc-1)
    gy,gx=np.gradient(h,dy,dx);slope=np.hypot(gx,gy)
    bank=near_water(wet,6)
    cx,cy,_=camera["position"]
    if not math.isfinite(clearance_m) or not 0 < clearance_m < 75:
        raise ValueError("camera clearance must be between 0 and 75 metres")
    if not (-w/2<cx<w/2 and -ht/2<cy<ht/2):raise ValueError("camera outside source tile")
    def sample(x,y):
        col=np.clip((x/w+.5)*(nc-1),0,nc-1)
        row=np.clip((.5-y/ht)*(nr-1),0,nr-1)
        c,r=col.astype(int),row.astype(int)
        c1,r1=np.minimum(c+1,nc-1),np.minimum(r+1,nr-1)
        fx,fy=col-c,row-r
        z=(1-fy)*((1-fx)*h[r,c]+fx*h[r,c1])+fy*((1-fx)*h[r1,c]+fx*h[r1,c1])
        return z,r,c
    # radius, cell size, candidate count per cell, minimum terrain separation.
    settings={"trees":(320.,10.,3,4.),"grass":(100.,4.,50,.25),
              "ferns":(85.,5.,12,.5),"young":(180.,8.,4,1.),
              "broadleaf":(220.,10.,3,3.),"rocks":(140.,8.,3,1.)}
    for kind,(radius,cell,n,spacing) in settings.items():
        old=a[kind]
        distance=np.hypot(old[:,0]-cx,old[:,1]-cy)
        keep=old[distance>radius].copy()
        parts=[];occupied=set()
        ix0,ix1=math.floor((cx-radius)/cell),math.floor((cx+radius)/cell)
        iy0,iy1=math.floor((cy-radius)/cell),math.floor((cy+radius)/cell)
        for ix in range(ix0,ix1+1):
            for iy in range(iy0,iy1+1):
                rng=cell_rng(seed,kind,ix,iy)
                x=(ix+rng.random(n))*cell;y=(iy+rng.random(n))*cell
                dist=np.hypot(x-cx,y-cy)
                z,r,c=sample(x,y)
                valid=(dist<=radius)&camera_clearance(kind,dist,clearance_m)&(np.abs(x)<w/2)&(np.abs(y)<ht/2)&~wet[r,c]
                if kind=="trees":prob=np.clip((cover[r,c]-.12)/.65,0,1)*.85;limit=.85
                elif kind=="broadleaf":prob=bank[r,c]*np.clip(cover[r,c]+.15,0,1)*.65;limit=.65
                elif kind=="young":prob=np.clip(cover[r,c]*.65,0,.65);limit=.8
                elif kind=="grass":prob=np.clip(1-cover[r,c]*.55,0,1)*.75;limit=.7
                elif kind=="ferns":prob=np.clip(cover[r,c]+bank[r,c]*.3,0,1)*.6;limit=.65
                else:prob=np.clip(slope[r,c]+.08,0,1)*.45;limit=1.5
                valid &= (slope[r,c]<limit)&(rng.random(n)<prob)
                if not valid.any():continue
                xx,yy,zz,dd=x[valid],y[valid],z[valid],dist[valid]
                rot=rng.uniform(0,math.tau,len(xx))
                ranges={"trees":(.72,1.5),"grass":(.7,1.4),"ferns":(.65,1.2),
                        "young":(.12,.38),"broadleaf":(1.3,2.5),"rocks":(.15,1.1)}
                lo,hi=ranges[kind];scale=rng.uniform(lo,hi,len(xx))
                variant=rng.integers(0,3,len(xx)) if kind in ("trees","young") else np.zeros(len(xx))
                for row in np.stack([xx,yy,zz,rot,scale,variant,dd],axis=1):
                    key=(math.floor(row[0]/spacing),math.floor(row[1]/spacing))
                    if key in occupied:continue
                    occupied.add(key);parts.append(row)
        new=np.asarray(parts,dtype=np.float32).reshape(-1,7)
        combined=np.concatenate([keep,new],axis=0)
        combined[:,6]=np.hypot(combined[:,0]-cx,combined[:,1]-cy)
        a[kind]=combined
    def write(out):
        np.savez_compressed(out/"world.npz",**a)
        for name in ("forest-mask.png","water-mask.png"):shutil.copyfile(source/name,out/name)
        result=dict(meta,camera=camera,world_npz_sha256=file_hash(out/"world.npz")[0])
        result.pop("compile_seconds",None)
        result["counts"]=dict(meta["counts"],**{("young_trees" if k=="young" else k):len(a[k]) for k in settings})
        result["detail_recipe"]={"protocol":"forge.near-detail/1","seed":seed,
            "camera_clearance_m":clearance_m,
            "source_world_sha256":meta["world_npz_sha256"],"camera":camera,
            "settings":{k:list(v) for k,v in settings.items()}}
        (out/"scene.json").write_text(json.dumps(result,indent=2)+"\n")
    return _safe_new_directory(destination,write)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",required=True);p.add_argument("--out",required=True)
    p.add_argument("--camera-json",required=True);p.add_argument("--seed",type=int,default=20270101)
    p.add_argument("--camera-clearance-m",type=float,default=12.)
    a=p.parse_args()
    c=json.loads(Path(a.camera_json).read_text())
    print(compile_detail(a.source,a.out,c,a.seed,a.camera_clearance_m))
if __name__=="__main__":main()

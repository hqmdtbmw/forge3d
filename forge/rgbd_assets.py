"""Hash-bound RGB-D source manifests. No URLs are fetched by the engine."""
from __future__ import annotations
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from .scenegraph import canonical
from .merkle_arrays import put_bytes

PROTOCOL="forge.rgbd-source/1"
PROVENANCE="forge.rgbd-fusion-provenance/1"
SHA=re.compile(r"[0-9a-f]{64}\Z")
MAX_PNG=16*1024*1024


def ref(r):
    if (not isinstance(r,dict) or set(r)!={"object","bytes"} or
        not isinstance(r["object"],str) or not SHA.fullmatch(r["object"]) or
        type(r["bytes"])!=int or not 33<=r["bytes"]<=MAX_PNG):
        raise ValueError("invalid RGB-D source reference")
    return r


def rigid(m):
    a=np.asarray(m,dtype=float)
    if (a.shape!=(4,4) or not np.isfinite(a).all() or
        not np.allclose(a[3],[0,0,0,1],rtol=0,atol=1e-9) or
        not np.allclose(a[:3,:3].T@a[:3,:3],np.eye(3),rtol=0,atol=1e-5) or
        abs(np.linalg.det(a[:3,:3])-1)>1e-5):
        raise ValueError("camera pose must be a proper rigid transform")
    return a


def validate(m):
    if (not isinstance(m,dict) or set(m)!={"protocol","source","config","frames"} or
        m["protocol"]!=PROTOCOL):raise ValueError("invalid RGB-D manifest")
    source=m["source"]
    if (not isinstance(source,dict) or set(source)!={"name","url","license","attribution"} or
        any(not isinstance(s,str) or not 1<=len(s)<=2048 for s in source.values())):
        raise ValueError("source attribution required")
    c=m["config"]
    if (not isinstance(c,dict) or set(c)!={"bounds","voxel_m","truncation_m","min_weight",
        "depth_range_m","depth_units_per_m","color_tolerance_m","max_time_delta_s"}):raise ValueError("invalid RGB-D config")
    bounds=np.asarray(c["bounds"],float);dr=np.asarray(c["depth_range_m"],float)
    def number(x):return type(x) in (int,float) and math.isfinite(x)
    if (bounds.shape!=(2,3) or not np.isfinite(bounds).all() or np.any(bounds[1]<=bounds[0]) or
        dr.shape!=(2,) or not np.isfinite(dr).all() or not 0<dr[0]<dr[1] or
        not number(c["voxel_m"]) or not .005<=c["voxel_m"]<=1 or
        not number(c["truncation_m"]) or not 2*c["voxel_m"]<=c["truncation_m"]<=20*c["voxel_m"] or
        type(c["min_weight"])!=int or not 1<=c["min_weight"]<=32 or
        not number(c["depth_units_per_m"]) or c["depth_units_per_m"]<=0 or
        not number(c["color_tolerance_m"]) or c["color_tolerance_m"]<=0 or
        not number(c["max_time_delta_s"]) or not 0<c["max_time_delta_s"]<=1):
        raise ValueError("invalid RGB-D bounds or thresholds")
    extent=(bounds[1]-bounds[0])/c["voxel_m"]
    if not np.isfinite(extent).all() or np.any(extent>2_000_000):
        raise ValueError("RGB-D volume exceeds voxel budget")
    shape=np.ceil(extent).astype(int)+1
    if math.prod(int(x) for x in shape)>2_000_000:raise ValueError("RGB-D volume exceeds voxel budget")
    frames=m["frames"]
    if not isinstance(frames,list) or not 1<=len(frames)<=32 or c["min_weight"]>len(frames):
        raise ValueError("invalid RGB-D frame count")
    seen=set()
    for f in frames:
        if (not isinstance(f,dict) or set(f)!={"id","depth","rgb","intrinsics","camera_to_world","timestamps"} or
            not isinstance(f["id"],str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",f["id"]) or f["id"] in seen):
            raise ValueError("invalid RGB-D frame")
        seen.add(f["id"]);ref(f["depth"]);ref(f["rgb"]);rigid(f["camera_to_world"])
        k=f["intrinsics"];ts=f["timestamps"]
        if (not isinstance(k,list) or len(k)!=4 or not all(number(x) for x in k) or min(k[:2])<=0 or
            not isinstance(ts,dict) or set(ts)!={"depth","rgb","pose"} or not all(number(x) for x in ts.values())):
            raise ValueError("invalid RGB-D calibration or timestamps")
        if max(abs(ts["rgb"]-ts["depth"]),abs(ts["pose"]-ts["depth"]))>c["max_time_delta_s"]:
            raise ValueError("RGB-D frame timestamps exceed alignment budget")
    return m


def write_manifest(source,config,frames,blobs):
    """Ingest explicit local PNG files; the resulting manifest pins every byte."""
    rows=[]
    for f in frames:
        def store(path):
            path=Path(path)
            if path.stat().st_size>MAX_PNG:raise ValueError("RGB-D PNG exceeds budget")
            raw=path.read_bytes()
            if not raw.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("RGB-D source must be PNG")
            return put_bytes(raw,blobs,True)
        rows.append({**{k:f[k] for k in ("id","intrinsics","camera_to_world","timestamps")},
                     "depth":store(f["depth"]),"rgb":store(f["rgb"])})
    m=validate({"protocol":PROTOCOL,"source":source,"config":config,"frames":rows})
    raw=canonical(m);r=put_bytes(raw,blobs,True)
    return {"protocol":PROVENANCE,"bundle_hash":r["object"],"bytes":r["bytes"]}


def read_manifest(provenance,blobs):
    if (not isinstance(provenance,dict) or set(provenance)!={"protocol","bundle_hash","bytes"} or
        provenance["protocol"]!=PROVENANCE or not isinstance(provenance["bundle_hash"],str) or
        not SHA.fullmatch(provenance["bundle_hash"]) or type(provenance["bytes"])!=int or
        not 1<=provenance["bytes"]<=1024*1024):raise ValueError("invalid RGB-D provenance")
    path=blobs.verify(provenance["bundle_hash"],provenance["bytes"]);raw=path.read_bytes()
    m=validate(json.loads(raw))
    if canonical(m)!=raw:raise ValueError("noncanonical RGB-D manifest")
    return m


def references(manifest):
    return {r["object"]:r["bytes"] for f in manifest["frames"] for r in (f["depth"],f["rgb"])}

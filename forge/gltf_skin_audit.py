"""Read core GLB skin streams without silently truncating extra influences."""
import json,struct
from pathlib import Path
import numpy as np


def inspect(path):
    path=Path(path)
    if not 20<=path.stat().st_size<=512*1024*1024:raise ValueError("invalid GLB size")
    raw=path.read_bytes()
    if len(raw)<20 or len(raw)>512*1024*1024:raise ValueError("invalid GLB size")
    magic,version,total=struct.unpack_from("<4sII",raw)
    if magic!=b"glTF" or version!=2 or total!=len(raw):raise ValueError("invalid GLB header")
    pos=12;chunks={}
    while pos<len(raw):
        if pos+8>len(raw):raise ValueError("short chunk header")
        n,t=struct.unpack_from("<II",raw,pos);pos+=8
        if n%4 or pos+n>len(raw) or t in chunks:raise ValueError("invalid GLB chunk")
        chunks[t]=memoryview(raw)[pos:pos+n];pos+=n
    if 0x4e4f534a not in chunks or 0x004e4942 not in chunks:raise ValueError("JSON and BIN required")
    doc=json.loads(bytes(chunks[0x4e4f534a]).decode("utf-8").rstrip(" \x00"))
    binary=chunks[0x004e4942]
    if len(doc.get("buffers",[]))!=1 or "uri" in doc["buffers"][0] or doc["buffers"][0]["byteLength"]>len(binary):
        raise ValueError("single embedded buffer required")
    def index(i,seq):
        if type(i) is not int or not 0<=i<len(seq):raise ValueError("invalid glTF index")
        return seq[i]
    def array(i,role):
        a=index(i,doc["accessors"])
        if a.get("type")!="VEC4" or "sparse" in a:raise ValueError("unsupported skin accessor")
        ct=a["componentType"];norm=a.get("normalized",False)
        if role=="joint" and (ct not in (5121,5123) or norm):raise ValueError("invalid joint format")
        if role=="weight" and not ((ct==5126 and not norm) or (ct in (5121,5123) and norm)):
            raise ValueError("invalid weight format")
        dt=np.dtype({5121:"u1",5123:"<u2",5126:"<f4"}[ct]);v=index(a["bufferView"],doc["bufferViews"])
        count=a["count"];vo=v.get("byteOffset",0);ao=a.get("byteOffset",0);size=v["byteLength"]
        stride=v.get("byteStride",4*dt.itemsize)
        if (type(count) is not int or not 1<=count<=2_000_000 or v.get("buffer",0)!=0 or
            min(vo,ao,size)<0 or vo+size>len(binary) or stride<4*dt.itemsize or
            (vo+ao)%dt.itemsize or stride%dt.itemsize or ao+(count-1)*stride+4*dt.itemsize>size):
            raise ValueError("invalid skin buffer bounds")
        out=np.ndarray((count,4),dtype=dt,buffer=binary,offset=vo+ao,
                       strides=(stride,dt.itemsize)).copy()
        if role=="weight":
            out=out.astype(float)
            if norm:out/=np.iinfo(dt).max
        return out
    rows=[]
    for ni,node in enumerate(doc.get("nodes",[])):
        if "skin" not in node:continue
        skin=index(node["skin"],doc["skins"]);joint_count=len(skin["joints"])
        if not joint_count or "mesh" not in node:raise ValueError("invalid skinned node")
        for pi,prim in enumerate(index(node["mesh"],doc["meshes"])["primitives"]):
            attrs=prim["attributes"];sets=sorted(int(k[7:]) for k in attrs if k.startswith("JOINTS_"))
            if not sets or sets!=list(range(len(sets))) or len(sets)>8:raise ValueError("invalid joint sets")
            if {k for k in attrs if k.startswith("WEIGHTS_")}!={f"WEIGHTS_{i}" for i in sets}:
                raise ValueError("unpaired skin streams")
            j=np.concatenate([array(attrs[f"JOINTS_{i}"],"joint") for i in sets],axis=1)
            w=np.concatenate([array(attrs[f"WEIGHTS_{i}"],"weight") for i in sets],axis=1)
            if "POSITION" not in attrs or index(attrs["POSITION"],doc["accessors"]).get("count")!=len(w):
                raise ValueError("position and skin counts differ")
            if (not np.isfinite(w).all() or np.any(w<0) or np.any((j>=joint_count)&(w>0)) or
                np.max(np.abs(w.sum(axis=1)-1))>.01):
                raise ValueError("invalid skin values")
            active=(w>1e-6).sum(axis=1)
            rows.append({"node":ni,"primitive":pi,"vertices":len(w),"sets":len(sets),
              "max_active":int(active.max()),"vertices_over_four":int((active>4).sum()),
              "max_weight_sum_error":float(np.abs(w.sum(axis=1)-1).max())})
    if not rows:raise ValueError("no skinned primitives")
    return {"protocol":"forge.glb-skin-stream-audit/1","primitives":rows,
            "max_active":max(r["max_active"] for r in rows),
            "vertices_over_four":sum(r["vertices_over_four"] for r in rows)}

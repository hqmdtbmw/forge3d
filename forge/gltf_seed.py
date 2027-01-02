"""Import static glTF triangle geometry as an explicitly loss-aware FORGE seed.

The original glTF and its complete core resource closure are retained verbatim
in the bundle. Appearance streams are NOT rendered by this seed adapter.
Unsupported animation, skin, morph, extension and non-triangle semantics fail
closed. This is not a learned image-to-3D model.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.parse import unquote_to_bytes

import numpy as np

from .assets import AssetRoot
from . import gltf_inventory as gi
from .scenegraph import canonical,compile_graph,digest
from .scenegraph_edits import graph_document

MAX_SOURCE=64*1024*1024
MAX_CLOSURE=256*1024*1024


def _sha(raw):return hashlib.sha256(raw).hexdigest()


def _capture(path,root):
    path=Path(path);assets=AssetRoot(root);name=assets.source_name(path)
    def read(n,limit):
        with assets.open(n) as f:
            before=os.fstat(f.fileno())
            if before.st_size>limit:raise ValueError("source resource exceeds budget")
            raw=f.read(limit+1);after=os.fstat(f.fileno())
            if (len(raw)>limit or (before.st_size,before.st_mtime_ns,before.st_ino)!=
                (after.st_size,after.st_mtime_ns,after.st_ino)):raise ValueError("source changed during read")
        return raw
    raw=read(name,MAX_SOURCE)
    inventory=gi.inventory(path,root)
    if _sha(raw)!=inventory["source"]["sha256"] or not inventory["core_resources_complete"]:
        raise ValueError("source closure is incomplete or changed")
    if not inventory["extension_resources_verified"]:
        raise ValueError("glTF extensions or unknown chunks require a typed adapter")
    files={name:raw}
    for row in inventory["resources"]:
        if row["storage"]=="external":
            n=row["path"];data=read(n,32*1024*1024)
            if _sha(data)!=row["sha256"] or len(data)!=row["bytes"]:
                raise ValueError("external resource changed")
            if n in files and files[n]!=data:raise ValueError("source path collision")
            files[n]=data
    if sum(map(len,files.values()))>MAX_CLOSURE:raise ValueError("source closure exceeds budget")
    doc,binary,_=gi._container(io.BytesIO(raw),len(raw),path.suffix)
    buffers=[]
    resources={r["index"]:r for r in inventory["resources"] if r["role"]=="buffer"}
    for i,b in enumerate(doc.get("buffers",[])):
        row=resources[i];storage=row["storage"]
        if storage=="external":data=files[row["path"]]
        elif storage=="glb-bin":data=raw[binary["offset"]:binary["offset"]+row["declared_bytes"]]
        elif storage=="data-uri":
            head,_,payload=b["uri"].partition(",")
            data=unquote_to_bytes(payload)
            if head.lower().endswith(";base64"):data=base64.b64decode(data,validate=True)
        else:raise ValueError("unsupported buffer storage")
        if len(data)<b["byteLength"]:raise ValueError("short buffer")
        buffers.append(data[:b["byteLength"]])
    return name,files,doc,buffers,inventory


def _accessor(doc,buffers,i,kind):
    aa=doc.get("accessors",[])
    gi._index(i,len(aa),"accessor");a=aa[i]
    if not isinstance(a,dict) or "sparse" in a or a.get("normalized",False):
        raise ValueError("sparse or normalized geometry requires a typed adapter")
    typ=a.get("type");component=a.get("componentType")
    if (kind=="position" and (typ!="VEC3" or component!=5126) or
        kind=="index" and (typ!="SCALAR" or component not in (5121,5123,5125))):
        raise ValueError("unsupported geometry accessor")
    width=3 if kind=="position" else 1
    dtype=np.dtype({5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[component])
    views=doc.get("bufferViews",[]);vi=gi._index(a.get("bufferView"),len(views),"bufferView")
    v=views[vi];bi=gi._index(v.get("buffer"),len(buffers),"buffer")
    count=gi._integer(a.get("count"),"accessor.count",1)
    if count>600_000:raise ValueError("accessor exceeds geometry budget")
    vo=gi._integer(v.get("byteOffset",0),"view offset")
    ao=gi._integer(a.get("byteOffset",0),"accessor offset")
    length=gi._integer(v.get("byteLength"),"view length",1)
    stride=gi._integer(v.get("byteStride",width*dtype.itemsize),"stride",1)
    if (vo+length>len(buffers[bi]) or stride<width*dtype.itemsize or stride%dtype.itemsize or
        (vo+ao)%dtype.itemsize or ao+(count-1)*stride+width*dtype.itemsize>length):
        raise ValueError("accessor exceeds or misaligns buffer view")
    out=np.ndarray((count,width),dtype=dtype,buffer=buffers[bi],offset=vo+ao,
                   strides=(stride,dtype.itemsize)).copy()
    if not np.isfinite(out).all():raise ValueError("non-finite geometry")
    return out[:,0] if width==1 else out


def _transform(n):
    if not isinstance(n,dict):raise ValueError("invalid node")
    if "matrix" in n:
        if any(k in n for k in ("translation","rotation","scale")):raise ValueError("mixed node transforms")
        m=np.asarray(n["matrix"],float)
        if m.size!=16:raise ValueError("invalid node matrix")
        m=m.reshape(4,4,order="F")
    else:
        from .skin_kernel import _rotation
        t=np.asarray(n.get("translation",[0,0,0]),float)
        q=np.asarray(n.get("rotation",[0,0,0,1]),float)
        s=np.asarray(n.get("scale",[1,1,1]),float)
        if t.shape!=(3,) or q.shape!=(4,) or s.shape!=(3,) or not np.isfinite(q).all():
            raise ValueError("invalid node transform")
        norm=np.linalg.norm(q)
        if abs(norm-1)>1e-4:raise ValueError("non-unit node rotation")
        m=np.eye(4);m[:3,:3]=_rotation(q/norm)@np.diag(s);m[:3,3]=t
    if (not np.isfinite(m).all() or not np.allclose(m[3],[0,0,0,1],rtol=0,atol=1e-12)
        or abs(np.linalg.det(m[:3,:3]))<1e-12):
        raise ValueError("non-affine or singular node transform")
    return m


def compile_source(path,asset_root,*,allow_source_only=False):
    if type(allow_source_only)!=bool:raise ValueError("source-only policy must be boolean")
    name,files,doc,buffers,inventory=_capture(path,asset_root)
    if doc.get("skins") or doc.get("animations"):
        raise ValueError("skinned/animated glTF needs the character adapter; no static flattening")
    scenes=doc.get("scenes",[]);nodes=doc.get("nodes",[]);meshes=doc.get("meshes",[])
    if len(nodes)>20_000:raise ValueError("scene node budget exceeded")
    scene=gi._index(doc.get("scene",0),len(scenes),"scene")
    if len(scenes)!=1:raise ValueError("select a single-scene glTF before import")
    prefix="gltf."+inventory["source"]["sha256"][:16]
    out=[];instances=[];mappings=[];loss=set();seen=set();geometry={};materials={}
    counts={"vertices":0,"triangles":0}
    def add(id,kind,params,inputs=()):
        out.append({"id":id,"kind":kind,"params":params,"inputs":list(inputs)})
        return id
    def material(i):
        if i in materials:return materials[i]
        mats=doc.get("materials",[])
        mat={} if i is None else mats[gi._index(i,len(mats),"material")]
        pbr=mat.get("pbrMetallicRoughness",{})
        color=pbr.get("baseColorFactor",[1,1,1,1])
        if (not isinstance(color,list) or len(color)!=4 or
            any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in color)):
            raise ValueError("invalid base colour")
        if color[3]!=1 or mat.get("alphaMode","OPAQUE")!="OPAQUE":loss.add("material.alpha")
        if pbr.get("baseColorTexture") is not None:loss.add("material.base_color_texture")
        if pbr.get("metallicRoughnessTexture") is not None:loss.add("material.metal_rough_texture")
        if pbr.get("metallicFactor",1)!=0 or pbr.get("roughnessFactor",1)!=.5:
            loss.add("material.metal_rough_factors")
        for k in ("normalTexture","occlusionTexture","emissiveTexture","emissiveFactor","doubleSided"):
            if k in mat:loss.add("material."+k)
        unknown=set(mat)-{"name","pbrMetallicRoughness","normalTexture","occlusionTexture",
                         "emissiveTexture","emissiveFactor","doubleSided","alphaMode","alphaCutoff","extras"}
        unknown|=set(pbr)-{"baseColorFactor","baseColorTexture","metallicRoughnessTexture",
                           "metallicFactor","roughnessFactor","extras"}
        if unknown:raise ValueError("unsupported material fields: "+",".join(sorted(unknown)))
        mid=prefix+".mat."+("default" if i is None else str(i))
        add(mid,"material",{"albedo":color[:3]});materials[i]=mid
        return mid
    def walk(i,parent,path_ids):
        if len(path_ids)>64:raise ValueError("source node depth exceeds budget")
        gi._index(i,len(nodes),"node")
        if i in seen:raise ValueError("cyclic or multiply parented glTF node")
        seen.add(i);n=nodes[i]
        if "skin" in n or "weights" in n:raise ValueError("skinned or morphed node")
        world=parent@_transform(n)
        if "camera" in n:loss.add("scene.camera")
        if "mesh" in n:
            mi=gi._index(n["mesh"],len(meshes),"mesh");m=meshes[mi]
            if m.get("weights"):raise ValueError("morph weights unsupported")
            linear=world[:3,:3];translation=world[:3,3].tolist()
            if not np.allclose(linear,np.eye(3),rtol=0,atol=1e-12):
                loss.add("scene.linear_transform_baked")
            linear_id=digest(linear.tolist())[:32]
            for pi,prim in enumerate(m.get("primitives",[])):
                if prim.get("mode",4)!=4 or prim.get("targets"):
                    raise ValueError("only static triangle primitives are supported")
                attrs=prim.get("attributes",{})
                if "POSITION" not in attrs or any(k.startswith(("JOINTS_","WEIGHTS_")) for k in attrs):
                    raise ValueError("missing positions or skinned primitive")
                for k in attrs:
                    if k!="POSITION":loss.add("geometry."+k)
                key=(mi,pi,linear_id)
                if key not in geometry:
                    positions=_accessor(doc,buffers,attrs["POSITION"],"position")
                    if len(positions)>100_000:raise ValueError("primitive exceeds vertex budget")
                    if "indices" in prim:indices=_accessor(doc,buffers,prim["indices"],"index")
                    else:indices=np.arange(len(positions))
                    if len(indices)%3 or len(indices)//3>200_000 or np.any(indices>=len(positions)):
                        raise ValueError("invalid triangle indices")
                    counts["vertices"]+=len(positions);counts["triangles"]+=len(indices)//3
                    if counts["vertices"]>200_000 or counts["triangles"]>400_000:
                        raise ValueError("total geometry budget exceeded")
                    positions=positions.astype(float)@linear.T
                    faces=indices.reshape(-1,3).astype(int)
                    if np.linalg.det(linear)<0:faces=faces[:,[0,2,1]]
                    gid=prefix+".mesh."+str(mi)+".p."+str(pi)+".x."+linear_id
                    params={"vertices":positions.tolist(),"triangles":faces.tolist(),
                            "vertex_ids":["v."+str(k) for k in range(len(positions))],
                            "face_ids":["f."+str(k) for k in range(len(faces))]}
                    add(gid,"surface",params);geometry[key]=gid
                gid=geometry[key];mid=material(prim.get("material"))
                inst=prefix+".node."+str(i)+".p."+str(pi)
                add(inst,"instance",{"translation":translation},[gid,mid]);instances.append(inst)
                mappings.append({"source_node":i,"source_mesh":mi,"source_primitive":pi,
                    "source_path":path_ids+[i],"world_matrix_column_major":world.T.reshape(-1).tolist(),
                    "geometry":gid,"instance":inst,"material":mid})
        for child in n.get("children",[]):walk(child,world,path_ids+[i])
    for i in scenes[scene].get("nodes",[]):walk(i,np.eye(4),[])
    if not instances:raise ValueError("scene has no supported geometry")
    if len(seen)!=len(nodes):loss.add("scene.unreferenced_nodes")
    if any(len(x["source_path"])>1 for x in mappings):loss.add("scene.hierarchy_flattened")
    if loss and not allow_source_only:
        raise ValueError("unrepresented source features require explicit geometry diagnostic: "+", ".join(sorted(loss)))
    group=add(prefix+".scene","group",{},instances)
    graph=compile_graph({"version":1,"nodes":out,"outputs":[group]})
    from .gltf_seed_verify import verify_geometry
    parity=verify_geometry(graph,doc,buffers,mappings)
    evidence={"protocol":"forge.gltf-seed/1","source_name":name,
              "source_files":{k:{"sha256":_sha(v),"bytes":len(v)} for k,v in sorted(files.items())},
              "inventory":inventory,"graph_hash":graph.source_hash,"mapping":mappings,
              "losses":[{"feature":x,"action":"retained-in-original-source-only",
                         "protected":True} for x in sorted(loss)],
              "geometry_mode":"triangle surfaces; transforms baked only for linear part",
              "geometry_parity":parity,
              "appearance_policy":"geometry-diagnostic" if allow_source_only else "strict",
              "full_fidelity_pass":False,"visual_realism":"FAIL","physical_timed_instant":"FAIL"}
    evidence["evidence_hash"]=digest(evidence)
    return graph,evidence,files


def write_bundle(path,asset_root,destination,*,allow_source_only=False):
    graph,evidence,files=compile_source(path,asset_root,allow_source_only=allow_source_only)
    dest=Path(destination).absolute()
    if dest.exists():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-gltf-seed-",dir=dest.parent) as td:
        root=Path(td)/"bundle";(root/"source").mkdir(parents=True)
        for name,raw in files.items():
            out=root/"source"/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
        (root/"scene.json").write_bytes(canonical(graph_document(graph)))
        (root/"evidence.json").write_bytes(canonical(evidence))
        verify_bundle(root)
        if dest.exists():raise FileExistsError(dest)
        root.rename(dest)
    return evidence


def verify_bundle(directory):
    root=Path(directory).resolve(strict=True)
    def local(name):
        p=root/name
        if p.is_symlink() or not p.resolve(strict=True).is_relative_to(root):
            raise ValueError("unsafe bundle path")
        return p
    bundle=AssetRoot(root)
    def read(name,limit):
        with bundle.open(name) as f:
            raw=f.read(limit+1)
        if len(raw)>limit:raise ValueError("bundle file exceeds budget")
        return raw
    e=json.loads(read("evidence.json",16*1024*1024))
    name=e["source_name"];source_root=local("source")
    source=source_root/name
    if not source.resolve(strict=True).is_relative_to(source_root.resolve()):
        raise ValueError("unsafe source path")
    graph,expected,_=compile_source(source,source_root,allow_source_only=e["appearance_policy"]=="geometry-diagnostic")
    stored=compile_graph(read("scene.json",256*1024*1024).decode("utf-8"))
    if e!=expected or stored.source_hash!=graph.source_hash:
        raise ValueError("glTF seed bundle differs from source replay")
    return {"verified":True,"graph_hash":graph.source_hash,"evidence_hash":e["evidence_hash"],
            "full_fidelity_pass":e["full_fidelity_pass"],"physical_proof":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("--asset-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--allow-source-only",action="store_true")
    a=p.parse_args()
    result=write_bundle(a.source,a.asset_root,a.out,allow_source_only=a.allow_source_only)
    print(json.dumps({"graph_hash":result["graph_hash"],"evidence_hash":result["evidence_hash"],
                      "losses":result["losses"],"full_fidelity_pass":result["full_fidelity_pass"]},indent=2))


if __name__=="__main__":main()

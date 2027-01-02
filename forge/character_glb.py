"""Export a canonical character as a separable, skinned glTF 2.0 binary.

This exports one character and one explicit motion, not the full world. The
canonical graph/journal remains the editable construction source.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import numpy as np

from .skin_kernel import matrices

POSITION_TOLERANCE_M=5e-6
EDGE_RELATIVE_TOLERANCE=1e-4
NORMAL_TOLERANCE_DEG=.1


def _position_loss(vertices,triangles):
    """Reject precision loss that could erase small parts at large coordinates."""
    v=np.asarray(vertices,dtype=np.float64)
    with np.errstate(over="ignore",invalid="ignore"):
        q=v.astype("<f4").astype(np.float64)
    if not np.isfinite(q).all():raise ValueError("position exceeds glTF float32 range")
    error=float(np.linalg.norm(q-v,axis=1).max())
    f=np.asarray(triangles,dtype=np.int64)
    edges=np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]))
    original=np.linalg.norm(v[edges[:,0]]-v[edges[:,1]],axis=1)
    encoded=np.linalg.norm(q[edges[:,0]]-q[edges[:,1]],axis=1)
    if np.any(original<=0) or np.any(encoded<=0):
        raise ValueError("glTF float32 collapses a source edge")
    relative=float(np.max(np.abs(encoded-original)/original))
    def normals(points):
        a,b,c=(points[f[:,i]] for i in range(3))
        n=np.cross(b-a,c-a);length=np.linalg.norm(n,axis=1)
        if np.any(length<=1e-15):raise ValueError("glTF float32 degenerates a source triangle")
        return n/length[:,None]
    dot=np.sum(normals(v)*normals(q),axis=1)
    angle=float(np.degrees(np.arccos(np.clip(dot,-1,1))).max())
    if error>POSITION_TOLERANCE_M or relative>EDGE_RELATIVE_TOLERANCE or angle>NORMAL_TOLERANCE_DEG:
        raise ValueError("glTF float32 position or edge loss exceeds gate")
    return {"format":"float32","max_error_m":error,"max_edge_relative_error":relative,
            "max_normal_angle_deg":angle,"position_gate_m":POSITION_TOLERANCE_M,
            "edge_relative_gate":EDGE_RELATIVE_TOLERANCE,"normal_gate_deg":NORMAL_TOLERANCE_DEG}


class Buffer:
    def __init__(self):
        self.data = bytearray()
        self.views = []
        self.accessors = []

    def add(self, values, component, shape, *, target=None, bounds=False):
        dtype = {5123:"<u2", 5125:"<u4", 5126:"<f4"}[component]
        with np.errstate(over="ignore", invalid="ignore"):
            a = np.asarray(values, dtype=dtype)
        if a.size == 0 or not np.isfinite(a).all():
            raise ValueError("empty or non-finite glTF accessor")
        self.data.extend(b"\0" * (-len(self.data) % 4))
        offset = len(self.data)
        self.data.extend(a.tobytes(order="C"))
        view = {"buffer":0, "byteOffset":offset, "byteLength":a.nbytes}
        if target is not None:
            view["target"] = target
        self.views.append(view)
        item = {"bufferView":len(self.views)-1, "componentType":component,
                "count":len(a), "type":shape}
        if bounds:
            b = a.reshape(len(a), -1)
            item.update(min=b.min(axis=0).tolist(), max=b.max(axis=0).tolist())
        self.accessors.append(item)
        return len(self.accessors)-1


def encode(graph, character_id, motion_id):
    char, motion = graph.nodes[character_id], graph.nodes[motion_id]
    if char.kind != "character" or motion.kind != "motion" or motion_id not in char.inputs:
        raise ValueError("select a character and its explicit motion")
    parts = [graph.nodes[k] for k in char.inputs if graph.nodes[k].kind in
             {"body","garment","hair","accessory"}]
    rig_id = motion.inputs[0]
    joints = graph.nodes[rig_id].spec()["params"]["joints"]
    if len(joints)>65535:
        raise ValueError("glTF joint index budget exceeded")
    joint_index = {j["id"]:i for i,j in enumerate(joints)}
    buf = Buffer()
    doc = {"asset":{"version":"2.0","generator":"iBOGin Labs FORGE character-glb/1"},
           "scene":0,"scenes":[{"nodes":[0]}],"nodes":[],"meshes":[],
           "materials":[],"skins":[],"animations":[]}
    root = {"name":character_id,"children":[],
            "extras":{"forge:id":character_id,"forge:source_hash":graph.source_hash}}
    doc["nodes"].append(root)
    if not parts:
        raise ValueError("empty character")
    first_inst = graph.nodes[parts[0].inputs[0]].spec()
    root["translation"] = first_inst["params"]["translation"]
    for j in joints:
        idx = len(doc["nodes"])
        entry = {"name":j["id"],"translation":j["translation"],"rotation":j["rotation"],
                 "extras":{"forge:joint_id":j["id"],"forge:rig_id":rig_id}}
        doc["nodes"].append(entry)
        if j["parent"] is None:
            root["children"].append(idx)
        else:
            doc["nodes"][1+joint_index[j["parent"]]].setdefault("children",[]).append(idx)
    rest = matrices(joints)
    # glTF MAT4 values are column-major, unlike NumPy's usual row-major arrays.
    inverse = [np.linalg.inv(rest[j["id"]]).T.reshape(16) for j in joints]
    ibm = buf.add(inverse,5126,"MAT4")
    skin = {"joints":list(range(1,len(joints)+1)), "inverseBindMatrices":ibm,
            "extras":{"forge:rig_id":rig_id}}
    roots = [1+i for i,j in enumerate(joints) if j["parent"] is None]
    if len(roots)==1:
        skin["skeleton"] = roots[0]
    doc["skins"].append(skin)
    material_indices = {}
    for part in parts:
        if part.inputs[1] != rig_id:
            raise ValueError("part uses another rig")
        skin_id = next((k for k in part.inputs[2:] if graph.nodes[k].kind=="skin"),None)
        pattern_id = next((k for k in part.inputs[2:] if graph.nodes[k].kind=="pattern"),None)
        if skin_id is None:
            raise ValueError("cannot export unbound character part")
        inst = graph.nodes[part.inputs[0]].spec()
        if inst["params"]["translation"] != root["translation"]:
            raise ValueError("character parts must share a frame")
        geom_id, mat_id = inst["inputs"]
        if graph.nodes[mat_id].kind!="material":
            raise ValueError("PBR material export requires a texture-aware glTF backend")
        geom = graph.nodes[geom_id]
        if geom.kind not in {"mesh","surface"}:
            raise ValueError("character export requires identified triangle geometry")
        p = geom.spec()["params"]
        if "streams" in p:raise ValueError("character GLB exporter must preserve vertex streams")
        precision=_position_loss(p["vertices"],p["triangles"])
        weights = graph.nodes[skin_id].spec()["params"]["weights"]
        ji, wt = [], []
        for vid in p["vertex_ids"]:
            row = weights[vid]
            ji.append([joint_index[x["joint"]] for x in row]+[0]*(4-len(row)))
            wt.append([x["weight"] for x in row]+[0.]*(4-len(row)))
        attrs = {"POSITION":buf.add(p["vertices"],5126,"VEC3",target=34962,bounds=True),
                 "JOINTS_0":buf.add(ji,5123,"VEC4",target=34962),
                 "WEIGHTS_0":buf.add(wt,5126,"VEC4",target=34962)}
        indices = np.asarray(p["triangles"],dtype=np.int64).reshape(-1)
        ix = buf.add(indices,5123 if len(p["vertices"])<=65535 else 5125,"SCALAR",target=34963)
        if mat_id not in material_indices:
            material_indices[mat_id] = len(doc["materials"])
            color = graph.nodes[mat_id].spec()["params"]["albedo"]
            doc["materials"].append({"name":mat_id,"extras":{"forge:id":mat_id},
                "doubleSided":True,"pbrMetallicRoughness":{"baseColorFactor":color+[1],
                "metallicFactor":0,"roughnessFactor":.5}})
        extra = {"forge:part_id":part.id,"forge:kind":part.kind,"forge:instance_id":inst["id"],
                 "forge:geometry_id":geom_id,"forge:skin_id":skin_id,
                 "forge:vertex_ids":p["vertex_ids"],"forge:face_ids":p["face_ids"],
                 "forge:position_precision":precision}
        if pattern_id:
            extra["forge:pattern_id"] = pattern_id
            extra["forge:pattern"] = graph.nodes[pattern_id].spec()["params"]
        mesh_idx = len(doc["meshes"])
        doc["meshes"].append({"name":part.id,"extras":extra,"primitives":[{
            "attributes":attrs,"indices":ix,"material":material_indices[mat_id],"mode":4}]})
        idx = len(doc["nodes"])
        doc["nodes"].append({"name":part.id,"mesh":mesh_idx,"skin":0,
                             "extras":{"forge:part_id":part.id}})
        root["children"].append(idx)
    animation = {"name":motion_id,"samplers":[],"channels":[],
                 "extras":{"forge:motion_id":motion_id}}
    mp = motion.spec()["params"]
    for track in mp["tracks"]:
        keys = [dict(k) for k in track["keys"]]
        if keys[0]["time"]>0:
            keys.insert(0,dict(keys[0],time=0.))
        if keys[-1]["time"]<mp["duration"]:
            keys.append(dict(keys[-1],time=mp["duration"]))
        times = np.asarray([k["time"] for k in keys],dtype="<f4")
        if not np.isfinite(times).all() or np.any(np.diff(times)<=0):
            raise ValueError("animation times collapse at glTF float32 precision")
        ti = buf.add(times,5126,"SCALAR",bounds=True)
        for field,typ in (("translation","VEC3"),("rotation","VEC4")):
            vals = [k[field] for k in keys]
            if field=="rotation":
                vals = [list(v) for v in vals]
                for i in range(1,len(vals)):
                    if np.dot(vals[i-1],vals[i])<0:
                        vals[i] = [-x for x in vals[i]]
            vi = buf.add(vals,5126,typ)
            sampler = len(animation["samplers"])
            animation["samplers"].append({"input":ti,"output":vi,"interpolation":"LINEAR"})
            animation["channels"].append({"sampler":sampler,"target":{
                "node":1+joint_index[track["joint"]],"path":field}})
    doc["animations"].append(animation)
    doc.update(buffers=[{"byteLength":len(buf.data)}],bufferViews=buf.views,accessors=buf.accessors)
    raw = json.dumps(doc,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
    raw += b" " * (-len(raw)%4)
    binary = bytes(buf.data) + b"\0" * (-len(buf.data)%4)
    total = 12+8+len(raw)+8+len(binary)
    return (struct.pack("<4sII",b"glTF",2,total)+struct.pack("<II",len(raw),0x4E4F534A)+raw+
            struct.pack("<II",len(binary),0x004E4942)+binary)


def write(graph, character_id, motion_id, path):
    data = encode(graph,character_id,motion_id)
    with Path(path).open("xb") as f:
        f.write(data)
    return len(data)

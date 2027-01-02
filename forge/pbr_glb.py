"""Loss-aware, static canonical PBR scene export to editable glTF 2.0 GLB.

This is a derived interchange representation, not the authoritative journal.
Only the explicit static mesh/group profile is accepted. No texture, vertex
stream or semantic part is silently dropped.
"""
from __future__ import annotations
import json
import struct
import numpy as np

from . import mesh_streams,pbr_kernel
from .character_glb import _position_loss
from .scenegraph import digest


class _Buffer:
    def __init__(self):
        self.data=bytearray();self.views=[];self.accessors=[]

    def view(self,raw,*,target=None,stride=None):
        self.data.extend(b"\0"*(-len(self.data)%4));offset=len(self.data)
        self.data.extend(raw)
        v={"buffer":0,"byteOffset":offset,"byteLength":len(raw)}
        if target is not None:v["target"]=target
        if stride is not None:v["byteStride"]=stride
        self.views.append(v)
        return len(self.views)-1

    def attribute(self,a,*,normalized=False,bounds=False,target=34962):
        a=np.ascontiguousarray(a)
        if a.ndim!=2 or a.shape[1] not in (2,3,4) or not len(a) or not np.isfinite(a).all():
            raise ValueError("invalid glTF vertex attribute")
        comp={"|u1":5121,"<u2":5123,"<f4":5126}.get(a.dtype.str)
        if comp is None:raise ValueError("unsupported glTF vertex component")
        if normalized != (comp!=5126):raise ValueError("invalid glTF normalization")
        row=a.shape[1]*a.dtype.itemsize
        stride=(row+3)//4*4
        if stride==row:raw=a.tobytes();stride_arg=None
        else:
            padded=np.zeros((len(a),stride),dtype="u1")
            padded[:,:row]=a.view("u1").reshape(len(a),row)
            raw=padded.tobytes();stride_arg=stride
        view=self.view(raw,target=target,stride=stride_arg)
        acc={"bufferView":view,"componentType":comp,"count":len(a),"type":"VEC"+str(a.shape[1])}
        if normalized:acc["normalized"]=True
        if bounds:acc.update(min=a.min(axis=0).tolist(),max=a.max(axis=0).tolist())
        self.accessors.append(acc)
        return len(self.accessors)-1

    def indices(self,triangles,vertex_count):
        a=np.asarray(triangles,dtype="<u2" if vertex_count<=65535 else "<u4").reshape(-1)
        view=self.view(a.tobytes(),target=34963)
        self.accessors.append({"bufferView":view,"componentType":5123 if a.dtype.itemsize==2 else 5125,
                               "count":len(a),"type":"SCALAR"})
        return len(self.accessors)-1


def encode(graph,blobs):
    """Return GLB bytes. Reject anything outside the static profile."""
    doc={"asset":{"version":"2.0","generator":"iBOGin Labs FORGE pbr-glb/1"},
         "scene":0,"scenes":[{"nodes":[]}],"nodes":[],"meshes":[],"materials":[],
         "textures":[],"images":[],"samplers":[]}
    buf=_Buffer();geom_cache={};mat_cache={};mesh_cache={};image_cache={};tex_cache={};sampler_cache={}
    visited=set();precision={}

    def geometry(key):
        if key in geom_cache:return geom_cache[key]
        n=graph.nodes[key]
        if n.kind not in ("mesh","surface"):raise ValueError("static PBR export requires triangle meshes")
        p=n.spec()["params"]
        if "streams" not in p:raise ValueError("static PBR export requires typed vertex streams")
        precision[key]=_position_loss(p["vertices"],p["triangles"])
        attrs={"POSITION":buf.attribute(np.asarray(p["vertices"],dtype="<f4"),bounds=True)}
        for role,d in sorted(p["streams"].items()):
            # Keep original normalized integer encodings, including padded VEC3.
            a=mesh_streams.read(role,d,blobs,decoded=False)
            attrs[role]=buf.attribute(a,normalized=d["normalized"])
        ix=buf.indices(p["triangles"],len(p["vertices"]))
        geom_cache[key]=(attrs,ix,p)
        return geom_cache[key]

    def texture(tid,slot):
        desc=graph.nodes[tid].spec()["params"]
        path=blobs.verify(desc["object"],desc["bytes"])
        pbr_kernel.validate_bytes(path,desc)
        sha=desc["object"]
        if sha not in image_cache:
            view=buf.view(path.read_bytes())
            image_cache[sha]=len(doc["images"])
            doc["images"].append({"bufferView":view,"mimeType":desc["mime"],
                                  "extras":{"forge:sha256":sha}})
        samp=slot["sampler"];sk=digest(samp)
        if sk not in sampler_cache:
            s={"wrapS":samp["wrap_s"],"wrapT":samp["wrap_t"]}
            if samp["mag"] is not None:s["magFilter"]=samp["mag"]
            if samp["min"] is not None:s["minFilter"]=samp["min"]
            sampler_cache[sk]=len(doc["samplers"]);doc["samplers"].append(s)
        tk=(tid,sk)
        if tk not in tex_cache:
            tex_cache[tk]=len(doc["textures"])
            doc["textures"].append({"source":image_cache[sha],"sampler":sampler_cache[sk],
                                    "extras":{"forge:texture_id":tid}})
        info={"index":tex_cache[tk],"texCoord":slot["texcoord"]}
        return info

    def material(key):
        if key in mat_cache:return mat_cache[key]
        n=graph.nodes[key]
        if n.kind!="pbr_material":raise ValueError("static PBR export requires PBR material")
        p=n.spec()["params"]
        m={"name":key,"extras":{"forge:id":key,"forge:normal_scale":p["normal_scale"],
                     "forge:occlusion_strength":p["occlusion_strength"],
                     "forge:alpha_cutoff":p["alpha_cutoff"]},"doubleSided":p["double_sided"],
           "alphaMode":p["alpha_mode"],
           "emissiveFactor":p["emissive"],"pbrMetallicRoughness":{
               "baseColorFactor":p["base_color"],"metallicFactor":p["metallic"],
               "roughnessFactor":p["roughness"]}}
        if p["alpha_mode"]=="MASK":m["alphaCutoff"]=p["alpha_cutoff"]
        for slot,tid in zip(p["slots"],n.inputs):
            role=slot["role"];info=texture(tid,slot)
            if role=="normal":info["scale"]=p["normal_scale"];m["normalTexture"]=info
            elif role=="occlusion":info["strength"]=p["occlusion_strength"];m["occlusionTexture"]=info
            elif role=="emissive":m["emissiveTexture"]=info
            elif role=="base_color":m["pbrMetallicRoughness"]["baseColorTexture"]=info
            elif role=="metal_rough":m["pbrMetallicRoughness"]["metallicRoughnessTexture"]=info
            else:raise ValueError("unknown PBR role")
        mat_cache[key]=len(doc["materials"]);doc["materials"].append(m)
        return mat_cache[key]

    def visit(key):
        if key in visited:raise ValueError("shared scene nodes need an explicit instance path")
        visited.add(key);n=graph.nodes[key];idx=len(doc["nodes"])
        entry={"name":key,"extras":{"forge:id":key,"forge:kind":n.kind}}
        doc["nodes"].append(entry)
        if n.kind=="group":
            entry["children"]=[visit(k) for k in n.inputs]
        elif n.kind=="instance":
            geom,mat=n.inputs;attrs,ix,p=geometry(geom)
            t=n.spec()["params"]["translation"]
            q=np.asarray(t,dtype="<f4").astype(float)
            if not np.isfinite(q).all() or np.linalg.norm(q-t)>5e-6:
                raise ValueError("translation exceeds float32 placement gate")
            entry["translation"]=t
            mk=(geom,mat)
            if mk not in mesh_cache:
                mesh_cache[mk]=len(doc["meshes"])
                doc["meshes"].append({"name":geom,"extras":{"forge:geometry_id":geom,
                    "forge:vertex_ids":p["vertex_ids"],"forge:face_ids":p["face_ids"],
                    "forge:position_precision":precision[geom]},
                    "primitives":[{"attributes":attrs,"indices":ix,"material":material(mat),"mode":4}]})
            entry["mesh"]=mesh_cache[mk]
        else:raise ValueError("static PBR export accepts only groups and instances")
        return idx

    doc["scenes"][0]["nodes"]=[visit(k) for k in graph.outputs]
    doc["scenes"][0]["extras"]={"forge:source_hash":graph.source_hash}
    # Empty optional glTF arrays are not valid schema values.
    for k in ("textures","images","samplers"):
        if not doc[k]:del doc[k]
    doc.update(buffers=[{"byteLength":len(buf.data)}],bufferViews=buf.views,accessors=buf.accessors)
    raw=json.dumps(doc,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
    raw+=b" "*(-len(raw)%4);binary=bytes(buf.data)+b"\0"*(-len(buf.data)%4)
    size=28+len(raw)+len(binary)
    if size>256*1024*1024:raise ValueError("GLB exceeds verified profile budget")
    return (struct.pack("<4sII",b"glTF",2,size)+struct.pack("<II",len(raw),0x4E4F534A)+raw+
            struct.pack("<II",len(binary),0x004E4942)+binary)

"""Bind static glTF PBR materials and images into canonical FORGE nodes.

Geometry UV/normal streams are not yet attached to the mesh. This adapter
preserves their original source in the #69 bundle and marks them unresolved.
"""
from __future__ import annotations
import base64
import io
from urllib.parse import unquote_to_bytes

from . import gltf_seed as seed
from . import pbr_kernel as pbr
from .merkle_arrays import put_bytes
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def _image_bytes(i,doc,files,buffers,inventory):
    images=doc.get("images",[]);seed.gi._index(i,len(images),"image");im=images[i]
    rows={r["index"]:r for r in inventory["resources"] if r["role"]=="image"}
    r=rows[i];storage=r["storage"]
    if storage=="external":raw=files[r["path"]]
    elif storage=="buffer-view":
        raw=buffers[r["buffer"]][r["offset"]:r["offset"]+r["bytes"]]
    elif storage=="data-uri":
        head,_,payload=im["uri"].partition(",");raw=unquote_to_bytes(payload)
        if head.lower().endswith(";base64"):raw=base64.b64decode(raw,validate=True)
    else:raise ValueError("unsupported glTF image storage")
    mime=("image/png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else
          "image/jpeg" if raw.startswith(b"\xff\xd8\xff") else None)
    if mime is None or (im.get("mimeType") is not None and im["mimeType"]!=mime):
        raise ValueError("unsupported or mismatched glTF image MIME")
    return raw,mime


def bind(path,asset_root,blobs):
    """Return a canonical graph plus loss ledger; raw texture bytes go to CAS."""
    name,files,doc,buffers,inventory=seed._capture(path,asset_root)
    graph,evidence,_=seed.compile_source(path,asset_root,allow_source_only=True)
    if evidence["inventory"]!=inventory:raise ValueError("source changed during PBR binding")
    out=graph_document(graph);nodes={n["id"]:n for n in out["nodes"]}
    texture_ids={};bound={};slots_by_material={}
    def texture(ti):
        textures=doc.get("textures",[]);seed.gi._index(ti,len(textures),"texture");t=textures[ti]
        if set(t)-{"source","sampler","name","extras"}:raise ValueError("unsupported texture fields")
        raw,mime=_image_bytes(t["source"],doc,files,buffers,inventory)
        if len(raw)>pbr.MAX_TEXTURE_BYTES:raise ValueError("texture exceeds byte budget")
        import hashlib
        sha=hashlib.sha256(raw).hexdigest()
        if sha not in texture_ids:
            ref=put_bytes(raw,blobs,True);params=dict(ref,mime=mime);pbr.texture(params)
            pbr.validate_bytes(blobs.verify(sha,len(raw)),params)
            tid="texture."+sha
            out["nodes"].append({"id":tid,"kind":"texture","params":params,"inputs":[]})
            texture_ids[sha]=tid
        samplers=doc.get("samplers",[])
        s={} if "sampler" not in t else samplers[seed.gi._index(t["sampler"],len(samplers),"sampler")]
        if set(s)-{"name","extras","wrapS","wrapT","magFilter","minFilter"}:
            raise ValueError("unsupported sampler fields")
        return texture_ids[sha],{"wrap_s":s.get("wrapS",10497),"wrap_t":s.get("wrapT",10497),
                                "mag":s.get("magFilter"),"min":s.get("minFilter")}
    for row in evidence["mapping"]:
        prim=doc["meshes"][row["source_mesh"]]["primitives"][row["source_primitive"]]
        mi=prim.get("material");mid=row["material"]
        if mid in bound:continue
        mat={} if mi is None else doc["materials"][mi]
        mr=mat.get("pbrMetallicRoughness",{})
        infos={"base_color":mr.get("baseColorTexture"),"metal_rough":mr.get("metallicRoughnessTexture"),
               "normal":mat.get("normalTexture"),"occlusion":mat.get("occlusionTexture"),
               "emissive":mat.get("emissiveTexture")}
        slots=[];inputs=[]
        for role in pbr.ROLES:
            info=infos[role]
            if info is None:continue
            allowed={"index","texCoord","extras"}|({"scale"} if role=="normal" else
                     {"strength"} if role=="occlusion" else set())
            if not isinstance(info,dict) or set(info)-allowed:raise ValueError("unsupported texture info")
            tid,sampler=texture(info["index"]);inputs.append(tid)
            slots.append({"role":role,"texcoord":info.get("texCoord",0),"sampler":sampler})
        params={"base_color":mr.get("baseColorFactor",[1,1,1,1]),
                "metallic":mr.get("metallicFactor",1),"roughness":mr.get("roughnessFactor",1),
                "normal_scale":(mat.get("normalTexture") or {}).get("scale",1),
                "occlusion_strength":(mat.get("occlusionTexture") or {}).get("strength",1),
                "emissive":mat.get("emissiveFactor",[0,0,0]),"alpha_mode":mat.get("alphaMode","OPAQUE"),
                "alpha_cutoff":mat.get("alphaCutoff",.5),"double_sided":mat.get("doubleSided",False),
                "slots":slots}
        pbr.material(params)
        nodes[mid]["kind"]="pbr_material";nodes[mid]["params"]=params;nodes[mid]["inputs"]=inputs
        bound[mid]=mi
        slots_by_material[mid]=[s["role"] for s in slots]
    result=compile_graph(out)
    report={"protocol":"forge.gltf-pbr-bind/1","source_files":evidence["source_files"],
            "source_graph_hash":graph.source_hash,"graph_hash":result.source_hash,
            "mapping":evidence["mapping"],
            "materials":slots_by_material,"textures":len(texture_ids),
            "remaining_source_only":["vertex streams (UV, normals, tangents, colours)",
                                     "scene hierarchy and linear transforms where applicable"],
            "render_verified":False,"full_fidelity_pass":False,
            "physical_timed_instant":"FAIL","realism":"FAIL"}
    report["evidence_hash"]=digest(report)
    return result,report

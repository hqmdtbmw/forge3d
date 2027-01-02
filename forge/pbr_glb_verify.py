"""Independent binary verifier for the static editable PBR GLB profile.

Reads the actual GLB buffer/views, not exporter plans. It checks the source
semantic hierarchy, transforms, topology, all vertex streams, PBR factors,
samplers and embedded image bytes. It is not a rendered/physical proof.
"""
from __future__ import annotations
import hashlib
import numpy as np

from .character_glb_verify import _chunks
from . import mesh_streams,pbr_kernel
from .scenegraph import digest


def _index(i,seq,kind):
    if type(i)!=int or not 0<=i<len(seq):raise ValueError("invalid "+kind+" index")
    return seq[i]


def _view(doc,blob,i):
    v=_index(i,doc["bufferViews"],"buffer view")
    if v.get("buffer")!=0:raise ValueError("unexpected buffer")
    off=v.get("byteOffset",0);length=v.get("byteLength")
    if any(type(x)!=int or x<0 for x in (off,length)) or off%4 or off+length>doc["buffers"][0]["byteLength"]:
        raise ValueError("invalid view bounds")
    return v,off,length


def _access(doc,blob,i,typ,component,normalized=False):
    a=_index(i,doc["accessors"],"accessor")
    if (a.get("type")!=typ or a.get("componentType")!=component or
        a.get("normalized",False)!=normalized or "sparse" in a):
        raise ValueError("accessor format mismatch")
    v,off,length=_view(doc,blob,a.get("bufferView"))
    width={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[typ]
    dt=np.dtype({5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}[component])
    ao=a.get("byteOffset",0);stride=v.get("byteStride",width*dt.itemsize);count=a.get("count")
    if (type(count)!=int or not 1<=count<=10_000_000 or
        any(type(x)!=int or x<0 for x in (ao,stride)) or (off+ao)%dt.itemsize or
        stride<width*dt.itemsize or stride%dt.itemsize or ao+(count-1)*stride+width*dt.itemsize>length):
        raise ValueError("accessor exceeds buffer view")
    out=np.ndarray((count,width),dtype=dt,buffer=blob,offset=off+ao,
                   strides=(stride,dt.itemsize))
    if not np.isfinite(out).all():raise ValueError("nonfinite accessor")
    return out[:,0] if width==1 else out


def verify(graph,blobs,raw):
    doc,blob=_chunks(raw)
    if (doc.get("asset",{}).get("version")!="2.0" or doc.get("scene")!=0 or
        len(doc.get("scenes",[]))!=1 or len(doc.get("buffers",[]))!=1 or
        doc.get("extensionsUsed") or doc.get("extensionsRequired") or
        any(k in doc for k in ("skins","animations","cameras"))):
        raise ValueError("not the static PBR profile")
    n=doc["buffers"][0].get("byteLength")
    if type(n)!=int or not 0<=len(blob)-n<=3:raise ValueError("invalid binary length")
    scene=doc["scenes"][0]
    if scene.get("extras",{}).get("forge:source_hash")!=graph.source_hash:
        raise ValueError("source revision mismatch")
    used_nodes=set();used_meshes=set();used_mats=set();used_tex=set();used_images=set()
    stats={"nodes":0,"instances":0,"geometries":set(),"materials":set(),"images":set(),
           "vertices":0,"triangles":0,"streams":set(),"max_position_error_m":0.}

    def material(mi,mid):
        m=_index(mi,doc["materials"],"material");used_mats.add(mi)
        node=graph.nodes[mid]
        if node.kind!="pbr_material" or m.get("extras",{}).get("forge:id")!=mid:
            raise ValueError("material identity mismatch")
        p=node.spec()["params"];mr=m.get("pbrMetallicRoughness",{})
        if (m.get("extras",{}).get("forge:normal_scale")!=p["normal_scale"] or
            m.get("extras",{}).get("forge:occlusion_strength")!=p["occlusion_strength"] or
            m.get("extras",{}).get("forge:alpha_cutoff")!=p["alpha_cutoff"]):
            raise ValueError("PBR editable factor mismatch")
        if set(m)-{"name","extras","doubleSided","alphaMode","alphaCutoff","emissiveFactor",
                   "pbrMetallicRoughness","normalTexture","occlusionTexture","emissiveTexture"} or (
                   set(mr)-{"baseColorFactor","metallicFactor","roughnessFactor",
                            "baseColorTexture","metallicRoughnessTexture"}):
            raise ValueError("unsupported material semantics")
        if (m.get("doubleSided",False)!=p["double_sided"] or m.get("alphaMode","OPAQUE")!=p["alpha_mode"] or
            (m.get("alphaCutoff",.5)!=p["alpha_cutoff"] if p["alpha_mode"]=="MASK" else "alphaCutoff" in m) or m.get("emissiveFactor",[0,0,0])!=p["emissive"] or
            mr.get("baseColorFactor",[1,1,1,1])!=p["base_color"] or
            mr.get("metallicFactor",1)!=p["metallic"] or mr.get("roughnessFactor",1)!=p["roughness"]):
            raise ValueError("PBR factor mismatch")
        infos={"base_color":mr.get("baseColorTexture"),"metal_rough":mr.get("metallicRoughnessTexture"),
               "normal":m.get("normalTexture"),"occlusion":m.get("occlusionTexture"),
               "emissive":m.get("emissiveTexture")}
        expected={s["role"] for s in p["slots"]}
        if {k for k,v in infos.items() if v is not None}!=expected:raise ValueError("PBR slot mismatch")
        for slot,tid in zip(p["slots"],node.inputs):
            role=slot["role"];info=infos[role]
            if set(info)-{"index","texCoord"}-({"scale"} if role=="normal" else
                       {"strength"} if role=="occlusion" else set()):
                raise ValueError("unsupported texture transform")
            if info.get("texCoord",0)!=slot["texcoord"]:raise ValueError("texture coordinate mismatch")
            if role=="normal" and info.get("scale",1)!=p["normal_scale"]:raise ValueError("normal scale mismatch")
            if role=="occlusion" and info.get("strength",1)!=p["occlusion_strength"]:raise ValueError("occlusion strength mismatch")
            ti=info.get("index");t=_index(ti,doc.get("textures",[]),"texture");used_tex.add(ti)
            if (set(t)-{"source","sampler","extras"} or
                t.get("extras",{}).get("forge:texture_id")!=tid):
                raise ValueError("texture semantic identity mismatch")
            s=_index(t.get("sampler"),doc.get("samplers",[]),"sampler")
            if set(s)-{"wrapS","wrapT","magFilter","minFilter"}:raise ValueError("unsupported sampler semantics")
            sampler={"wrap_s":s.get("wrapS",10497),"wrap_t":s.get("wrapT",10497),
                     "mag":s.get("magFilter"),"min":s.get("minFilter")}
            if sampler!=slot["sampler"]:raise ValueError("sampler mismatch")
            ii=t.get("source");im=_index(ii,doc.get("images",[]),"image");used_images.add(ii)
            desc=graph.nodes[tid].spec()["params"]
            if "uri" in im or im.get("mimeType")!=desc["mime"]:raise ValueError("image format mismatch")
            _,off,length=_view(doc,blob,im.get("bufferView"));data=blob[off:off+length]
            if length!=desc["bytes"] or hashlib.sha256(data).hexdigest()!=desc["object"]:
                raise ValueError("image bytes differ from canonical resource")
            # Independently verify the canonical resource is still available.
            blobs.verify(desc["object"],desc["bytes"])
        stats["materials"].add(mid)

    def node(gi,key):
        if gi in used_nodes:raise ValueError("shared or cyclic glTF node")
        used_nodes.add(gi);n=_index(gi,doc["nodes"],"node");src=graph.nodes[key]
        if set(n)-{"name","extras","children","translation","mesh"}:raise ValueError("unsupported node semantics")
        if n.get("extras",{}).get("forge:id")!=key or n.get("extras",{}).get("forge:kind")!=src.kind:
            raise ValueError("node identity mismatch")

        stats["nodes"]+=1
        if src.kind=="group":
            if "mesh" in n or "translation" in n or len(n.get("children",[]))!=len(src.inputs):
                raise ValueError("group hierarchy mismatch")
            for ci,ck in zip(n["children"],src.inputs):node(ci,ck)
            return
        if src.kind!="instance" or n.get("children"):raise ValueError("unsupported source node")
        if set(n)-{"name","extras","translation","mesh"}:raise ValueError("unsupported node semantics")
        if n.get("translation")!=src.spec()["params"]["translation"]:raise ValueError("instance placement mismatch")
        geom,mid=src.inputs;g=graph.nodes[geom];p=g.spec()["params"]
        if g.kind not in ("mesh","surface"):raise ValueError("unsupported geometry kind")
        mi=n.get("mesh");mesh=_index(mi,doc["meshes"],"mesh");used_meshes.add(mi)
        extra=mesh.get("extras",{})
        if (extra.get("forge:geometry_id")!=geom or extra.get("forge:vertex_ids")!=p["vertex_ids"] or
            extra.get("forge:face_ids")!=p["face_ids"] or len(mesh.get("primitives",[]))!=1):
            raise ValueError("geometry identity mismatch")
        prim=mesh["primitives"][0]
        if prim.get("mode",4)!=4 or prim.get("targets") or prim.get("extensions"):
            raise ValueError("unexpected primitive mode or deformation")
        attrs=prim["attributes"];streams=p.get("streams")
        if streams is None or set(attrs)!={"POSITION",*streams}:raise ValueError("vertex stream inventory mismatch")
        pos=_access(doc,blob,attrs["POSITION"],"VEC3",5126)
        original=np.asarray(p["vertices"],dtype=np.float64)
        if pos.shape!=original.shape:raise ValueError("position count mismatch")
        err=float(np.linalg.norm(pos.astype(float)-original,axis=1).max())
        if err>5e-6:raise ValueError("position error")
        pa=doc["accessors"][attrs["POSITION"]]
        if pa.get("min")!=pos.min(axis=0).tolist() or pa.get("max")!=pos.max(axis=0).tolist():
            raise ValueError("position bounds mismatch")
        stats["max_position_error_m"]=max(stats["max_position_error_m"],err)
        ix=prim["indices"];a=_index(ix,doc["accessors"],"index accessor")
        if a.get("componentType") not in (5123,5125):raise ValueError("invalid index component")
        tri=_access(doc,blob,ix,"SCALAR",a["componentType"])
        if not np.array_equal(tri,np.asarray(p["triangles"]).reshape(-1)):raise ValueError("topology mismatch")
        for role,d in streams.items():
            comp={"|u1":5121,"<u2":5123,"<f4":5126}[d["dtype"]]
            encoded=_access(doc,blob,attrs[role],"VEC"+str(d["shape"][1]),comp,d["normalized"])
            original=mesh_streams.read(role,d,blobs,decoded=False)
            if not np.array_equal(encoded,original):raise ValueError("vertex stream mismatch: "+role)
            stats["streams"].add(role)
        material(prim["material"],mid)
        stats["instances"]+=1
        if geom not in stats["geometries"]:
            stats["geometries"].add(geom);stats["vertices"]+=len(pos);stats["triangles"]+=len(tri)//3

    roots=scene.get("nodes",[])
    if len(roots)!=len(graph.outputs):raise ValueError("scene root count mismatch")
    for i,key in zip(roots,graph.outputs):node(i,key)
    if (len(used_nodes)!=len(doc["nodes"]) or len(used_meshes)!=len(doc["meshes"]) or
        len(used_mats)!=len(doc["materials"]) or len(used_tex)!=len(doc.get("textures",[])) or
        len(used_images)!=len(doc.get("images",[]))):
        raise ValueError("unexpected unreferenced scene resources")
    for k in ("geometries","materials","images","streams"):
        stats[k]=sorted(stats[k])
    stats["images"]=sorted(used_images)
    result={"protocol":"forge.pbr-glb-verify/1","source_hash":graph.source_hash,
            "glb_sha256":hashlib.sha256(raw).hexdigest(),"glb_bytes":len(raw),
            "checked":stats,"passed":True,"render_parity":"UNMEASURED",
            "physical_timed_instant":"FAIL","realism":"FAIL"}
    result["evidence_hash"]=digest(result)
    return result

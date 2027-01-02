"""Independent reader and deformation verifier for the FORGE character GLB profile.

Does not call the exporter or its matrix helpers. It reads the actual binary
accessors, reconstructs glTF transforms and samples the exported animation.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import numpy as np


def _chunks(raw):
    if not isinstance(raw,bytes) or not 20<=len(raw)<=256*1024*1024:
        raise ValueError("invalid GLB size")
    magic,version,total=struct.unpack_from("<4sII",raw)
    if (magic,version,total)!=(b"glTF",2,len(raw)):
        raise ValueError("invalid GLB header")
    pos=12;chunks=[]
    while pos<len(raw):
        if pos+8>len(raw):raise ValueError("truncated GLB")
        size,kind=struct.unpack_from("<II",raw,pos);pos+=8
        if size%4 or pos+size>len(raw):raise ValueError("invalid GLB chunk")
        chunks.append((kind,raw[pos:pos+size]));pos+=size
    if len(chunks)!=2 or [k for k,_ in chunks]!=[0x4E4F534A,0x004E4942]:
        raise ValueError("invalid GLB chunk order")
    return json.loads(chunks[0][1]),chunks[1][1]


def _read(doc,blob,index,typ,components):
    if type(index)!=int or not 0<=index<len(doc["accessors"]):
        raise ValueError("bad accessor index")
    a=doc["accessors"][index]
    if a.get("type")!=typ or a.get("componentType") not in components or "sparse" in a or a.get("normalized"):
        raise ValueError("unexpected accessor format")
    vi=a.get("bufferView")
    if type(vi)!=int or not 0<=vi<len(doc["bufferViews"]):raise ValueError("bad buffer view")
    v=doc["bufferViews"][vi]
    if v.get("buffer",0)!=0 or "byteStride" in v:raise ValueError("unsupported buffer")
    dtype=np.dtype({5123:"<u2",5125:"<u4",5126:"<f4"}[a["componentType"]])
    n={"SCALAR":1,"VEC3":3,"VEC4":4,"MAT4":16}[typ]
    count=a.get("count");vo=v.get("byteOffset",0);ao=a.get("byteOffset",0);length=v.get("byteLength")
    if (type(count)!=int or not 1<=count<=10_000_000 or
        any(type(x)!=int or x<0 for x in (vo,ao,length)) or vo%4 or
        vo+length>len(blob) or ao+count*n*dtype.itemsize>length):
        raise ValueError("accessor outside binary")
    out=np.frombuffer(blob,dtype=dtype,count=count*n,offset=vo+ao).reshape(count,n)
    if not np.isfinite(out).all():raise ValueError("non-finite accessor")
    return out[:,0] if typ=="SCALAR" else out


def _matrix(t,q):
    # Quaternion vector cross-product form; independent of the kernel's matrix implementation.
    q=np.asarray(q,dtype=float)
    if q.shape!=(4,) or not np.isfinite(q).all() or abs(np.linalg.norm(q)-1)>2e-5:
        raise ValueError("invalid quaternion")
    q=q/np.linalg.norm(q);v=q[:3];w=q[3]
    cross=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
    m=np.eye(4);m[:3,:3]=np.eye(3)+2*w*cross+2*cross@cross
    m[:3,3]=t
    return m


def _sample(times,values,t,rotation):
    if len(times)!=len(values) or np.any(np.diff(times)<=0):raise ValueError("invalid animation keys")
    if t<=times[0]:return values[0]
    if t>=times[-1]:return values[-1]
    i=int(np.searchsorted(times,t,side="right")-1)
    a,b=values[i].astype(float),values[i+1].astype(float)
    u=(t-float(times[i]))/(float(times[i+1])-float(times[i]))
    if not rotation:return (1-u)*a+u*b
    a/=np.linalg.norm(a);b/=np.linalg.norm(b);dot=float(a@b)
    if dot<0:b=-b;dot=-dot
    dot=min(1.,max(-1.,dot))
    if dot>1-1e-10:q=(1-u)*a+u*b
    else:
        theta=math.acos(dot)
        q=(math.sin((1-u)*theta)*a+math.sin(u*theta)*b)/math.sin(theta)
    return q/np.linalg.norm(q)


def verify(graph,character_id,motion_id,raw,*,times=(0.,.25,.5,.75,1.),tolerance_m=5e-6):
    """Verify the actual exported positions, topology, parts, weights and poses.

    Sample times are absolute seconds. A pass is geometry/skin parity only;
    it is not appearance, continuous collision or physical display evidence.
    """
    if (not isinstance(times,(list,tuple)) or not 2<=len(times)<=4096 or
        any(type(t) not in (int,float) or not math.isfinite(t) or t<0 for t in times) or
        any(b<=a for a,b in zip(times,times[1:])) or
        type(tolerance_m) not in (int,float) or not math.isfinite(tolerance_m) or tolerance_m<=0):
        raise ValueError("invalid verification samples")
    doc,blob=_chunks(raw)
    if doc.get("asset",{}).get("version")!="2.0" or doc.get("scene")!=0 or len(doc["scenes"])!=1:
        raise ValueError("unexpected glTF scene")
    if len(doc["buffers"])!=1 or not 0<=len(blob)-doc["buffers"][0]["byteLength"]<=3:
        raise ValueError("invalid binary buffer length")
    char=graph.nodes[character_id];motion=graph.nodes[motion_id]
    if char.kind!="character" or motion.kind!="motion" or motion_id not in char.inputs:
        raise ValueError("wrong source character or motion")
    rig_id=motion.inputs[0];joints=graph.nodes[rig_id].spec()["params"]["joints"]
    parts=[graph.nodes[k] for k in char.inputs if graph.nodes[k].kind in {"body","garment","hair","accessory"}]
    nodes=doc["nodes"]
    if doc["scenes"][0].get("nodes")!=[0] or len(nodes)!=1+len(joints)+len(parts):
        raise ValueError("missing or extra scene nodes")
    root=nodes[0]
    if root.get("extras")!={"forge:id":character_id,"forge:source_hash":graph.source_hash}:
        raise ValueError("source identity mismatch")
    first=graph.nodes[parts[0].inputs[0]].spec()["params"]["translation"]
    if root.get("translation")!=first or "matrix" in root or "rotation" in root or "scale" in root:
        raise ValueError("character frame mismatch")
    joint_nodes={};part_nodes={}
    for i,n in enumerate(nodes[1:],1):
        e=n.get("extras",{})
        if "forge:joint_id" in e:
            key=e["forge:joint_id"]
            if key in joint_nodes or e.get("forge:rig_id")!=rig_id:raise ValueError("duplicate or wrong joint")
            joint_nodes[key]=i
        elif "forge:part_id" in e:
            key=e["forge:part_id"]
            if key in part_nodes:raise ValueError("duplicate part")
            part_nodes[key]=i
        else:raise ValueError("unidentified node")
    if set(joint_nodes)!={j["id"] for j in joints} or set(part_nodes)!={p.id for p in parts}:
        raise ValueError("joint or part set mismatch")
    expected_children={i:[] for i in range(len(nodes))}
    for j in joints:
        parent=0 if j["parent"] is None else joint_nodes[j["parent"]]
        expected_children[parent].append(joint_nodes[j["id"]])
    expected_children[0].extend(part_nodes.values())
    for i,n in enumerate(nodes):
        if sorted(n.get("children",[]))!=sorted(expected_children[i]):
            raise ValueError("node hierarchy mismatch")
        if "matrix" in n or "scale" in n:raise ValueError("unsupported node transform")
    for j in joints:
        n=nodes[joint_nodes[j["id"]]]
        if (not np.allclose(n.get("translation",[0,0,0]),j["translation"],rtol=0,atol=1e-9) or
            not np.allclose(n.get("rotation",[0,0,0,1]),j["rotation"],rtol=0,atol=1e-9)):
            raise ValueError("bind joint transform mismatch")
    if len(doc["skins"])!=1:raise ValueError("expected one shared skin")
    skin=doc["skins"][0]
    joint_order=[joint_nodes[j["id"]] for j in joints]
    if skin["joints"]!=joint_order or skin.get("extras",{}).get("forge:rig_id")!=rig_id:
        raise ValueError("skin joint order mismatch")
    inv=_read(doc,blob,skin["inverseBindMatrices"],"MAT4",{5126})
    if len(inv)!=len(joints):raise ValueError("inverse bind count mismatch")
    inv=[r.reshape(4,4,order="F") for r in inv]
    bind={}
    for k,j in enumerate(joints):
        m=_matrix(j["translation"],j["rotation"])
        if j["parent"] is not None:m=bind[j["parent"]]@m
        bind[j["id"]]=m
        if not np.allclose(m@inv[k],np.eye(4),rtol=0,atol=2e-6):
            raise ValueError("inverse bind differs from source rig")
    if len(doc["animations"])!=1:raise ValueError("expected one animation")
    anim=doc["animations"][0]
    if anim.get("extras",{}).get("forge:motion_id")!=motion_id:raise ValueError("motion identity mismatch")
    channels={}
    for ch in anim["channels"]:
        target=ch["target"];key=(target["node"],target["path"])
        if key in channels or key[0] not in joint_order or key[1] not in ("translation","rotation"):
            raise ValueError("invalid animation target")
        s=anim["samplers"][ch["sampler"]]
        if s.get("interpolation","LINEAR")!="LINEAR":raise ValueError("unsupported interpolation")
        channels[key]=(_read(doc,blob,s["input"],"SCALAR",{5126}),
                       _read(doc,blob,s["output"],"VEC4" if key[1]=="rotation" else "VEC3",{5126}))
    expected_channels={(joint_nodes[t["joint"]],field) for t in motion.spec()["params"]["tracks"]
                       for field in ("translation","rotation")}
    if set(channels)!=expected_channels:raise ValueError("animation channel mismatch")
    # Check every source key as well as sampled deformation. A correct sampled
    # pose must not hide altered keys between the chosen sample times.
    mp=motion.spec()["params"]
    for track in mp["tracks"]:
        keys=list(track["keys"])
        if keys[0]["time"]>0:keys=[dict(keys[0],time=0.)]+keys
        if keys[-1]["time"]<mp["duration"]:keys=keys+[dict(keys[-1],time=mp["duration"])]
        for field in ("translation","rotation"):
            ts,values=channels[joint_nodes[track["joint"]],field]
            if len(ts)!=len(keys) or len(values)!=len(keys):
                raise ValueError("animation key count mismatch")
            for t,value,key in zip(ts,values,keys):
                if abs(float(t)-key["time"])>max(1e-7,abs(key["time"])*1e-7):
                    raise ValueError("animation key time mismatch")
                expected=np.asarray(key[field],float)
                error=float(np.linalg.norm(value-expected))
                if field=="rotation":error=min(error,float(np.linalg.norm(value+expected)))
                if error>min(tolerance_m,2e-6):
                    raise ValueError("animation key value mismatch")
    decoded={};precision={}
    for part in parts:
        n=nodes[part_nodes[part.id]]
        if n.get("skin")!=0 or "translation" in n or "rotation" in n:
            raise ValueError("part must use shared skin in character frame")
        mesh=doc["meshes"][n["mesh"]];e=mesh.get("extras",{})
        inst=graph.nodes[part.inputs[0]].spec();geom_id,mat_id=inst["inputs"]
        skin_id=next((k for k in part.inputs[2:] if graph.nodes[k].kind=="skin"),None)
        if skin_id is None:raise ValueError("source part has no skin")
        pat=next((k for k in part.inputs[2:] if graph.nodes[k].kind=="pattern"),None)
        geom=graph.nodes[geom_id].spec()["params"]
        if (e.get("forge:part_id")!=part.id or e.get("forge:kind")!=part.kind or
            e.get("forge:instance_id")!=inst["id"] or e.get("forge:geometry_id")!=geom_id or
            e.get("forge:skin_id")!=skin_id or e.get("forge:vertex_ids")!=geom["vertex_ids"] or
            e.get("forge:face_ids")!=geom["face_ids"] or e.get("forge:pattern_id")!=pat or
            (pat and e.get("forge:pattern")!=graph.nodes[pat].spec()["params"])):
            raise ValueError("part semantic identity mismatch")
        if len(mesh["primitives"])!=1:raise ValueError("unexpected primitive count")
        p=mesh["primitives"][0];attrs=p["attributes"]
        if p.get("mode",4)!=4 or set(attrs)!={"POSITION","JOINTS_0","WEIGHTS_0"}:
            raise ValueError("unexpected vertex attributes")
        pos=_read(doc,blob,attrs["POSITION"],"VEC3",{5126}).astype(float)
        ji=_read(doc,blob,attrs["JOINTS_0"],"VEC4",{5123}).astype(int)
        wt=_read(doc,blob,attrs["WEIGHTS_0"],"VEC4",{5126}).astype(float)
        ix=_read(doc,blob,p["indices"],"SCALAR",{5123,5125})
        if (pos.shape!=np.asarray(geom["vertices"]).shape or
            not np.allclose(pos,geom["vertices"],rtol=0,atol=tolerance_m) or
            not np.array_equal(ix,np.asarray(geom["triangles"]).reshape(-1)) or
            ji.shape!=wt.shape or len(ji)!=len(pos) or np.any(ji>=len(joints)) or
            np.any(wt<0) or not np.allclose(wt.sum(axis=1),1,rtol=0,atol=2e-6)):
            raise ValueError("geometry or skin accessor mismatch")
        original=np.asarray(geom["vertices"],float)
        triangles=np.asarray(geom["triangles"],int)
        edge_a=triangles.reshape(-1)
        edge_b=np.roll(triangles,-1,axis=1).reshape(-1)
        before=np.linalg.norm(original[edge_a]-original[edge_b],axis=1)
        after=np.linalg.norm(pos[edge_a]-pos[edge_b],axis=1)
        if np.any(before<=0) or np.any(after<=0):
            raise ValueError("export collapsed a source edge")
        point_error=float(np.linalg.norm(pos-original,axis=1).max())
        edge_error=float(np.max(np.abs(after-before)/before))
        def normals(points):
            a,b,c=(points[triangles[:,i]] for i in range(3))
            n=np.cross(b-a,c-a);length=np.linalg.norm(n,axis=1)
            if np.any(length<=1e-15):raise ValueError("export degenerates a triangle")
            return n/length[:,None]
        angle=float(np.degrees(np.arccos(np.clip(np.sum(normals(original)*normals(pos),axis=1),-1,1))).max())
        declared=e.get("forge:position_precision",{})
        if (point_error>5e-6 or edge_error>1e-4 or angle>.1 or declared.get("format")!="float32" or
            declared.get("position_gate_m")!=5e-6 or declared.get("edge_relative_gate")!=1e-4 or
            declared.get("normal_gate_deg")!=.1 or
            not math.isclose(declared.get("max_error_m",-1),point_error,abs_tol=1e-12) or
            not math.isclose(declared.get("max_edge_relative_error",-1),edge_error,abs_tol=1e-12) or
            not math.isclose(declared.get("max_normal_angle_deg",-1),angle,abs_tol=1e-7)):
            raise ValueError("position precision evidence mismatch")
        precision[part.id]={"max_error_m":point_error,"max_edge_relative_error":edge_error,
                            "max_normal_angle_deg":angle}
        source_weights=graph.nodes[skin_id].spec()["params"]["weights"]
        for k,vid in enumerate(geom["vertex_ids"]):
            actual={}
            for j,w in zip(ji[k],wt[k]):
                if w:actual[joints[j]["id"]]=actual.get(joints[j]["id"],0.)+w
            wanted={r["joint"]:r["weight"] for r in source_weights[vid]}
            if set(actual)!=set(wanted) or any(abs(actual[j]-wanted[j])>2e-6 for j in wanted):
                raise ValueError("skin weights mismatch")
        mat=doc["materials"][p["material"]]
        color=graph.nodes[mat_id].spec()["params"]["albedo"]+[1]
        pbr=mat["pbrMetallicRoughness"]
        if (mat.get("extras",{}).get("forge:id")!=mat_id or
            not np.allclose(pbr["baseColorFactor"],color,rtol=0,atol=1e-7) or
            pbr.get("metallicFactor",1)!=0 or pbr.get("roughnessFactor",1)!=.5):
            raise ValueError("material identity mismatch")
        decoded[part.id]=(pos,ji,wt,skin_id)
    from .skin_kernel import evaluate
    errors={p.id:0. for p in parts}
    for t in times:
        local={}
        for j in joints:
            idx=joint_nodes[j["id"]];n=nodes[idx]
            tr=n.get("translation",[0,0,0]);q=n.get("rotation",[0,0,0,1])
            if (idx,"translation") in channels:
                tr=_sample(*channels[idx,"translation"],t,False)
            if (idx,"rotation") in channels:
                q=_sample(*channels[idx,"rotation"],t,True)
            m=_matrix(tr,q)
            if j["parent"] is not None:m=local[j["parent"]]@m
            local[j["id"]]=m
        # Root frame is common to all parts and is applied once on both sides.
        mats=np.asarray([local[j["id"]]@inv[k] for k,j in enumerate(joints)])
        for part in parts:
            pos,ji,wt,skin_id=decoded[part.id]
            v=np.column_stack((pos,np.ones(len(pos))))
            blended=np.einsum("nk,nkij,nj->ni",wt,mats[ji],v)[:,:3]
            expected=np.asarray(evaluate(graph,skin_id,motion_id,t),float)
            errors[part.id]=max(errors[part.id],float(np.linalg.norm(blended-expected,axis=1).max()))
    return {"protocol":"forge.character-glb-parity/1","source_hash":graph.source_hash,
            "glb_sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),
            "parts":len(parts),"joints":len(joints),"sample_times":list(times),
            "max_error_m":errors,"position_precision":precision,"tolerance_m":tolerance_m,
            "passed":all(e<=tolerance_m for e in errors.values()),
            "physical_timed_instant":"FAIL","realism":"FAIL",
            "scope":"decoded glTF sampled geometry/skin parity, not physical or visual proof"}

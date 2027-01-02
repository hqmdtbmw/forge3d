"""Typed CRR to Blender bridge with independently checked geometric probes.

This is an explicit backend, not an arbitrary Python execution service. Only
legacy Y-up solid/CSG scenes are currently supported; unsupported semantics
are rejected rather than flattened or silently ignored.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

import numpy as np

from .scenegraph import canonical, compile_graph, digest
from .graph_render import fit_camera
from .blender_contracts import KIND_TO_ACTION, EDIT_FIELDS, EDIT_OP, describe

SOLIDS={"sphere","box","cylinder","mesh","surface","union","intersection","difference"}
KINDS=SOLIDS|{"material","instance","group"}
WORKER=Path(__file__).with_name("_blender_worker.py")
MAX_NODES=4096


def capabilities():
    return {"protocol":"forge.blender-capabilities/1",
        "actions":["solid.define","surface.define","material.define","instance.place","group.define"],
        "solids":sorted(SOLIDS-{"surface"}),"surfaces":["surface"],"artifacts":["blend","glb","png"],
        "contracts":describe(),
        "coordinate_system":"FORGE legacy Y-up -> Blender Z-up",
        "verification":["source-hash","typed-actions","analytic-ray-probes","artifact-hashes"],
        "limitations":["no world bindings, planes, animation, rigs or garments",
                       "mesh tessellation is finite; ray gates measure sampled geometry only",
                       "PNG comparison is not identity or physical-realism certification"]}


def _op(kind):
    return KIND_TO_ACTION[kind]


def _config(width,height,samples,artifacts):
    if (type(width) is not int or type(height) is not int or not 8<=width<=2048
            or not 8<=height<=2048 or type(samples) is not int or not 1<=samples<=256
            or not isinstance(artifacts,(list,tuple)) or not artifacts
            or len(set(artifacts))!=len(artifacts) or set(artifacts)-{"blend","glb","png"}):
        raise ValueError("invalid Blender output configuration")
    return {"width":width,"height":height,"samples":samples,"artifacts":sorted(artifacts)}


def _instances(graph):
    seen=set();out=[]
    def visit(key):
        if key in seen:return
        seen.add(key)
        n=graph.nodes[key]
        if n.kind=="group":
            for c in n.inputs:visit(c)
        elif n.kind=="instance":
            out.append(key)
        else:
            raise ValueError("Blender outputs must contain only groups and instances")
    for key in graph.outputs:visit(key)
    if not out or len(out)>128:
        raise ValueError("Blender instance budget exceeded")
    return out


def _probes(graph, ids):
    bounds=graph.all_bounds();queries=[];expected=[]
    for key in ids:
        node=graph.nodes[key]
        box=bounds[key]
        if box is None:
            raise ValueError("Blender probes require bounded solids")
        lo,hi=np.asarray(box[0],float),np.asarray(box[1],float)
        extent=hi-lo
        if not np.isfinite(extent).all() or np.any(extent<0) or not np.any(extent>0):
            raise ValueError("degenerate instance bounds")
        inst=node.artifact
        translation=np.asarray(inst.translation,float)
        tolerance=max(1e-6,float(np.linalg.norm(extent))*.002)
        # Avoid exact triangle edges/tangencies for sampled mesh probes.
        # These are not substitutes for separate boundary-case tests.
        mesh_kind=graph.nodes[inst.geometry_id].kind in ("mesh","surface")
        us,vs=((.173,.437,.769),(.227,.583,.811)) if mesh_kind else ((.2,.5,.8),(.2,.5,.8))
        for axis in range(3):
            others=[i for i in range(3) if i!=axis]
            for u in us:
                for v in vs:
                    origin=lo.copy()
                    origin[axis]-=max(extent)*.5
                    origin[others[0]]+=u*extent[others[0]]
                    origin[others[1]]+=v*extent[others[1]]
                    direction=np.zeros(3);direction[axis]=1
                    local=origin-translation
                    hit=inst.solid.hit(tuple(map(float,local)),tuple(map(float,direction)))
                    queries.append({"instance":key,"origin":local.tolist(),
                                    "direction":direction.tolist()})
                    expected.append({"instance":key,"distance":None if hit is None else float(hit.t),
                                     "tolerance":tolerance})
    return queries,expected


def plan_scene(graph,*,width=128,height=96,samples=8,artifacts=("blend","glb","png")):
    config=_config(width,height,samples,artifacts)
    if any(n.kind in ("mesh","surface") and "streams" in n.spec()["params"] for n in graph.nodes.values()):
        raise ValueError("Blender bridge cannot discard vertex streams")
    if len(graph.nodes)>MAX_NODES or any(n.kind not in KINDS for n in graph.nodes.values()):
        raise ValueError("unsupported Blender scene node; no semantic bindings may be discarded")
    ids=_instances(graph)
    expanded=0
    def count(key):
        nonlocal expanded
        expanded+=1
        if expanded>MAX_NODES:raise ValueError("expanded Blender CSG budget exceeded")
        n=graph.nodes[key]
        if n.kind in ("union","intersection","difference"):
            for child in n.inputs:count(child)
    for key in ids:count(graph.nodes[key].inputs[0])
    settings=graph.settings()
    camera=settings.get("camera")
    if camera is None:
        cam=fit_camera(graph,width,height)
        camera={k:list(v) if isinstance(v,tuple) else v for k,v in vars(cam).items()}
    else:
        camera=dict(camera,width=width,height=height)
    environment=settings.get("environment",[1.,1.,1.])
    if not isinstance(environment,(list,tuple)) or len(environment)!=3:
        raise ValueError("unsupported Blender environment")
    queries,expected=_probes(graph,ids)
    actions=[]
    for key in graph.order:
        spec=graph.nodes[key].spec()
        actions.append(dict(spec,op=_op(spec["kind"])))
    payload={"protocol":"forge.blender-plan/1","source_hash":graph.source_hash,
             "actions":actions,"outputs":list(graph.outputs),"settings":settings,
             "camera":camera,"environment":list(environment),"config":config,"probes":queries}
    return {"payload":payload,"plan_hash":digest(payload)},expected


def validate_plan(plan):
    if not isinstance(plan,dict) or set(plan)!={"payload","plan_hash"}:
        raise ValueError("invalid Blender plan")
    p=plan["payload"]
    if digest(p)!=plan["plan_hash"] or p.get("protocol")!="forge.blender-plan/1":
        raise ValueError("Blender plan hash mismatch")
    specs=[]
    for a in p["actions"]:
        if not isinstance(a,dict) or set(a)!={"op","id","kind","params","inputs"}:
            raise ValueError("invalid typed action")
        if a["kind"] not in KINDS or a["op"]!=_op(a["kind"]):
            raise ValueError("invalid typed action kind")
        specs.append({k:a[k] for k in ("id","kind","params","inputs")})
    graph=compile_graph({"version":1,"nodes":specs,"outputs":p["outputs"],"settings":p["settings"]})
    if graph.source_hash!=p["source_hash"]:
        raise ValueError("Blender plan source hash mismatch")
    cfg=p["config"]
    rebuilt,expected=plan_scene(graph,width=cfg["width"],height=cfg["height"],
                               samples=cfg["samples"],artifacts=cfg["artifacts"])
    if rebuilt!=plan:
        raise ValueError("Blender plan differs from canonical lowering")
    return graph,expected


def probe_result(expected,actual):
    if not isinstance(actual,list) or len(actual)!=len(expected):
        raise ValueError("Blender probe count mismatch")
    failures=[];max_error=0.
    for i,(e,a) in enumerate(zip(expected,actual)):
        want=e["distance"]
        if want is None or a is None:
            if want is not None or a is not None:
                failures.append({"probe":i,"instance":e["instance"],"expected":want,"actual":a})
        elif type(a) not in (int,float) or not math.isfinite(a):
            raise ValueError("invalid Blender ray result")
        else:
            error=abs(a-want);max_error=max(max_error,error)
            if error>e["tolerance"]:
                failures.append({"probe":i,"instance":e["instance"],"expected":want,
                                 "actual":a,"tolerance":e["tolerance"]})
    return {"passed":not failures,"count":len(expected),"failed":len(failures),
            "max_distance_error":max_error,"failures":failures}


def apply_actions(graph, envelope, *, parent_receipt=None):
    """Apply allowlisted tool actions to the canonical kernel, not a Blender copy."""
    from .kernel_transactions import commit
    if (not isinstance(envelope,dict) or set(envelope)!={"protocol","source_hash","actions"}
            or envelope["protocol"]!="forge.blender-edit/1"
            or envelope["source_hash"]!=graph.source_hash
            or not isinstance(envelope["actions"],list) or not 1<=len(envelope["actions"])<=128):
        raise ValueError("invalid or stale Blender action envelope")
    patches=[]
    allowed=EDIT_FIELDS
    for action in envelope["actions"]:
        if not isinstance(action,dict) or set(action)!={"op","id","params"}:
            raise ValueError("invalid Blender edit action")
        key=action["id"]
        if key not in graph.nodes:
            raise ValueError("unknown semantic node")
        node=graph.nodes[key];kind=node.kind
        params=action["params"]
        if kind in ("mesh","surface") and action["op"]=="mesh.move":
            from .dissection_mesh import move
            if not isinstance(params,dict) or set(params)!={"vertices"}:
                raise ValueError("invalid mesh move action")
            vertices=move(node.spec(),params["vertices"])
            patches.append({"op":"set","node":key,"path":["params","vertices"],"value":vertices})
            continue
        want=EDIT_OP.get(kind)
        if (want is None or action["op"]!=want or not isinstance(params,dict) or not params
                or set(params)-allowed[kind]):
            raise ValueError("unsupported typed Blender edit")
        for field,value in sorted(params.items()):
            patches.append({"op":"set","node":key,"path":["params",field],"value":value})
    return commit(graph,patches,expected_source_hash=graph.source_hash,parent_receipt=parent_receipt)


def _clean_png(path):
    """Remove volatile Blender metadata, retaining PNG pixels and colour chunks."""
    import zlib
    path=Path(path);raw=path.read_bytes()
    if raw[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid Blender PNG")
    out=bytearray(raw[:8]);pos=8;seen=[]
    while pos<len(raw):
        if pos+12>len(raw):raise ValueError("truncated PNG")
        n=struct.unpack(">I",raw[pos:pos+4])[0]
        end=pos+12+n
        if end>len(raw):raise ValueError("truncated PNG chunk")
        tag=raw[pos+4:pos+8];body=raw[pos+8:pos+8+n]
        crc=struct.unpack(">I",raw[pos+8+n:end])[0]
        if zlib.crc32(tag+body)&0xffffffff!=crc:raise ValueError("invalid PNG checksum")
        seen.append(tag)
        if tag in (b"IHDR",b"IDAT",b"IEND",b"sRGB",b"gAMA",b"cHRM",b"PLTE",b"tRNS"):
            out.extend(raw[pos:end])
        pos=end
        if tag==b"IEND":break
    if pos!=len(raw) or not seen or seen[0]!=b"IHDR" or b"IDAT" not in seen or seen[-1]!=b"IEND":
        raise ValueError("invalid PNG structure")
    path.write_bytes(out)


def file_hash(path):
    h=hashlib.sha256();n=0
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):
            h.update(block);n+=len(block)
    return {"sha256":h.hexdigest(),"bytes":n}


def _glb_chunks(path):
    path=Path(path)
    if path.stat().st_size>256*1024*1024:raise ValueError("GLB exceeds byte budget")
    raw=path.read_bytes()
    if len(raw)<20:raise ValueError("truncated GLB")
    magic,version,total=struct.unpack("<4sII",raw[:12])
    if magic!=b"glTF" or version!=2 or total!=len(raw):
        raise ValueError("invalid GLB header")
    chunks=[];pos=12
    while pos<len(raw):
        if pos+8>len(raw):raise ValueError("truncated GLB chunk")
        n,kind=struct.unpack("<II",raw[pos:pos+8]);pos+=8
        if n%4 or pos+n>len(raw):raise ValueError("invalid GLB chunk length")
        chunks.append((kind,raw[pos:pos+n]));pos+=n
    if len(chunks)!=2 or chunks[0][0]!=0x4E4F534A or chunks[1][0]!=0x004E4942:
        raise ValueError("expected JSON and BIN GLB chunks")
    return json.loads(chunks[0][1]),chunks[1][1]


def _accessor(data,binary,index,*,position=False):
    if type(index) is not int or not 0<=index<len(data.get("accessors",[])):
        raise ValueError("invalid GLB accessor")
    a=data["accessors"][index]
    if "sparse" in a or a.get("normalized",False):
        raise ValueError("unsupported sparse or normalized GLB accessor")
    types={5121:"u1",5123:"<u2",5125:"<u4",5126:"<f4"}
    component=a.get("componentType")
    if component not in types or (position and (component!=5126 or a.get("type")!="VEC3")):
        raise ValueError("unsupported GLB accessor type")
    if not position and (component not in (5121,5123,5125) or a.get("type")!="SCALAR"):
        raise ValueError("unsupported GLB index type")
    vi=a.get("bufferView")
    if type(vi) is not int or not 0<=vi<len(data.get("bufferViews",[])):
        raise ValueError("invalid GLB buffer view")
    v=data["bufferViews"][vi]
    if v.get("buffer",0)!=0:raise ValueError("external GLB buffer")
    dtype=np.dtype(types[component]);width=3 if position else 1
    count=a.get("count")
    if type(count) is not int or not 1<=count<=10_000_000:
        raise ValueError("invalid GLB accessor count")
    stride=v.get("byteStride",dtype.itemsize*width)
    vo=v.get("byteOffset",0);ao=a.get("byteOffset",0);length=v.get("byteLength")
    if (any(type(x) is not int or x<0 for x in (stride,vo,ao,length)) or
        stride<dtype.itemsize*width or vo+length>len(binary)
        or ao+(count-1)*stride+dtype.itemsize*width>length):
        raise ValueError("GLB accessor outside buffer")
    shape=(count,width) if position else (count,)
    strides=(stride,dtype.itemsize) if position else (stride,)
    out=np.ndarray(shape,dtype=dtype,buffer=binary,offset=vo+ao,strides=strides)
    if position and not np.isfinite(out).all():raise ValueError("non-finite GLB position")
    return out


def _triangles(data,binary,mesh):
    all_tri=[]
    for prim in mesh.get("primitives",[]):
        if prim.get("mode",4)!=4 or "POSITION" not in prim.get("attributes",{}):
            raise ValueError("GLB primitive is not triangles with positions")
        vertices=_accessor(data,binary,prim["attributes"]["POSITION"],position=True)
        indices=(_accessor(data,binary,prim["indices"]) if "indices" in prim else
                 np.arange(len(vertices)))
        if len(indices)%3 or np.any(indices>=len(vertices)):
            raise ValueError("invalid GLB triangle indices")
        all_tri.append(vertices[indices.reshape(-1,3)].astype(np.float64))
    if not all_tri:raise ValueError("empty GLB mesh")
    return np.concatenate(all_tri)


def _ray_mesh(tri,origin,direction):
    # Independent Moller-Trumbore intersection in glTF local coordinates.
    a=tri[:,0];e1=tri[:,1]-a;e2=tri[:,2]-a
    d=np.asarray(direction,float);o=np.asarray(origin,float)
    h=np.cross(np.broadcast_to(d,e2.shape),e2)
    det=np.einsum("ij,ij->i",e1,h)
    valid=np.abs(det)>1e-18
    inv=np.divide(1.,det,out=np.zeros_like(det),where=valid)
    s=o-a;u=inv*np.einsum("ij,ij->i",s,h)
    q=np.cross(s,e1)
    v=inv*(q@d);t=inv*np.einsum("ij,ij->i",e2,q)
    hits=valid & (u>=-1e-9) & (v>=-1e-9) & (u+v<=1+1e-9) & (t>1e-6)
    return float(t[hits].min()) if np.any(hits) else None


def verify_glb(path,graph,queries,expected):
    """Read the exported GLB independently of Blender and check actual triangles."""
    data,binary=_glb_chunks(path)
    wanted=set(_instances(graph));found=set();triangles={}
    for obj in data.get("nodes",[]):
        extra=obj.get("extras",{})
        key=extra.get("forge:id")
        if key not in wanted or key in found or "mesh" not in obj:
            raise ValueError("GLB has unbound or duplicate scene nodes")
        found.add(key)
        node=graph.nodes[key].spec();geom,mat=node["inputs"]
        if (extra.get("forge:geometry_id")!=geom or extra.get("forge:material_id")!=mat
                or extra.get("forge:source_hash")!=graph.source_hash):
            raise ValueError("GLB semantic identity mismatch")
        actual=obj.get("translation",[0,0,0])
        if (len(actual)!=3 or not np.allclose(actual,node["params"]["translation"],rtol=1e-6,atol=1e-7)
                or obj.get("rotation",[0,0,0,1])!=[0,0,0,1]
                or obj.get("scale",[1,1,1])!=[1,1,1] or "matrix" in obj):
            raise ValueError("GLB instance transform mismatch")
        mi=obj["mesh"]
        if type(mi) is not int or not 0<=mi<len(data.get("meshes",[])):
            raise ValueError("invalid GLB mesh index")
        mesh=data["meshes"][mi]
        for prim in mesh.get("primitives",[]):
            matidx=prim.get("material")
            if (type(matidx) is not int or not 0<=matidx<len(data.get("materials",[]))
                    or data["materials"][matidx].get("extras",{}).get("forge:id")!=mat):
                raise ValueError("GLB material identity mismatch")
            pbr=data["materials"][matidx].get("pbrMetallicRoughness",{})
            color=pbr.get("baseColorFactor",[1,1,1,1])
            wanted_color=graph.nodes[mat].spec()["params"]["albedo"]+[1]
            if (len(color)!=4 or not np.allclose(color,wanted_color,rtol=1e-6,atol=1e-7)
                    or not math.isclose(pbr.get("roughnessFactor",1),.5,abs_tol=1e-6)
                    or not math.isclose(pbr.get("metallicFactor",1),0,abs_tol=1e-6)):
                raise ValueError("GLB material properties mismatch")
        triangles[key]=_triangles(data,binary,mesh)
    if found!=wanted:raise ValueError("GLB missing semantic instances")
    hits=[_ray_mesh(triangles[q["instance"]],q["origin"],q["direction"]) for q in queries]
    geometry=probe_result(expected,hits)
    return {"passed":geometry["passed"],"instances":len(found),
            "material_ids_preserved":True,"geometry_probes":geometry}


def execute(graph,output,*,blender="blender",width=128,height=96,samples=8,
            artifacts=("blend","glb","png"),timeout=180):
    """Execute fixed worker in a fresh directory; never overwrite output."""
    total_started=time.perf_counter()
    plan,expected=plan_scene(graph,width=width,height=height,samples=samples,artifacts=artifacts)
    validate_plan(plan)
    target=Path(output).absolute()
    if target.exists():raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-blender-",dir=target.parent) as td:
        root=Path(td);out=root/"artifacts";out.mkdir()
        request=root/"plan.json";request.write_bytes(canonical(plan))
        cmd=[str(blender),"--background","--factory-startup","--disable-autoexec",
             "--threads","1","--python-exit-code","17","--python",str(WORKER),
             "--",str(request),str(out)]
        t=time.perf_counter()
        log=root/"blender.log"
        try:
            with log.open("wb") as stream:
                proc=subprocess.run(cmd,stdout=stream,stderr=subprocess.STDOUT,
                                    timeout=timeout,check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Blender worker timed out") from exc
        elapsed=time.perf_counter()-t
        if proc.returncode!=0 or not (out/"worker.json").is_file():
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-5000))
                detail=f.read().decode("utf-8","replace")
            raise RuntimeError("Blender worker failed: "+detail)
        report=json.loads((out/"worker.json").read_text())
        if (report.get("plan_hash")!=plan["plan_hash"] or report.get("source_hash")!=graph.source_hash
                or report.get("artifacts")!=plan["payload"]["config"]["artifacts"]):
            raise ValueError("Blender worker receipt mismatch")
        geometry=probe_result(expected,report["probe_hits"])
        wanted=set(_instances(graph))
        if (len(report["instances"])!=len(wanted) or
            {x["id"] for x in report["instances"]}!=wanted):
            raise ValueError("Blender instance identity mismatch")
        names={"blend":"scene.blend","glb":"scene.glb","png":"render.png"}
        files={}
        for kind in plan["payload"]["config"]["artifacts"]:
            path=out/names[kind]
            if not path.is_file() or path.stat().st_size==0:
                raise ValueError("missing Blender artifact: "+kind)
            if kind=="png":_clean_png(path)
            files[kind]=dict(file=path.name,**file_hash(path))
        glb_check=(verify_glb(out/"scene.glb",graph,plan["payload"]["probes"],expected)
                   if "glb" in files else None)
        structural=geometry["passed"] and (glb_check is None or glb_check["passed"])
        receipt={"protocol":"forge.blender-receipt/1","source_hash":graph.source_hash,
                 "structural_pass":structural,"vertical_fov_deg":report["vertical_fov_deg"],
                 "plan_hash":plan["plan_hash"],"blender_version":report["blender_version"],
                 "geometry_probes":geometry,"instances":report["instances"],"artifacts":files,
                 "worker_sha256":file_hash(WORKER)["sha256"],
                 "glb_verification":glb_check,
                 "loss_manifest":{"geometry":"finite tessellation; sampled probes only",
                   "material":"legacy albedo; fixed roughness 0.5, metallic 0",
                   "glb_csg":"evaluated mesh; editable construction remains in plan and blend",
                   "unsupported":["rigs","garments","animation","non-manifold meshes","world simulation"]},
                 "worker_wall_seconds":elapsed,
                 "wall_seconds":time.perf_counter()-total_started,
                 "physical_proof":False,"realism_pass":False}
        (out/"receipt.json").write_bytes(canonical(receipt))
        (out/"plan.json").write_bytes(canonical(plan))
        (out/"worker.json").unlink()
        # Preserve Blender backup files only if explicitly listed; never publish stray files.
        for p in out.iterdir():
            if p.name not in {names[k] for k in files}|{"receipt.json","plan.json"}:
                raise ValueError("unexpected Blender output: "+p.name)
        if target.exists():raise FileExistsError(target)
        out.rename(target)
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene",type=Path);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--blender",default="blender");p.add_argument("--width",type=int,default=128)
    p.add_argument("--height",type=int,default=96);p.add_argument("--samples",type=int,default=8)
    p.add_argument("--artifacts",nargs="+",default=["blend","glb","png"])
    a=p.parse_args()
    graph=compile_graph(a.scene.read_text(encoding="utf-8"))
    result=execute(graph,a.out,blender=a.blender,width=a.width,height=a.height,
                   samples=a.samples,artifacts=a.artifacts)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["structural_pass"] else 2)


if __name__=="__main__":
    main()

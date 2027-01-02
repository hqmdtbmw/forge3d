"""Typed static PBR/vertex-stream lowering to Blender.

This is a compiler backend, not a physical-display or realism certificate.
Only explicit, supported features are lowered. All staged files are hashed.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import numpy as np

from . import mesh_streams,pbr_kernel,camera_projection
from .character_glb import _position_loss
from .scenegraph import canonical,digest

WORKER=Path(__file__).with_name("_blender_pbr_worker.py")


def _sha(raw):return hashlib.sha256(raw).hexdigest()


def stage(graph,blobs,folder,*,width=256,height=256,samples=16,view=None,camera_mode="auto"):
    if camera_mode not in ("auto","canonical","fit"):raise ValueError("invalid camera mode")
    authored=graph.scene_settings().get("camera")
    mode=("canonical" if authored is not None else "fit") if camera_mode=="auto" else camera_mode
    if mode=="canonical":
        if authored is None:raise ValueError("canonical camera is missing")
        if view is not None:raise ValueError("view override requires explicit fit mode")
        camera_projection.frame(authored,width,height)
    if view is None:view=(1.4,-2.,1.1)
    if (type(width)!=int or type(height)!=int or not 16<=width<=1024 or not 16<=height<=1024 or
        type(samples)!=int or not 1<=samples<=64 or len(view)!=3 or
        not np.isfinite(view).all() or np.linalg.norm(view)<1e-9):
        raise ValueError("invalid PBR render configuration")
    root=Path(folder);root.mkdir(parents=True,exist_ok=False)
    (root/"assets").mkdir();seen=set();instances=[];geometries={};materials={};textures={}
    def visit(k):
        if k in seen:return
        seen.add(k);n=graph.nodes[k]
        if n.kind=="group":
            for c in n.inputs:visit(c)
        elif n.kind=="instance":instances.append(n)
        else:raise ValueError("PBR backend requires static groups and instances")
    for k in graph.outputs:visit(k)
    if not instances or len(instances)>128:raise ValueError("invalid PBR instance count")
    def save_array(key,arrays):
        f=root/"assets"/(key+".npz")
        np.savez(f,**arrays)
        return {"file":f.name,"sha256":_sha(f.read_bytes()),"bytes":f.stat().st_size}
    bounds=[];world_vertices=[]
    for n in instances:
        geom,mat=n.inputs;gn=graph.nodes[geom];mn=graph.nodes[mat]
        if gn.kind not in ("mesh","surface") or mn.kind!="pbr_material":
            raise ValueError("PBR backend requires identified triangle geometry and PBR material")
        p=gn.spec()["params"]
        if "streams" not in p:raise ValueError("PBR backend requires bound vertex streams")
        if set(p["streams"])-{"NORMAL","TANGENT","TEXCOORD_0","TEXCOORD_1","TEXCOORD_2","COLOR_0"}:
            raise ValueError("unsupported Blender vertex stream")
        if "NORMAL" not in p["streams"]:raise ValueError("PBR backend requires authored normals")
        if geom not in geometries:
            precision=_position_loss(p["vertices"],p["triangles"])
            arrays={"positions":np.asarray(p["vertices"],dtype="<f8"),
                    "triangles":np.asarray(p["triangles"],dtype="<i4")}
            arrays.update({k:mesh_streams.read(k,d,blobs) for k,d in p["streams"].items()})
            stream_error={k:float(np.max(np.abs(a.astype(np.float32).astype(float)-a)))
                          for k,a in arrays.items() if k not in ("positions","triangles")}
            if any(e>1e-6 for e in stream_error.values()):
                raise ValueError("vertex stream float32 conversion exceeds gate")
            geometries[geom]=dict(save_array("geom."+digest(geom)[:24],arrays),
                                  position_precision=precision,stream_float32_max_abs=stream_error)
        if mat not in materials:
            mp=mn.spec()["params"];slots=[]
            if mp["normal_scale"]<0:raise ValueError("negative normal scale requires a frame-aware backend")
            for slot,tid in zip(mp["slots"],mn.inputs):
                td=graph.nodes[tid].spec()["params"]
                source=blobs.verify(td["object"],td["bytes"])
                pbr_kernel.validate_bytes(source,td)
                filename=td["object"]+pbr_kernel.MIMES[td["mime"]]
                if filename not in textures:
                    shutil.copyfile(source,root/"assets"/filename);textures[filename]=td["object"]
                if slot["sampler"]["wrap_s"]!=slot["sampler"]["wrap_t"]:
                    raise ValueError("Blender bridge cannot represent different S/T wrap")
                if slot["sampler"]["mag"] not in (None,9729) or slot["sampler"]["min"] not in (None,9729,9987):
                    raise ValueError("Blender bridge supports linear filtering only")
                slots.append(dict(slot,image=filename))
            materials[mat]=dict(mp,slots=slots)
        t=n.spec()["params"]["translation"]
        v=np.asarray(p["vertices"],float)+t
        world_vertices.append(v)
        bounds.extend((v.min(axis=0),v.max(axis=0)))
    b=np.asarray(bounds);lo=b.min(axis=0);hi=b.max(axis=0)
    center=(lo+hi)*.5;scale=float(np.linalg.norm(hi-lo))
    if not math.isfinite(scale) or scale<=1e-9:raise ValueError("degenerate PBR bounds")
    direction=np.array(view,dtype=float,copy=True);direction/=np.linalg.norm(direction)
    right=np.cross([0.,1.,0.],direction)
    if np.linalg.norm(right)<1e-8:raise ValueError("view must not be parallel to world up")
    right/=np.linalg.norm(right);up=np.cross(direction,right)
    points=np.concatenate(world_vertices)
    px=points@right;py=points@up
    span_x=float(np.ptp(px));span_y=float(np.ptp(py))
    center+=right*((float(px.min())+float(px.max()))*.5-float(center@right))
    center+=up*((float(py.min())+float(py.max()))*.5-float(center@up))
    ortho=max(span_x,span_y*width/height)*1.18
    if not math.isfinite(ortho) or ortho<=1e-9:raise ValueError("degenerate projected bounds")
    camera=({"mode":"perspective","spec":authored,
             "probe":camera_projection.probes(authored,width,height,points),
             "clip":camera_projection.clip_range(authored,width,height,points)}
            if mode=="canonical" else
            {"mode":"fit-ortho","center":center.tolist(),"scale":scale,"view":list(view),"ortho":ortho})
    environment=graph.scene_settings().get("environment") if mode=="canonical" else None
    if environment is not None and (not isinstance(environment,(list,tuple)) or len(environment)!=3 or
        not np.isfinite(environment).all() or min(environment)<0):
        raise ValueError("PBR canonical camera requires an explicit uniform RGB environment; physical skies need an adapter")
    lighting=({"mode":"uniform-radiance","radiance":list(environment)} if environment is not None
              else {"mode":"studio-preview"})
    payload={"protocol":"forge.blender-pbr-plan/2","source_hash":graph.source_hash,
             "worker_sha256":_sha(WORKER.read_bytes()),
             "geometries":geometries,"materials":materials,"textures":textures,
             "instances":[{"id":n.id,"geometry":n.inputs[0],"material":n.inputs[1],
                           "translation":n.spec()["params"]["translation"]} for n in instances],
             "camera":camera,"lighting":lighting,
             "config":{"width":width,"height":height,"samples":samples}}
    plan={"payload":payload,"hash":digest(payload)}
    (root/"plan.json").write_bytes(canonical(plan))
    return plan


def verify_worker_result(plan,work,*,reference=False):
    """Verify worker binding, projection and image closure for either process mode."""
    work=Path(work)
    worker=json.loads((work/"worker.json").read_text())
    if worker["plan_hash"]!=plan["hash"]:raise ValueError("worker plan binding mismatch")
    camera=plan["payload"]["camera"]
    projection_check=(camera_projection.verify(camera["probe"],worker["camera_projections"])
                      if camera["mode"]=="perspective" else None)
    expected={"canonical.png","reference.png"} if reference else {"canonical.png"}
    if set(worker["images"])!=expected:raise ValueError("worker image inventory mismatch")
    for name,sha in worker["images"].items():
        path=work/name
        if path.is_symlink() or _sha(path.read_bytes())!=sha:
            raise ValueError("worker image hash mismatch")
    return worker,projection_check


def render(graph,blobs,output,*,blender="blender",width=256,height=256,samples=16,
           view=None,camera_mode="auto",reference=None,reference_root=None,timeout=300):
    dest=Path(output).absolute()
    if dest.exists():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=".forge-pbr-",dir=dest.parent) as td:
        root=Path(td);work=root/"stage"
        plan=stage(graph,blobs,work,width=width,height=height,samples=samples,view=view,camera_mode=camera_mode)
        cmd=[str(blender),"-b","--factory-startup","--disable-autoexec","-t","2","--python-exit-code","1",
             "--python",str(WORKER),"--",str(work)]
        reference_evidence=None
        if reference is not None:
            if reference_root is None:raise ValueError("reference requires a confined asset root")
            from .gltf_seed import _capture
            name,files,_,_,inventory=_capture(reference,reference_root)
            reference_evidence={"source":inventory["source"],"inventory_hash":inventory["inventory_sha256"]}
            for path,raw in files.items():
                target=work/"reference"/path;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(raw)
            cmd.append(str(work/"reference"/name))
        # Blender embeds a different Python/NumPy ABI from the host process.
        # Never let host Python paths or startup hooks shadow its bundled runtime.
        env={k:v for k,v in os.environ.items() if k not in {
            "PYTHONPATH","PYTHONHOME","PYTHONUSERBASE","PYTHONSTARTUP","PYTHONINSPECT"}}
        run=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout,env=env)
        if run.returncode or not (work/"worker.json").is_file():
            raise RuntimeError("Blender PBR worker failed: "+(run.stdout+run.stderr)[-4000:])
        worker,projection_check=verify_worker_result(plan,work,reference=reference is not None)
        camera=plan["payload"]["camera"]
        result={"protocol":"forge.blender-pbr-render/1","source_hash":graph.source_hash,
                "worker_sha256":plan["payload"]["worker_sha256"],
                "reference_evidence":reference_evidence,
                "camera_mode":camera["mode"],"lighting_mode":plan["payload"]["lighting"]["mode"],
                "camera_projection_check":projection_check,
                "plan_hash":plan["hash"],"worker":worker,"wall_seconds":time.perf_counter()-start,
                "physical_timed_instant":"FAIL","realism":"FAIL"}
        published=root/"published";published.mkdir()
        for name in worker["images"]:shutil.copyfile(work/name,published/name)
        (published/"render.json").write_bytes(canonical(result))
        if dest.exists():raise FileExistsError(dest)
        published.rename(dest)
    return result

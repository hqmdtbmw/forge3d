#!/usr/bin/env python3
"""Reimport the actual observed-visit GLB and compare every identified part."""
import argparse,hashlib,json,sys,time
from pathlib import Path
import bpy
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.pose_parity import distances,passes


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def coords(ob):
    dg=bpy.context.evaluated_depsgraph_get();ev=ob.evaluated_get(dg);m=ev.to_mesh()
    p=np.asarray([list(ev.matrix_world@v.co) for v in m.vertices])
    ev.to_mesh_clear()
    return p


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","glb","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--tolerance-mm",type=float,default=1.)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists() or a.out.is_symlink() or not 0<a.tolerance_mm<=100:
        raise ValueError("fresh output and positive tolerance required")
    t=time.perf_counter();hashes={n:sha(getattr(a,n)) for n in ("scene","glb")}
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    s=bpy.context.scene;fps=s.render.fps;fps_base=s.render.fps_base;first=s.frame_start;last=s.frame_end
    frames=[first,20,38,58,76,last]
    objects=sorted((o for o in s.objects if o.type=="MESH" and o.name.startswith("Visit | ")),key=lambda o:o.name)
    if len(objects)!=8 or frames!=sorted(set(frames)):raise ValueError("unexpected source")
    source={}
    for ob in objects:
        attr=ob.data.attributes.get("source_vertex_id")
        if not attr:raise ValueError("source identity missing")
        ids=np.asarray([v.value for v in attr.data],dtype=np.int64)
        order=np.argsort(ids);ids=ids[order]
        if len(set(map(int,ids)))!=len(ids):raise ValueError("duplicate source identity")
        source[ob.name]=(ids,[])
    for f in frames:
        s.frame_set(f);bpy.context.view_layer.update()
        for ob in objects:
            ids,rows=source[ob.name]
            raw_ids=np.asarray([v.value for v in ob.data.attributes["source_vertex_id"].data],dtype=np.int64)
            order=np.argsort(raw_ids);rows.append(coords(ob)[order])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.render.fps=fps;s.render.fps_base=fps_base
    s.frame_start=first;s.frame_end=last
    bpy.ops.import_scene.gltf(filepath=str(a.glb.resolve()))
    rows={};tol=a.tolerance_mm/1000.
    imported={}
    for name,(ids,_) in source.items():
        ob=bpy.data.objects.get(name)
        if not ob or ob.type!="MESH":raise ValueError("missing imported part: "+name)
        attr=ob.data.attributes.get("_FORGE_SOURCE_ID")
        if not attr or not ob.data.shape_keys:raise ValueError("missing imported source IDs or morphs")
        vals=np.asarray([v.value for v in attr.data])
        if not np.isfinite(vals).all() or np.max(np.abs(vals-np.round(vals)))>1e-6:
            raise ValueError("invalid source IDs")
        vals=np.round(vals).astype(np.int64)
        ix=np.searchsorted(ids,vals)
        if np.any(ix>=len(ids)) or not np.array_equal(ids[ix],vals) or set(map(int,ix))!=set(range(len(ids))):
            raise ValueError("incomplete imported identity")
        imported[name]=(ob,ix)
    # glTF time zero corresponds to the first authored frame. Blender's
    # importer may place it at frame zero; derive the offset from real actions.
    ranges=[]
    for ob,_ in imported.values():
        ad=ob.data.shape_keys.animation_data
        if ad and ad.action:ranges.append(tuple(ad.action.frame_range))
        elif ad and ad.nla_tracks:
            ranges.extend((st.frame_start,st.frame_end) for tr in ad.nla_tracks for st in tr.strips)
        else:raise ValueError("missing imported animation action")
    start_frame=min(x[0] for x in ranges);end_frame=max(x[1] for x in ranges)
    offset=start_frame-first
    if abs((end_frame-start_frame)-(last-first))>1e-3 or abs(offset-round(offset))>1e-3:
        raise ValueError("unexpected animation time range")
    for name in source:rows[name]=[]
    for fi,f in enumerate(frames):
        frame=f+round(offset);s.frame_set(int(frame));bpy.context.view_layer.update()
        for name,(ob,ix) in imported.items():
            expected=source[name][1][fi][ix];actual=coords(ob)
            if actual.shape!=expected.shape:raise ValueError("imported topology changed")
            rows[name].append({"source_frame":f,"import_frame":frame,**distances(expected,actual)})
    # A static or accidentally muted export must not pass by comparing only
    # a rest pose. Remove the actual imported morphs as a negative control.
    fi=frames.index(38);s.frame_set(int(38+round(offset)));bpy.context.view_layer.update()
    control=0.
    for name,(ob,ix) in imported.items():
        key=ob.data.shape_keys.key_blocks.get("Phone arm lift | 6 degrees")
        if not key:raise ValueError("missing phone-arm morph")
        key.mute=True
        bpy.context.view_layer.update()
        err=distances(source[name][1][fi][ix],coords(ob))["max_m"]
        control=max(control,err)
        key.mute=False
    passed=all(passes(v,tol,0) for v in rows.values()) and control>tol
    if hashes!={n:sha(getattr(a,n)) for n in hashes}:raise ValueError("input changed")
    report={"protocol":"forge.observed-visit-glb-audit/1","input_sha256":hashes,
      "audit_sha256":sha(Path(__file__)),"blender":bpy.app.version_string,
      "import_frame_range":[start_frame,end_frame],"time_offset_frames":offset,
      "tolerance_m":tol,"parts":rows,"muted_morph_control_max_m":control,
      "negative_control_rejected":control>tol,"portable_gate":"PASS" if passed else "FAIL",
      "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVALIDATED",
      "scope":"Sampled reimported geometry of eight observed surfaces; not a general rig or viewer test.",
      "wall_ms":(time.perf_counter()-t)*1000}
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("OBSERVED_GLB_AUDIT",report["portable_gate"],flush=True)
    return 0 if passed else 2


if __name__=="__main__":sys.exit(main())

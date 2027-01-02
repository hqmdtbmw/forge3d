#!/usr/bin/env python3
"""Export the editable observed shot's eight parts and morph clip as one GLB."""
import argparse,hashlib,json,sys,tempfile,time
from pathlib import Path
import bpy
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from forge.glb_animation import convert,split,with_asset_metadata


def sha(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("scene","out","report"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (any(x.exists() or x.is_symlink() for x in (a.out,a.report)) or
        a.out.resolve()==a.report.resolve() or a.out.suffix!=".glb" or a.report.suffix!=".json"):
        raise ValueError("distinct fresh outputs required")
    t=time.perf_counter();digest=sha(a.scene)
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    s=bpy.context.scene
    parts=sorted((o for o in s.objects if o.type=="MESH" and o.name.startswith("Visit | ")),key=lambda o:o.name)
    if len(parts)!=8:raise ValueError("expected eight observed parts")
    bpy.ops.object.select_all(action="DESELECT")
    counts={}
    for ob in parts:
        mesh=ob.data;attr=mesh.attributes.get("source_vertex_id")
        if not attr or not mesh.shape_keys or "_FORGE_SOURCE_ID" in mesh.attributes:
            raise ValueError("source identity and morph keys required")
        ids=np.asarray([v.value for v in attr.data],dtype=np.int64)
        if len(ids)!=len(mesh.vertices) or len(set(map(int,ids)))!=len(ids) or np.any(ids<0) or np.any(ids>=2**24):
            raise ValueError("invalid source identity")
        tag=mesh.attributes.new("_FORGE_SOURCE_ID","FLOAT","POINT")
        tag.data.foreach_set("value",ids.astype(np.float32))
        ob.select_set(True)
        counts[ob.name]=len(ids)
    bpy.context.view_layer.objects.active=parts[0]
    s.frame_set(s.frame_start)
    with tempfile.TemporaryDirectory() as tmp:
        raw=Path(tmp)/"raw.glb";joined=Path(tmp)/"joined.glb"
        bpy.ops.export_scene.gltf(filepath=str(raw),export_format="GLB",use_selection=True,
          export_animations=True,export_animation_mode="SCENE",export_frame_range=True,
          export_force_sampling=True,export_frame_step=1,export_morph=True,
          export_morph_animation=True,export_morph_normal=True,export_attributes=True)
        convert(raw,joined)
        doc,_=split(joined.read_bytes())
        paths=[c["target"]["path"] for c in doc["animations"][0]["channels"]]
        if paths.count("weights")!=len(parts):raise ValueError("missing part morph channels")
        if len(doc["meshes"])!=len(parts):raise ValueError("unexpected mesh count")
        if not all("_FORGE_SOURCE_ID" in p["attributes"] for m in doc["meshes"] for p in m["primitives"]):
            raise ValueError("missing source IDs")
        if sha(a.scene)!=digest:raise ValueError("source changed")
        pins=json.loads((ROOT/"assets/observed-station-pins.json").read_text())
        encoded=with_asset_metadata(joined.read_bytes(),
          copyright=pins["scan"]["credit"]+"; CC BY 4.0 ("+pins["scan"]["license"]+"). Modified for FORGE.",
          provenance={"source":pins["scan"]["source"],"license":pins["scan"]["license"],
                      "source_archive_sha256":pins["scan"]["archive_sha256"],
                      "changes":"Surface partition and authored candidate motion"})
        with a.out.open("xb") as f:f.write(encoded)
    report={"protocol":"forge.observed-visit-glb/1","scene_sha256":digest,
      "export_sha256":sha(a.out),"bytes":a.out.stat().st_size,"parts":counts,
      "morph_channels":paths.count("weights"),"fps":s.render.fps/s.render.fps_base,
      "frames":[s.frame_start,s.frame_end],"wall_ms":(time.perf_counter()-t)*1000,
      "blender":bpy.app.version_string,"portable_pose":"UNVERIFIED_REIMPORT_REQUIRED",
      "physical":"FAIL_NOT_CAPTURED","realism":"FAIL_UNVALIDATED",
      "scope":"Observed surface pieces only; no hidden body or anatomical rig."}
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("OBSERVED_GLB",json.dumps(report),flush=True)


if __name__=="__main__":main()

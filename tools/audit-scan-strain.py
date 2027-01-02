"""Audit edge strain and split-source seam coherence on a saved Blender scene.

This is a sampled diagnostic. It does not certify continuous collision,
anatomy, garment fit, visual quality, or physical display timing.
"""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy
import numpy as np

PARTS=("body","jacket","trousers","shoes","headwear","scan_artifact")

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def points(mesh):
    p=np.empty(3*len(mesh.vertices),np.float32);mesh.vertices.foreach_get("co",p)
    return p.reshape(-1,3).astype(float)

def summary(v):
    return {"p01":float(np.quantile(v,.01)),"p50":float(np.quantile(v,.5)),
            "p95":float(np.quantile(v,.95)),"p99":float(np.quantile(v,.99)),
            "max":float(np.max(v)),"fraction_over_1_5":float(np.mean(v>1.5))}

def main():
    p=argparse.ArgumentParser();p.add_argument("--scene",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():raise ValueError("fresh audit output required")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    scene=bpy.context.scene;rows=[]
    for frame in sorted({scene.frame_start,10,19,28,scene.frame_end}):
        if frame>scene.frame_end:continue
        scene.frame_set(frame);dg=bpy.context.evaluated_depsgraph_get()
        seams={};gaps=[];strain={}
        for part in PARTS:
            ob=bpy.data.objects["Human_"+part];ev=ob.evaluated_get(dg);m=ev.to_mesh()
            x=points(m);rest=points(ob.data)
            edges=np.empty(2*len(ob.data.edges),np.int32)
            ob.data.edges.foreach_get("vertices",edges);u,v=edges.reshape(-1,2).T
            length=np.linalg.norm(rest[u]-rest[v],axis=1);good=length>.0003
            ratio=np.linalg.norm(x[u[good]]-x[v[good]],axis=1)/length[good]
            strain[part]=dict(summary(ratio),edges=len(ratio))
            src=np.empty(len(ob.data.vertices),np.int32)
            ob.data.attributes["source_vertex_id"].data.foreach_get("value",src)
            for sid,q in zip(src,x):
                if part=="scan_artifact":continue  # hidden artifact is not a physical seam
                if int(sid) in seams:gaps.append(float(np.linalg.norm(q-seams[int(sid)])))
                else:seams[int(sid)]=q.copy()
            ev.to_mesh_clear()
        rows.append({"frame":frame,"strain":strain,"shared_source_pairs":len(gaps),
          "seam_p95_m":float(np.quantile(gaps,.95)) if gaps else 0.,
          "seam_max_m":max(gaps,default=0.)})
    out={"protocol":"forge.scan-strain-audit/1","scene_sha256":sha(a.scene),
         "frames":rows,"minimum_rest_edge_m":.0003,
         "scope":"five sampled poses; edge ratios are not collision or realism certification",
         "seams_passed":all(r["seam_max_m"]<=2e-5 for r in rows)}
    a.out.write_text(json.dumps(out,indent=2)+"\n")
    print("STRAIN",json.dumps({"seams_passed":out["seams_passed"],
      "max_seam_m":max(r["seam_max_m"] for r in rows),
      "max_p99":{p:max(r["strain"][p]["p99"] for r in rows) for p in PARTS}}))

if __name__=="__main__":main()

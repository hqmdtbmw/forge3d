"""Check the scan walk's actual Blender camera against FORGE's Y-up projection.

This validates camera math and full-scene framing, not visual quality or timing.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge import camera_projection
from forge.human_scan import PARTS

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def yup(v):return (v[0],v[2],-v[1])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--scene",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():raise ValueError("new report required")
    bpy.ops.wm.open_mainfile(filepath=str(a.scene.resolve()))
    s=bpy.context.scene;cam=s.camera
    if (s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage)!=(1920,1080,100):
        raise ValueError("expected full authored frame")
    if cam.data.type!="PERSP" or abs(cam.data.lens-55)>1e-5 or abs(cam.data.sensor_width-36)>1e-5:
        raise ValueError("unexpected authored camera")
    width,height=1920,1080
    fov=math.degrees(2*math.atan((36/(2*55))/(width/height)))
    base=Vector((1.1,6.5,1.5));target=Vector((.06,0,.92))
    rows=[]
    for f in sorted({s.frame_start,10,19,28,s.frame_end}):
        if f>s.frame_end:continue
        s.frame_set(f);dg=bpy.context.evaluated_depsgraph_get()
        eye=cam.matrix_world.translation;look=target+(eye-base)
        spec={"position":list(yup(eye)),"look_at":list(yup(look)),"up":[0,1,0],
              "fov_deg":fov,"width":width,"height":height}
        points=[]
        for part in PARTS:
            if part=="scan_artifact":continue
            obj=bpy.data.objects["Human_"+part].evaluated_get(dg);mesh=obj.to_mesh()
            points.extend([obj.matrix_world@v.co for v in mesh.vertices])
            obj.to_mesh_clear()
        canonical=np.asarray([yup(v) for v in points])
        projected=camera_projection.project(canonical,spec,width,height)
        outside=int(np.sum(np.any((projected[:,:2]<0)|(projected[:,:2]>1),axis=1)))
        indices=np.linspace(0,len(points)-1,32,dtype=int)
        native=[]
        for i in indices:
            v=world_to_camera_view(s,cam,points[i]);native.append((v.x,1-v.y,v.z))
        native=np.asarray(native)
        error=np.abs(native-projected[indices])
        px=float(np.max(error[:,:2]*np.array([width,height])))
        depth=float(error[:,2].max())
        rows.append({"frame":f,"vertices_checked":len(points),"outside_frame":outside,
                     "projection_probes":len(indices),"max_error_px":px,"max_depth_error_m":depth})
    report={"protocol":"forge.human-camera-audit/1","scene_sha256":sha(a.scene),
      "vertical_fov_deg":fov,"coordinate_adapter":"Blender Z-up -> FORGE Y-up: x,z,-y",
      "frames":rows,"passed":all(r["outside_frame"]==0 and r["max_error_px"]<=.05 and
                                  r["max_depth_error_m"]<=2e-4 for r in rows),
      "scope":"sampled camera projection and framing only; not physical or beauty"}
    a.out.write_text(json.dumps(report,indent=2)+"\n");print("CAMERA_AUDIT",json.dumps(report))

if __name__=="__main__":main()

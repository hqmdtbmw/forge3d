"""Blender EXR/PFM bridge for standalone Open Image Denoise.

Run inside Blender. PFM is linear float32, little-endian, bottom row first.
Display conversion happens only after denoising, using the declared AgX view.
"""
import argparse,sys
from pathlib import Path
import bpy
import numpy as np
p=argparse.ArgumentParser();p.add_argument("mode",choices=["to-pfm","to-png"])
p.add_argument("--input",required=True);p.add_argument("--out",required=True)
p.add_argument("--noncolor",action="store_true")
a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
if a.mode=="to-pfm":
    im=bpy.data.images.load(a.input,check_existing=False)
    if a.noncolor:im.colorspace_settings.name="Non-Color"
    w,h=im.size;buf=np.empty(w*h*4,dtype=np.float32);im.pixels.foreach_get(buf)
    rgb=np.ascontiguousarray(buf.reshape(h,w,4)[:,:,:3],dtype="<f4")
    with open(a.out,"wb") as f:f.write(f"PF\n{w} {h}\n-1.0\n".encode());f.write(rgb.tobytes())
else:
    with open(a.input,"rb") as f:
        if f.readline().strip()!=b"PF":raise ValueError("RGB PFM required")
        w,h=map(int,f.readline().split());scale=float(f.readline())
        if scale>=0:raise ValueError("little-endian PFM required")
        rgb=np.frombuffer(f.read(),dtype="<f4").reshape(h,w,3)
    rgba=np.ones((h,w,4),np.float32);rgba[:,:,:3]=rgb
    im=bpy.data.images.new("denoised linear",width=w,height=h,float_buffer=True,alpha=False)
    im.pixels.foreach_set(rgba.ravel());im.update()
    scene=bpy.context.scene;scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB";scene.render.image_settings.color_depth="16"
    scene.view_settings.view_transform="AgX";scene.view_settings.look="AgX - Medium High Contrast"
    scene.view_settings.exposure=-.25
    im.save_render(a.out,scene=scene)

#!/usr/bin/env python3
"""Denoise full linear Cycles passes in a separate, lightweight Blender process."""
import argparse
import json
import sys
import struct
from pathlib import Path
import bpy


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    d=a.dir.resolve()
    raw=d/"raw.exr";den=d/"denoised.exr";out=d/"render.png"
    if not raw.is_file() or den.exists() or out.exists():
        raise ValueError("raw input and fresh outputs required")
    scene=bpy.context.scene
    scene.render.engine="CYCLES";bpy.context.view_layer.name="scene_main"
    scene.cycles.use_denoising=True;scene.cycles.denoiser="OPENIMAGEDENOISE"
    scene.view_layers[0].cycles.denoising_store_passes=True
    scene.view_layers[0].use_pass_vector=True
    result=bpy.ops.cycles.denoise_animation(input_filepath=str(raw),output_filepath=str(den))
    if result!={"FINISHED"} or not den.is_file() or den.stat().st_size<1024:
        raise ValueError("offline denoise failed")
    image=bpy.data.images.load(str(den),check_existing=False)
    # Blender reports (0, 0) for a multilayer Image until it is saved.
    # Validate the actual PNG IHDR after the color-managed export instead.
    receipt=json.loads((d/"receipt.json").read_text())
    if receipt.get("stage")!="RAW_FULL_REQUIRES_OFFLINE_DENOISE":
        raise ValueError("not a full-quality raw render")
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look=receipt["color_look"]
    scene.view_settings.exposure=receipt["exposure"]
    scene.view_settings.gamma=receipt["gamma"]
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGB"
    image.save_render(str(out),scene=scene)
    if not out.is_file() or out.stat().st_size<1024:raise ValueError("PNG export failed")
    with out.open("rb") as f: header=f.read(24)
    if header[:8]!=b"\x89PNG\r\n\x1a\n" or struct.unpack(">II",header[16:24])!=(1920,1080):
        raise ValueError("unexpected PNG dimensions")


if __name__=="__main__":main()

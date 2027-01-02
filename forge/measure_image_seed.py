"""Real-photo silhouette seed regression using a pinned public-domain image.

The annotation is a coarse hand-drawn outline, not ground truth anatomy. This
study tests ingestion, replay and export, not identity or production realism.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from .image_seed import write_bundle, verify_bundle
from .dissection import DissectionJournal
from .scenegraph import compile_graph

SOURCE_URL="https://raw.githubusercontent.com/scikit-image/scikit-image/v0.25.2/skimage/data/astronaut.png"
SOURCE_SHA256="88431cd9653ccd539741b555fb0a46b61558b301d4110412b5bc28b5e3ea6cb5"
CROP=(140,8,315,183)
# Approximate visible head outline in source-image coordinates, not anatomy.
OUTLINE=((165,64),(177,43),(206,24),(229,16),(251,18),(271,28),(286,42),
         (299,62),(302,81),(294,101),(279,118),(270,136),(258,152),(251,165),
         (228,176),(203,174),(185,163),(173,146),(163,128),(153,109),(152,84))


def prepare_views(source,root):
    from PIL import Image, ImageDraw, ImageCms
    import io
    source=Path(source)
    if hashlib.sha256(source.read_bytes()).hexdigest()!=SOURCE_SHA256:
        raise ValueError("NASA source image hash mismatch")
    root=Path(root)
    with Image.open(source) as image:
        if image.size!=(512,512):raise ValueError("unexpected source dimensions")
        if image.info.get("icc_profile"):
            profile=ImageCms.ImageCmsProfile(io.BytesIO(image.info["icc_profile"]))
            image=ImageCms.profileToProfile(image,profile,ImageCms.createProfile("sRGB"),outputMode="RGB")
        crop=image.crop(CROP).resize((32,32),Image.Resampling.LANCZOS)
        crop.info.clear()
        crop.save(root/"front.png")
    mask=Image.new("L",(512,512),0)
    ImageDraw.Draw(mask).polygon(OUTLINE,fill=255)
    mask.crop(CROP).resize((32,32),Image.Resampling.NEAREST).save(root/"mask.png")
    return {"front":{"image":root/"front.png","mask":root/"mask.png"}}


def measure(source,blender=None):
    with tempfile.TemporaryDirectory(prefix="forge-photo-seed-") as td:
        root=Path(td)
        views=prepare_views(source,root)
        bundle=root/"bundle"
        evidence=write_bundle(views,bundle,depth_cells=8,cell_m=.01,mask_mode="luma")
        replay=verify_bundle(bundle)
        graph=compile_graph((bundle/"scene.json").read_text())
        node=next(n for n in graph.nodes.values() if n.kind=="mesh")
        p=node.spec()["params"]
        idx=max(range(len(p["vertices"])),key=lambda i:p["vertices"][i][0])
        vid=p["vertex_ids"][idx];point=p["vertices"][idx].copy();point[0]+=.0001
        j=DissectionJournal(root/"journal");base=j.create(graph)
        view=j.pin_mesh(base,node.id,[vid])
        head=j.apply_mesh(base,view,[{"id":vid,"point":point}])
        history=j.verify_history(head)
        export=None
        if blender:
            from .blender_adapter import execute
            r=execute(j.checkout(head),root/"blender",blender=blender,width=64,height=64,
                      samples=2,artifacts=("glb",))
            export={"version":r["blender_version"],"structural_pass":r["structural_pass"],
                    "blender_probes":r["geometry_probes"],"glb_probes":r["glb_verification"]["geometry_probes"],
                    "wall_seconds":r["wall_seconds"]}
        return {"protocol":"forge.image-seed-study/1","source_url":SOURCE_URL,
            "source_sha256":SOURCE_SHA256,"source_license":"public domain per scikit-image/NASA",
            "annotation":{"type":"hand-drawn coarse outline","crop":list(CROP),
                          "polygon":[list(x) for x in OUTLINE],"resample":[32,32],
                          "photo_filter":"Lanczos","mask_filter":"nearest",
                          "colour":"embedded ICC converted to sRGB, metadata removed"},
            "seed":evidence,"bundle_replay":replay,"mesh_history_verified":history["verified"],
            "mesh_history_revisions":history["revisions"],"blender":export,
            "physical_timed_instant":"FAIL","realism":"FAIL","identity":"UNVERIFIED",
            "note":"Real photograph, approximate mask, single-view depth prior. Front IoU is not "
                   "independent identity or 3D evidence. No anatomical or motion claim."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--blender")
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=measure(a.source,a.blender)
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()

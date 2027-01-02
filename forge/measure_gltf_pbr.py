"""Measure canonical PBR channel binding against pinned SciFi Helmet texels."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import time

import numpy as np

from . import gltf_pbr,pbr_kernel
from .dissection import DissectionJournal
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import digest


def _srgb(x):
    x=np.asarray(x,float)
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def measure(root):
    import hashlib
    from PIL import Image
    root=Path(root)
    for name,sha in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:
            raise ValueError("pinned source hash mismatch: "+name)
    doc=json.loads((root/"SciFiHelmet.gltf").read_text())
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="forge-pbr-study-") as td:
        j=DissectionJournal(Path(td)/"journal")
        graph,evidence=gltf_pbr.bind(root/"SciFiHelmet.gltf",root,j.blobs)
        mat=next(n for n in graph.nodes.values() if n.kind=="pbr_material")
        material=doc["materials"][0];p=material["pbrMetallicRoughness"]
        info={"base_color":p["baseColorTexture"],"metal_rough":p["metallicRoughnessTexture"],
              "normal":material["normalTexture"],"occlusion":material["occlusionTexture"]}
        images={}
        for role,row in info.items():
            image=doc["images"][doc["textures"][row["index"]]["source"]]
            with Image.open(root/image["uri"]) as im:images[role]=im.convert("RGBA")
        dims={im.size for im in images.values()}
        if len(dims)!=1:raise ValueError("study requires equal texture dimensions")
        w,h=next(iter(dims));xy=[((i*137+19)%w,(i*271+47)%h) for i in range(32)]
        uvs=[{0:[(x+.5)/w,(y+.5)/h]} for x,y in xy]
        got=pbr_kernel.evaluate_many(graph,mat.id,uvs,j.blobs)
        errors=[]
        for (x,y),row in zip(xy,got):
            tex={k:np.asarray(im.getpixel((x,y)),float)/255 for k,im in images.items()}
            bc=_srgb(tex["base_color"][:3])*p.get("baseColorFactor",[1,1,1,1])[:3]
            mr=tex["metal_rough"];normal=2*tex["normal"][:3]-1
            normal[:2]*=material["normalTexture"].get("scale",1);normal/=np.linalg.norm(normal)
            occ=1+material["occlusionTexture"].get("strength",1)*(tex["occlusion"][0]-1)
            expected=np.r_[bc,p.get("metallicFactor",1)*mr[2],p.get("roughnessFactor",1)*mr[1],normal,occ]
            actual=np.r_[row["base_color_linear"],row["metallic"],row["roughness"],row["normal_tangent"],row["occlusion"]]
            errors.append(float(np.max(np.abs(expected-actual))))
        rev=j.create(graph);history=j.verify_history(rev)
        return {"protocol":"forge.gltf-pbr-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"graph_hash":graph.source_hash,"binding":evidence,
                "texture_size":[w,h],"sample_count":len(xy),"sample_hash":digest(xy),
                "max_channel_error":max(errors),"channel_gate":max(errors)<=2e-6,
                "journal_texture_closure_verified":history["verified"],
                "wall_seconds":time.perf_counter()-start,"full_fidelity":"FAIL",
                "physical_timed_instant":"FAIL","realism":"FAIL",
                "scope":"Independent source texel/channel comparison at explicit UVs only. "
                        "Mesh UV/normal streams and rendering are not bound or verified."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=measure(a.source_root)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["channel_gate"] else 2)


if __name__=="__main__":main()

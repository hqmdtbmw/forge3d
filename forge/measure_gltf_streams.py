"""Measure source vertex streams and surface-to-PBR sampling on SciFi Helmet."""
import argparse
import json
from pathlib import Path
import tempfile
import time

import numpy as np

from . import gltf_streams,mesh_streams,pbr_kernel
from .dissection import DissectionJournal
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import digest


def _source_array(doc,raw,index):
    # Independent reader for the pinned sample's float32 vector accessors.
    a=doc["accessors"][index];v=doc["bufferViews"][a["bufferView"]]
    if a["componentType"]!=5126 or a.get("normalized",False):raise ValueError("unexpected study accessor")
    width={"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
    stride=v.get("byteStride",4*width);offset=v.get("byteOffset",0)+a.get("byteOffset",0)
    return np.ndarray((a["count"],width),dtype="<f4",buffer=raw,offset=offset,strides=(stride,4)).copy()


def _linear(rgb):
    x=np.asarray(rgb,float)
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def _bilinear(image,uv,srgb):
    # Pinned source uses repeat wrapping and linear magnification.
    w,h=image.size;x=uv[0]*w-.5;y=uv[1]*h-.5
    ix,iy=int(np.floor(x)),int(np.floor(y));fx,fy=x-ix,y-iy
    out=np.zeros(4)
    for dx,dy,weight in ((0,0,(1-fx)*(1-fy)),(1,0,fx*(1-fy)),
                         (0,1,(1-fx)*fy),(1,1,fx*fy)):
        c=np.asarray(image.getpixel(((ix+dx)%w,(iy+dy)%h)),float)/255
        if srgb:c[:3]=_linear(c[:3])
        out+=weight*c
    return out


def measure(root):
    import hashlib
    from PIL import Image
    root=Path(root)
    for name,sha in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:raise ValueError("source hash mismatch: "+name)
    doc=json.loads((root/"SciFiHelmet.gltf").read_text());raw=(root/"SciFiHelmet.bin").read_bytes()
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="forge-stream-study-") as td:
        j=DissectionJournal(Path(td)/"journal");g,e=gltf_streams.bind(root/"SciFiHelmet.gltf",root,j.blobs)
        geom=next(n for n in g.nodes.values() if n.kind=="surface")
        inst=next(n for n in g.nodes.values() if n.kind=="instance")
        mat=g.nodes[inst.inputs[1]]
        prim=doc["meshes"][0]["primitives"][0]
        expected={k:_source_array(doc,raw,i) for k,i in prim["attributes"].items() if k!="POSITION"}
        actual=geom.spec()["params"]["streams"]
        exact={k:bool(np.array_equal(mesh_streams.read(k,d,j.blobs,decoded=False),expected[k]))
               for k,d in actual.items()}
        if set(exact)!=set(expected):raise ValueError("source stream coverage mismatch")
        faces=geom.spec()["params"]["triangles"]
        samples=[((i*701+23)%len(faces),[.2,.3,.5]) for i in range(32)]
        interpolated=mesh_streams.interpolate_many(g,geom.id,samples,j.blobs)
        uv_errors=[]
        for (face,bary),row in zip(samples,interpolated):
            idx=faces[face];uv=np.asarray(bary)@expected["TEXCOORD_0"][idx].astype(float)
            uv_errors.append(float(np.max(np.abs(uv-row["TEXCOORD_0"]))))
        uvsets=[{0:r["TEXCOORD_0"]} for r in interpolated]
        channels=pbr_kernel.evaluate_many(g,mat.id,uvsets,j.blobs)
        srcmat=doc["materials"][0];p=srcmat["pbrMetallicRoughness"]
        infos={"base":p["baseColorTexture"],"mr":p["metallicRoughnessTexture"],
               "normal":srcmat["normalTexture"],"occ":srcmat["occlusionTexture"]}
        images={}
        for role,info in infos.items():
            tex=doc["textures"][info["index"]];image=doc["images"][tex["source"]]
            sampler=doc["samplers"][tex["sampler"]]
            if sampler.get("wrapS",10497)!=10497 or sampler.get("wrapT",10497)!=10497 or sampler.get("magFilter",9729)!=9729:
                raise ValueError("study requires repeat, linear magnification")
            with Image.open(root/image["uri"]) as im:images[role]=im.convert("RGBA")
        errors=[]
        for uv,row in zip(uvsets,channels):
            t={k:_bilinear(im,uv[0],k=="base") for k,im in images.items()}
            normal=2*t["normal"][:3]-1;normal[:2]*=srcmat["normalTexture"].get("scale",1)
            normal/=np.linalg.norm(normal)
            expected_channels=np.r_[t["base"][:3]*p.get("baseColorFactor",[1,1,1,1])[:3],
                p.get("metallicFactor",1)*t["mr"][2],p.get("roughnessFactor",1)*t["mr"][1],
                normal,1+srcmat["occlusionTexture"].get("strength",1)*(t["occ"][0]-1)]
            got=np.r_[row["base_color_linear"],row["metallic"],row["roughness"],
                      row["normal_tangent"],row["occlusion"]]
            errors.append(float(np.max(np.abs(expected_channels-got))))
        rev=j.create(g);history=j.verify_history(rev)
        first=mesh_streams.sample_surface(g,inst.id,*samples[0],j.blobs)
        return {"protocol":"forge.gltf-stream-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"graph_hash":g.source_hash,"binding_hash":e["evidence_hash"],
                "stream_rows":len(geom.spec()["params"]["vertices"]),"stream_exact":exact,
                "samples":len(samples),"sample_hash":digest(samples),"max_uv_error":max(uv_errors),
                "max_channel_error":max(errors),"journal_closure_verified":history["verified"],
                "surface_sample_has_tangent_frame":all(k in first["streams"] for k in ("NORMAL","TANGENT")),
                "gate":all(exact.values()) and max(uv_errors)<1e-9 and max(errors)<2e-6,
                "wall_seconds":time.perf_counter()-start,"render_verified":False,
                "full_fidelity":"FAIL","physical_timed_instant":"FAIL","realism":"FAIL",
                "scope":"Static source streams and explicit barycentric PBR channel sampling; "
                        "no rendered-image, animation, physical-device or frontier proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=measure(a.source_root)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if r["gate"] else 2)


if __name__=="__main__":main()

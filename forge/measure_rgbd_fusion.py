"""Pinned real TUM RGB-D reconstruction with a held-out depth gate."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import time

import numpy as np
from . import rgbd_assets,rgbd_fusion,pbr_glb,pbr_glb_verify
from .dissection import DissectionJournal
from .merkle_arrays import put_bytes
from .scenegraph import digest

SELECTION=Path(__file__).resolve().parent.parent/"benchmarks/sources/tum-freiburg1-xyz-selection.json"


def measure(source,selection=SELECTION,blender=None):
    root=Path(source).resolve();s=json.loads(Path(selection).read_bytes())
    if s["protocol"]!="forge.tum-selection/1":raise ValueError("unsupported selection")
    names={"rgb.txt","depth.txt","groundtruth.txt"}
    if set(s["metadata_sha256"])!=names:raise ValueError("invalid metadata inventory")
    metadata={}
    for name,h in s["metadata_sha256"].items():
        raw=(root/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError("metadata hash mismatch")
        metadata[name]=[line.split() for line in raw.decode().splitlines() if line and not line.startswith("#")]
    def pose(row):
        a=np.asarray([float(x) for x in row[1:]],float);x,y,z,w=a[3:]/np.linalg.norm(a[3:])
        m=np.eye(4);m[:3,:3]=[[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
            [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
            [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]]
        m[:3,3]=a[:3];return m
    selected=s["train"]+[s["heldout"]]
    anchor=np.diag([1.,-1.,-1.,1.])@np.linalg.inv(pose(selected[0]["groundtruth_row"]))
    gt={tuple(x) for x in metadata["groundtruth.txt"]}
    indexed={k:{(float(x[0]),x[1]) for x in metadata[k+".txt"]} for k in ("rgb","depth")}
    for f in selected:
        if (tuple(f["groundtruth_row"]) not in gt or
            float(f["groundtruth_row"][0])!=f["timestamps"]["pose"]):
            raise ValueError("pose not present in ground truth")
        if not np.allclose(anchor@pose(f["groundtruth_row"]),f["camera_to_world"],rtol=0,atol=1e-9):
            raise ValueError("selected pose differs from anchored ground truth")
        if f["intrinsics"]!=[525.,525.,319.5,239.5]:raise ValueError("unexpected TUM ROS calibration")
        for key in ("rgb","depth"):
            if (f["timestamps"][key],f["files"][key]["path"]) not in indexed[key]:
                raise ValueError("selected frame missing from source index")
    def file(f):
        p=(root/f["path"]).resolve()
        if not p.is_relative_to(root) or not p.is_file():raise ValueError("unsafe source path")
        raw=p.read_bytes()
        if len(raw)!=f["bytes"] or hashlib.sha256(raw).hexdigest()!=f["sha256"]:
            raise ValueError("source frame hash mismatch")
        return p
    def frame(f):
        return {"id":f["id"],"depth":file(f["files"]["depth"]),"rgb":file(f["files"]["rgb"]),
                **{k:f[k] for k in ("intrinsics","camera_to_world","timestamps")}}
    train=[frame(f) for f in s["train"]];held=frame(s["heldout"])
    with tempfile.TemporaryDirectory(prefix="forge-rgbd-study-") as td:
        j=DissectionJournal(Path(td)/"journal")
        prov=rgbd_assets.write_manifest(s["source"],s["config"],train,j.blobs)
        t=time.perf_counter();g,report=rgbd_fusion.reconstruct(prov,j.blobs);elapsed=time.perf_counter()-t
        geom=next(n for n in g.nodes.values() if n.kind=="surface").spec()["params"]
        def ref(path):return put_bytes(path.read_bytes(),j.blobs,True)
        heldrow={**{k:held[k] for k in ("id","intrinsics","camera_to_world","timestamps")},
                 "depth":ref(held["depth"]),"rgb":ref(held["rgb"])}
        metric=rgbd_fusion.heldout_depth(geom["vertices"],heldrow,j.blobs,s["config"]["depth_range_m"],s["config"]["depth_units_per_m"])
        wrong=copy.deepcopy(heldrow);pose=np.asarray(wrong["camera_to_world"])
        pose[:3,3]+=pose[:3,2]*.4;wrong["camera_to_world"]=pose.tolist()
        negative=rgbd_fusion.heldout_depth(geom["vertices"],wrong,j.blobs,s["config"]["depth_range_m"],s["config"]["depth_units_per_m"])
        rev=j.create(g);history=j.verify_history(rev);restored=j.restore_assets(rev,Path(td)/"restored")
        raw=pbr_glb.encode(g,j.blobs);glb=pbr_glb_verify.verify(g,j.blobs,raw)
        render={"status":"UNMEASURED"}
        if blender:
            from . import blender_pbr
            from .character_glb_verify import _chunks
            from .character_pbr import pack
            from .reference_verifier import compare
            path=Path(td)/"scene.glb";path.write_bytes(raw)
            good=Path(td)/"render-good"
            blender_pbr.render(g,j.blobs,good,blender=blender,width=192,height=192,samples=16,
                               reference=path,reference_root=Path(td))
            score=compare(good/"canonical.png",good/"reference.png")
            doc,blob=_chunks(raw);doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"]=[0,0,0,1]
            bad=Path(td)/"bad.glb";bad.write_bytes(pack(doc,blob))
            broken=Path(td)/"render-bad"
            blender_pbr.render(g,j.blobs,broken,blender=blender,width=192,height=192,samples=16,
                               reference=bad,reference_root=Path(td))
            negative_color=compare(good/"canonical.png",broken/"reference.png")
            render={"status":"PASS" if score["passed"] and not negative_color["passed"] else "FAIL",
                    "score":score,"black_material_control":negative_color}
        gates={"source_metadata_verified":True,"heldout_pixels":metric["pixels"]>=500,"heldout_median":metric["median_m"]<=.03,
               "heldout_p95":metric["p95_m"]<=.10,"wrong_pose_rejected":negative["median_m"]>.10,
               "closure_verified":history["verified"],"glb_binary_verified":glb["passed"],
               "render_if_requested":render["status"]!="FAIL"}
        return {"protocol":"forge.rgbd-study/1","source":s["source"],"archive_sha256":s["archive_sha256"],
                "selection_sha256":hashlib.sha256(Path(selection).read_bytes()).hexdigest(),
                "source_metadata_sha256":s["metadata_sha256"],"provenance":prov,
                "training":report,"heldout":metric,"wrong_pose_control":negative,"gates":gates,
                "journal_revision":rev,"journal_verified":history["verified"],
                "glb":{"bytes":len(raw),"sha256":glb["glb_sha256"],"passed":glb["passed"]},"render":render,
                "local_fusion_seconds":elapsed,"passed":all(gates.values()),
                "physical_timed_instant":"FAIL","realism":"FAIL","frontier_comparator":"UNMEASURED",
                "scope":"Real calibrated RGB-D depth consistency in a bounded ROI; not unseen geometry, "
                        "full scene, visual realism, or physical display proof."}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source",type=Path,required=True)
    p.add_argument("--selection",type=Path,default=SELECTION);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--blender",help="Optional Blender executable for full render comparison")
    a=p.parse_args();r=measure(a.source,a.selection,a.blender)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()

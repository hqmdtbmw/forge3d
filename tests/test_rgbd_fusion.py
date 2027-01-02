"""RGB-D fusion algorithm and persistence tests; synthetic fixtures only."""
import base64
import copy
import io
import json
from pathlib import Path
import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import rgbd_assets,rgbd_fusion,pbr_glb,pbr_glb_verify
from forge.dissection import DissectionJournal
from forge.dissection_assets import archive_graph
from forge.studio_mcp import Studio


def setup(tmp_path):
    root=tmp_path/"input";root.mkdir()
    rows=[]
    for i,dx in enumerate((0.,.05,-.05)):
        dep=root/(str(i)+"-depth.png");rgb=root/(str(i)+"-rgb.png")
        Image.fromarray(np.full((24,32),5000,dtype=np.uint16)).save(dep)
        yy,xx=np.indices((24,32))
        color=np.stack((xx*7,yy*9,np.full_like(xx,80)),axis=2).astype(np.uint8)
        Image.fromarray(color).save(rgb)
        pose=np.diag([1.,-1.,-1.,1.]);pose[0,3]=dx
        rows.append({"id":"f."+str(i),"depth":dep,"rgb":rgb,"intrinsics":[30.,30.,15.5,11.5],
                     "camera_to_world":pose.tolist(),"timestamps":{"depth":i,"rgb":i,"pose":i}})
    source={"name":"synthetic plane fixture","url":"local:test","license":"test","attribution":"test"}
    cfg={"bounds":[[-.35,-.25,-1.2],[.35,.25,-.8]],"voxel_m":.05,"truncation_m":.15,
         "min_weight":2,"depth_range_m":[.5,2.],"depth_units_per_m":5000.,"color_tolerance_m":.06,"max_time_delta_s":.025}
    return source,cfg,rows


def test_depth_fusion_is_replayable_and_source_closure_restores(tmp_path):
    source,cfg,rows=setup(tmp_path);j=DissectionJournal(tmp_path/"j")
    prov=rgbd_assets.write_manifest(source,cfg,rows,j.blobs)
    g,r=rgbd_fusion.reconstruct(prov,j.blobs);again,r2=rgbd_fusion.reconstruct(prov,j.blobs)
    assert g.source_hash==again.source_hash and r==r2
    assert r["vertices"]>20 and r["color"]["observed_vertices"]>0
    geom=next(n for n in g.nodes.values() if n.kind=="surface").spec()["params"]
    assert set(geom["streams"])=={"NORMAL","COLOR_0"}
    rev=j.create(g);assert j.verify_history(rev)["verified"]
    cat=j.asset_catalog(rev)
    assert prov["bundle_hash"] in cat["objects"]
    manifest=rgbd_assets.read_manifest(prov,j.blobs)
    assert set(rgbd_assets.references(manifest))<=set(cat["objects"])
    restored=j.restore_assets(rev,tmp_path/"restored")
    assert (restored/"objects"/(prov["bundle_hash"]+".json")).is_file()
    raw=pbr_glb.encode(g,j.blobs);assert pbr_glb_verify.verify(g,j.blobs,raw)["passed"]
    bad=copy.deepcopy(manifest["frames"][0]);pose=np.asarray(bad["camera_to_world"])
    pose[:3,3]+=pose[:3,2]*.4;bad["camera_to_world"]=pose.tolist()
    good=rgbd_fusion.heldout_depth(geom["vertices"],manifest["frames"][0],j.blobs,cfg["depth_range_m"])
    wrong=rgbd_fusion.heldout_depth(geom["vertices"],bad,j.blobs,cfg["depth_range_m"])
    assert good["median_m"]<.01 and wrong["median_m"]>.1


def test_manifest_rejects_bad_pose_time_and_budget(tmp_path):
    source,cfg,rows=setup(tmp_path);j=DissectionJournal(tmp_path/"j")
    prov=rgbd_assets.write_manifest(source,cfg,rows,j.blobs);m=rgbd_assets.read_manifest(prov,j.blobs)
    for kind in ("pose","time","size","scale","units"):
        bad=copy.deepcopy(m)
        if kind=="pose":bad["frames"][0]["camera_to_world"][0][0]=2
        elif kind=="time":bad["frames"][0]["timestamps"]["rgb"]=1
        elif kind=="size":bad["config"]["bounds"]=[[-1e20,0,0],[1e20,1,1]]
        elif kind=="scale":bad["config"]["voxel_m"]=0
        else:bad["config"]["depth_units_per_m"]=0
        with pytest.raises(ValueError):rgbd_assets.validate(bad)


def test_corrupt_pinned_source_cannot_be_archived(tmp_path):
    source,cfg,rows=setup(tmp_path);j=DissectionJournal(tmp_path/"j")
    prov=rgbd_assets.write_manifest(source,cfg,rows,j.blobs);g,_=rgbd_fusion.reconstruct(prov,j.blobs)
    m=rgbd_assets.read_manifest(prov,j.blobs);h=m["frames"][0]["depth"]["object"]
    j.blobs.path(h).write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="corrupt"):j.create(g)


def test_studio_rgbd_upload_and_reconstruction_verification(tmp_path):
    source,cfg,rows=setup(tmp_path)
    def b64(p):return base64.b64encode(p.read_bytes()).decode()
    frames=[dict(r,depth=b64(r["depth"]),rgb=b64(r["rgb"])) for r in rows]
    s=Studio(tmp_path/"studio");out=s.call("forge_studio_rgbd",{"source":source,"config":cfg,"frames":frames})
    target={"project":out["project"],"revision":out["revision"]}
    page=s.call("forge_studio_inspect",target)
    node=next(n["id"] for n in page["nodes"] if n["kind"]=="surface")
    check=s.call("forge_studio_rgbd_verify",dict(target,node=node))
    assert check["verified"] and check["original_reconstruction"]["vertices"]>20


def test_vertex_color_blender_import_matches_canonical(tmp_path):
    import shutil
    from forge import blender_pbr
    from forge.reference_verifier import compare
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    source,cfg,rows=setup(tmp_path);j=DissectionJournal(tmp_path/"j")
    prov=rgbd_assets.write_manifest(source,cfg,rows,j.blobs);g,_=rgbd_fusion.reconstruct(prov,j.blobs)
    root=tmp_path/"export";root.mkdir();path=root/"scene.glb";path.write_bytes(pbr_glb.encode(g,j.blobs))
    out=tmp_path/"render"
    blender_pbr.render(g,j.blobs,out,blender=blender,width=128,height=128,samples=16,reference=path,reference_root=root)
    score=compare(out/"canonical.png",out/"reference.png")
    assert score["passed"],json.dumps(score,indent=2)

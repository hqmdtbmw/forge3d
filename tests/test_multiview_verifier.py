"""Reference fitting is distinct from held-out and physical evidence."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

import pytest
pytest.importorskip("PIL.Image")
from PIL import Image

from forge import multiview_verifier as mv
from forge.kernel_transactions import camera_cut,commit
from forge.persistent_pbr import PersistentRenderer
from forge.scenegraph_edits import graph_document
from test_camera_pbr import world


def inputs(g,tmp):
    cam=g.scene_settings()["camera"];other=copy.deepcopy(cam);other["position"]=[.5,3.8,7.]
    files=[]
    for i,c in enumerate((cam,other)):
        path=tmp/f"ref-{i}.png";Image.new("RGB",(c["width"],c["height"]),(i*90,40,90)).save(path)
        files.append({"id":f"v{i}","role":"fit" if i==0 else "holdout","camera":c,
                      "reference_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"path":path})
    return files


def test_view_and_proposal_contracts(tmp_path):
    g,j=world(tmp_path);v=inputs(g,tmp_path)
    rows,limits=mv.prepare(g,v,None,2)
    assert len(rows)==2 and limits["min_iou"] is None
    for bad in ([v[0],v[0]],[v[0],dict(v[1],role="fit")],[v[0],dict(v[1],reference_sha256="0"*64)],
                [v[0],dict(v[1],camera=v[0]["camera"])]):
        with pytest.raises(ValueError):mv.prepare(g,bad,None,2)
    with pytest.raises(ValueError):mv.candidates_for(g,[{"source_hash":g.source_hash,"patches":[
        {"op":"set","node":g.world_ids()["camera"],"path":["params","fov_deg"],"value":50}]}])
    scores=[{"index":0,"scores":[{"passed":False,"metrics":{"linear_rmse":.1}}]},
            {"index":1,"scores":[{"passed":True,"metrics":{"linear_rmse":.2}}]}]
    assert mv.choose(scores)==1  # fit gate takes priority; holdouts are not selector inputs


def test_real_studio_multiview_and_portable_audit(tmp_path):
    if not shutil.which("blender"):pytest.skip("real Blender required")
    from forge.studio_mcp import Studio
    from forge.dissection_assets import archive_graph
    g,j=world(tmp_path);v=inputs(g,tmp_path)
    with PersistentRenderer() as renderer:
        for row in v:
            scene=g if row["camera"]==g.scene_settings()["camera"] else camera_cut(g,row["camera"]).graph
            dest=tmp_path/("render-"+row["id"])
            renderer.render(scene,j.blobs,dest,width=64,height=48,samples=2,camera_mode="canonical")
            raw=(dest/"canonical.png").read_bytes();row["path"].write_bytes(raw);row["reference_sha256"]=mv.sha(raw)
    mat=next(n.id for n in g.nodes.values() if n.kind=="pbr_material")
    old=g.nodes[mat].spec()["params"]["base_color"]
    altered=commit(g,[{"op":"set","node":mat,"path":["params","base_color"],"value":[0,1,0,1]}],
                   expected_source_hash=g.source_hash).graph
    proposal={"source_hash":altered.source_hash,"patches":[
        {"op":"set","node":mat,"path":["params","base_color"],"value":old}]}
    catalog=archive_graph(altered,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode() for h,n in catalog["objects"].items()}
    studio=Studio(tmp_path/"studio")
    try:
        project=studio.call("forge_studio_open",{"scene":graph_document(altered),"assets":assets})
        spec=[{k:r[k] for k in ("id","role","camera","reference_sha256")}|
              {"reference_png_base64":base64.b64encode(r["path"].read_bytes()).decode()} for r in v]
        result=studio.call("forge_studio_reference_views",{"project":project["project"],
            "revision":project["revision"],"views":spec,"proposals":[proposal],"samples":2,
            "limits":{"max_rmse":.001,"min_ssim":.999,"max_delta_e":.1}})
        assert result["selected"]==1 and result["passed"]
        assert result["physical_timed_instant"]==result["realism"]=="FAIL"
        p,sj=studio.project(project["project"])
        report=json.loads(sj.blobs.verify(result["report"]["object"],result["report"]["bytes"]).read_bytes())
        archive=sj.blobs.verify(result["bundle"]["object"],result["bundle"]["bytes"])
        assert len(report["fit"])==2 and len(report["holdout"])==1
        assert report["fit"][0]["views"][0]["score"]["passed"] is False
        assert mv.audit_archive(archive,expected_hash=report["report_hash"])["passed"]
        bad=tmp_path/"tamper.zip"
        with zipfile.ZipFile(archive) as src,zipfile.ZipFile(bad,"w") as dst:
            for entry in src.infolist():dst.writestr(entry,src.read(entry.filename))
            dst.writestr("../escape",b"x")
        with pytest.raises(ValueError,match="inventory"):mv.audit_archive(bad,expected_hash=report["report_hash"])
    finally:studio.close()

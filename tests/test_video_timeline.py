import copy
import json
import shutil
from fractions import Fraction

import pytest
pytest.importorskip("PIL.Image")  # Optional blender/video extra; video CI installs it.

from forge import video_timeline as video
from forge.kernel_transactions import replay
from forge.scenegraph import digest,canonical
from test_camera_pbr import world


def plan(graph,frames=3):
    camera=graph.scene_settings()["camera"];camera["position"]=[.5,3.8,7.]
    return {"protocol":video.PROTOCOL,"source_hash":graph.source_hash,"fps":[24,1],
            "start":[0,1],"frames":frames,"width":64,"height":48,"samples":2,
            "cuts":[{"frame":1,"camera":camera}] if frames>1 else []}


def test_rational_time_cut_and_replay(tmp_path):
    graph,_=world(tmp_path);p=plan(graph);p["fps"]=[24000,1001];p["start"]=[1,2]
    g,txn,t=video.frame_graph(graph,p,2)
    assert Fraction(*t)==Fraction(1,2)+Fraction(2*1001,24000)
    assert g.scene_settings()["camera"]==p["cuts"][0]["camera"]
    assert replay(graph,[txn]).source_hash==g.source_hash
    before,_,_=video.frame_graph(graph,p,0)
    assert before.scene_settings()["camera"]==graph.scene_settings()["camera"]
    assert g.nodes[next(k for k,n in graph.nodes.items() if n.kind=="surface")].spec()==next(
        n for n in graph.nodes.values() if n.kind=="surface").spec()


def test_invalid_plans_fail_before_render(tmp_path):
    graph,_=world(tmp_path);p=plan(graph)
    for patch in ({"fps":[48,2]},{"fps":[0,1]},{"frames":0},{"frames":241},
                  {"source_hash":"0"*64},{"width":48,"height":64},
                  {"cuts":[p["cuts"][0],p["cuts"][0]]}):
        with pytest.raises(ValueError):video.validate(graph,dict(p,**patch))
    with pytest.raises(ValueError):video.frame_graph(graph,p,3)
    with pytest.raises(ValueError):video.confined(tmp_path,"../escape")


def test_real_lossless_export_and_independent_tamper_detection(tmp_path):
    if not all(shutil.which(x) for x in ("blender","ffmpeg","ffprobe")):
        pytest.skip("Blender and FFmpeg required")
    graph,j=world(tmp_path);p=plan(graph);out=tmp_path/"export"
    report=video.export(graph,j.blobs,p,out)
    assert report["video_check"]["pixel_exact"] and report["video_check"]["frames"]==3
    assert report["physical_timed_instant"]==report["realism"]=="FAIL"
    assert video.verify_export(graph,j.blobs,out)["verified"]
    manifest=out/"timeline.json";original_manifest=manifest.read_bytes()
    receipt_path=out/"receipts"/"frame-000000.json";original_receipt=receipt_path.read_bytes()
    forged=json.loads(original_receipt);forged["worker"]["camera_projections"][0][0]+=.1
    receipt_path.write_bytes(canonical(forged));data=json.loads(original_manifest)
    data["frames"][0]["render_receipt_hash"]=digest(forged)
    data["manifest_hash"]=digest({k:v for k,v in data.items() if k!="manifest_hash"})
    manifest.write_bytes(canonical(data))
    with pytest.raises(ValueError,match="projection differs"):video.verify_export(graph,j.blobs,out)
    receipt_path.write_bytes(original_receipt);manifest.write_bytes(original_manifest)
    data=json.loads(original_manifest);data["frames"][1]["time"]=[9,1]
    data["manifest_hash"]=digest({k:v for k,v in data.items() if k!="manifest_hash"})
    manifest.write_bytes(canonical(data))
    with pytest.raises(ValueError,match="semantic replay"):video.verify_export(graph,j.blobs,out)


def test_missing_or_linked_frame_never_decodes_as_valid(tmp_path):
    root=tmp_path/"root";root.mkdir();outside=tmp_path/"outside";outside.write_bytes(b"x")
    (root/"frames").symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError,match="linked"):video.confined(root,"frames","outside")


@pytest.mark.parametrize("fps",[(1,1),(2,1),(24000,1001)])
def test_short_lossless_stream_uses_average_rate_and_checks_pts(tmp_path,fps):
    if not all(shutil.which(x) for x in ("ffmpeg","ffprobe")):
        pytest.skip("FFmpeg required")
    from PIL import Image
    frames=tmp_path/"frames";frames.mkdir()
    for i in range(2):
        Image.new("RGB",(64,48),(i*100,30,40)).save(frames/f"frame-{i:06d}.png")
    video.encode(frames,tmp_path/"video.mkv",Fraction(*fps),"ffmpeg")
    result=video.verify_video(tmp_path,{"fps":list(fps),"frames":2,"width":64,"height":48})
    assert result["pixel_exact"] and result["fps"]==str(Fraction(*fps))


def test_bundle_contains_editable_source_and_lossless_frames(tmp_path):
    if not all(shutil.which(x) for x in ("blender","ffmpeg","ffprobe")):
        pytest.skip("Blender and FFmpeg required")
    import zipfile
    graph,j=world(tmp_path);p=plan(graph,2);p["fps"]=[24000,1001]
    out=tmp_path/"export";video.export(graph,j.blobs,p,out)
    archive=tmp_path/"bundle.zip";check=video.bundle(graph,j.blobs,out,archive)
    assert check["verified"] and check["source_hash"]==graph.source_hash
    with zipfile.ZipFile(archive) as z:
        assert {"source/scene.json","source/catalog.json","video.mkv","timeline.json",
                "frames/frame-000000.png","receipts/frame-000001.json"}<=set(z.namelist())
        from forge.scenegraph import compile_graph
        assert compile_graph(z.read("source/scene.json").decode()).source_hash==graph.source_hash
    restored=tmp_path/"restored"
    result=video.restore_bundle(archive,restored)
    from forge.dissection import DissectionJournal
    journal=DissectionJournal(restored/"journal")
    assert journal.checkout(result["revision"]).source_hash==graph.source_hash
    assert video.verify_export(graph,journal.blobs,restored/"export")["verified"]
    attack=tmp_path/"attack.zip"
    with zipfile.ZipFile(archive) as src,zipfile.ZipFile(attack,"w") as dst:
        for entry in src.infolist():dst.writestr(entry,src.read(entry.filename))
        dst.writestr("../escape",b"bad")
    with pytest.raises(ValueError,match="inventory"):video.restore_bundle(attack,tmp_path/"unsafe")
    assert not (tmp_path/"unsafe").exists() and not (tmp_path/"escape").exists()


def test_studio_video_tool_publishes_verified_artifacts(tmp_path):
    if not all(shutil.which(x) for x in ("blender","ffmpeg","ffprobe")):
        pytest.skip("Blender and FFmpeg required")
    import base64
    from forge.dissection_assets import archive_graph
    from forge.scenegraph_edits import graph_document
    from forge.studio_mcp import Studio
    graph,j=world(tmp_path);cat=archive_graph(graph,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode()
            for h,n in cat["objects"].items()}
    studio=Studio(tmp_path/"studio")
    try:
        project=studio.call("forge_studio_open",{"scene":graph_document(graph),"assets":assets})
        p=plan(graph,2);timeline={k:v for k,v in p.items() if k not in ("protocol","source_hash")}
        result=studio.call("forge_studio_export_video",
            {"project":project["project"],"revision":project["revision"],"timeline":timeline})
        assert result["video_check"]["pixel_exact"] and result["verification"]["verified"]
        assert result["video"]["mime"]=="video/x-matroska" and result["bundle"]["mime"]=="application/zip"
        assert result["physical_timed_instant"]=="FAIL"
        assert studio.call("forge_studio_read",{"project":project["project"],
            "artifact":result["video"]["id"],"length":32})["base64"]
    finally:studio.close()


from test_character_pbr import character

def test_motion_changes_exported_frames_without_baking_parts(character,tmp_path):
    if not all(shutil.which(x) for x in ("blender","ffmpeg","ffprobe")):
        pytest.skip("Blender and FFmpeg required")
    from forge.scenegraph_edits import graph_document
    from forge.scenegraph import compile_graph
    from PIL import Image,ImageChops
    g,j=character;doc=graph_document(g)
    cam=next(n for n in doc["nodes"] if n["id"]=="camera")["params"]
    cam.update(position=[3.5,4.,7.],look_at=[2.3,3.3,4.])
    g=compile_graph(doc)
    p=plan(g);p["fps"]=[2,1];p["cuts"]=[];out=tmp_path/"animated"
    report=video.export(g,j.blobs,p,out)
    assert video.verify_export(g,j.blobs,out)["verified"]
    assert report["frames"][0]["world_hash"]!=report["frames"][1]["world_hash"]
    with Image.open(out/"frames/frame-000000.png") as a, Image.open(out/"frames/frame-000001.png") as b:
        assert ImageChops.difference(a.convert("RGB"),b.convert("RGB")).getbbox() is not None
    assert g.nodes["body"].inputs[0]!=g.nodes["shirt"].inputs[0]

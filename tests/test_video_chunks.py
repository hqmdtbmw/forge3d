from fractions import Fraction
import json
import shutil
import pytest
pytest.importorskip("PIL.Image")

from forge import video_chunks as chunks,video_timeline as video
from test_camera_pbr import world


def plan(g,frames=6):
    a=g.scene_settings()["camera"];a["position"][0]-=1
    b=dict(a,position=[4.,4.,7.])
    return {"protocol":chunks.PROTOCOL,"source_hash":g.source_hash,"fps":[24000,1001],
            "start":[0,1],"frames":frames,"chunk_frames":2,"width":64,"height":48,"samples":2,
            "cuts":[{"frame":1,"camera":a},{"frame":4,"camera":b}]}


def test_hour_timeline_is_indexed_without_rendering_or_allocating_frames(tmp_path):
    g,j=world(tmp_path);p=plan(g,108000);p["fps"]=[30,1];p["chunk_frames"]=240
    fps,start,count=chunks.validate(g,p)
    assert fps==30 and count==450
    last=chunks.subplan(g,p,count-1)
    assert Fraction(*last["start"])==Fraction(449*240,30) and last["frames"]==240
    assert last["cuts"][0]["frame"]==0 and last["cuts"][0]["camera"]==p["cuts"][1]["camera"]


def test_anchor_and_cut_order_rejected(tmp_path):
    g,j=world(tmp_path);p=plan(g);root=tmp_path/"work";m=chunks.create(g,p,root)
    with pytest.raises(ValueError,match="anchor"):chunks.open_workspace(g,root,"0"*64)
    with pytest.raises(ValueError):chunks.validate(g,dict(p,cuts=list(reversed(p["cuts"]))))
    raw=json.loads((root/"workspace.json").read_text());raw["plan"]["samples"]=3
    from forge.scenegraph import digest,canonical
    body={k:v for k,v in raw.items() if k!="hash"};raw["hash"]=digest(body)
    (root/"workspace.json").write_bytes(canonical(raw))
    with pytest.raises(ValueError,match="anchor"):chunks.open_workspace(g,root,m["hash"])


def test_real_chunks_resume_join_and_verify(tmp_path):
    if not all(shutil.which(x) for x in ("blender","ffmpeg","ffprobe")):
        pytest.skip("Blender and FFmpeg required")
    g,j=world(tmp_path);p=plan(g);root=tmp_path/"work";m=chunks.create(g,p,root);h=m["hash"]
    with pytest.raises((OSError,ValueError)):chunks.join(g,j.blobs,root,tmp_path/"early",expected_hash=h)
    for i in (2,0,1):
        r=chunks.render_chunk(g,j.blobs,root,i,expected_hash=h)
        assert r["status"]=="rendered" and r["verification"]["verified"]
    assert chunks.render_chunk(g,j.blobs,root,0,expected_hash=h)["status"]=="verified-reuse"
    out=tmp_path/"joined";r=chunks.join(g,j.blobs,root,out,expected_hash=h)
    assert r["verification"]["frames"]==6 and r["verification"]["pixel_exact"]
    assert (out/"video.mkv").is_file()
    assert chunks.verify_join(g,j.blobs,root,out,expected_hash=h)["verified"]
    # A valid but different chunk's timeline cannot be substituted under a
    # correctly hashed wrapper for the requested chunk.
    timeline=root/"chunks"/"chunk-00000001"/"export"/"timeline.json"
    original=timeline.read_bytes()
    timeline.write_bytes((root/"chunks"/"chunk-00000000"/"export"/"timeline.json").read_bytes())
    with pytest.raises(ValueError,match="expected subplan"):
        chunks.verify_chunk(g,j.blobs,root,1,expected_hash=h)
    timeline.write_bytes(original)
    path=root/"chunks"/"chunk-00000001"/"export"/"frames"/"frame-000000.png"
    path.write_bytes(b"bad")
    with pytest.raises(ValueError,match="frame hash"):chunks.verify_chunk(g,j.blobs,root,1,expected_hash=h)


def test_existing_lock_is_never_stolen(tmp_path):
    g,j=world(tmp_path);root=tmp_path/"work";m=chunks.create(g,plan(g),root)
    lock=root/"locks"/"chunk-00000000";lock.mkdir()
    with pytest.raises(FileExistsError):chunks.render_chunk(g,j.blobs,root,0,expected_hash=m["hash"])
    assert lock.is_dir()

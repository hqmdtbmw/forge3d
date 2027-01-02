"""Real Blender posed-import comparison; fixture is not realism proof."""
import os
import shutil
import pytest
pytest.importorskip("PIL.Image")
from test_character_pbr import character
from forge.character_render_verify import compare_pose
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document


def test_posed_render_and_wrong_time_control(character,tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    g,j=character;doc=graph_document(g)
    # Separate the two fixture surfaces to avoid coincident-face z fighting.
    cloth=next(x for x in doc["nodes"] if x["id"]=="cloth.geom")
    for p in cloth["params"]["vertices"]:p[2]+=.15
    g=compile_graph(doc)
    report=compare_pose(g,j.blobs,"character","motion",.5,tmp_path/"result",
                        blender=blender,width=128,height=128,samples=32)
    assert report["passed"],report
    assert not report["wrong_time_control"]["passed"]
    assert report["physical_timed_instant"]=="FAIL"
    assert (tmp_path/"result"/"character.glb").is_file()
    with pytest.raises(FileExistsError):
        compare_pose(g,j.blobs,"character","motion",.5,tmp_path/"result",blender=blender)


def test_invalid_pose_time_is_rejected_before_blender(character,tmp_path):
    g,j=character
    with pytest.raises(ValueError,match="time"):
        compare_pose(g,j.blobs,"character","motion",-1,tmp_path/"bad")
    with pytest.raises(ValueError,match="duration"):
        compare_pose(g,j.blobs,"character","motion",2,tmp_path/"bad")
    assert not (tmp_path/"bad").exists()


def test_studio_pose_tool_publishes_verified_artifacts(character,tmp_path):
    import base64
    from forge.dissection_assets import archive_graph
    from forge.scenegraph_edits import graph_document
    from forge.studio_mcp import Studio
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    g,j=character;doc=graph_document(g)
    cloth=next(x for x in doc["nodes"] if x["id"]=="cloth.geom")
    for p in cloth["params"]["vertices"]:p[2]+=.15
    g=compile_graph(doc);cat=archive_graph(g,(),j.blobs)
    assets={h:base64.b64encode(j.blobs.verify(h,n).read_bytes()).decode() for h,n in cat["objects"].items()}
    s=Studio(tmp_path/"studio",blender)
    project=s.call("forge_studio_open",{"scene":graph_document(g),"assets":assets})
    result=s.call("forge_studio_verify_pose",{"project":project["project"],"revision":project["revision"],
        "character":"character","motion":"motion","seconds":.5,
        "config":{"width":128,"height":128,"samples":32}})
    assert result["report"]["passed"] and set(result["artifacts"])=={
        "canonical.png","reference.png","wrong-time.png","character.glb"}
    chunk=s.call("forge_studio_read",{"project":project["project"],
                                     "artifact":result["artifacts"]["reference.png"]["id"]})
    assert chunk["base64"]

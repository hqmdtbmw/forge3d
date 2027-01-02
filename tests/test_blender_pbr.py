"""Static Blender lowering tests; synthetic fixtures are not visual proof."""
import json
import shutil
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import blender_pbr
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from test_mesh_streams import gltf


def test_plan_requires_typed_bound_streams_and_valid_view(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    graph,_=bind(path,root,j.blobs)
    with pytest.raises(ValueError):blender_pbr.stage(graph,j.blobs,tmp_path/"bad",view=(0,1,0))
    plan=blender_pbr.stage(graph,j.blobs,tmp_path/"stage",width=48,height=48,samples=2)
    assert plan["payload"]["source_hash"]==graph.source_hash
    assert plan["payload"]["textures"] and plan["payload"]["geometries"]


def test_real_blender_static_pbr_lowering(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    graph,_=bind(path,root,j.blobs)
    out=tmp_path/"render"
    r=blender_pbr.render(graph,j.blobs,out,blender=blender,width=48,height=48,samples=2,
                         reference=path,reference_root=root)
    assert r["worker"]["engine"]=="CYCLES_CPU" and r["physical_timed_instant"]=="FAIL"
    assert Image.open(out/"canonical.png").size==(48,48)
    assert Image.open(out/"reference.png").size==(48,48)
    assert r["reference_evidence"]["source"]["sha256"]

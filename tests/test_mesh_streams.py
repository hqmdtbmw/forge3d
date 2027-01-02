import json
import struct
import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import mesh_streams as streams
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.scenegraph_edits import graph_document
from forge.scenegraph import compile_graph
from forge.kernel_transactions import commit
from test_gltf_seed import source


def gltf(root):
    path,doc,raw=source(root,normal=True)
    # Add a normalized unsigned UV stream with an independent buffer view.
    raw+=bytes([0,0,255,0,0,255])
    (root/"mesh.bin").write_bytes(raw);doc["buffers"][0]["byteLength"]=len(raw)
    doc["bufferViews"].append({"buffer":0,"byteOffset":80,"byteLength":6})
    doc["accessors"].append({"bufferView":2,"componentType":5121,"normalized":True,
                             "count":3,"type":"VEC2"})
    doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]=3
    Image.new("RGBA",(2,2),(128,64,32,255)).save(root/"tex.png")
    doc["images"]=[{"uri":"tex.png"}];doc["textures"]=[{"source":0}]
    doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]={"index":0}
    path.write_text(json.dumps(doc))
    return path,doc


def test_streams_bind_interpolate_and_sample_pbr(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"j")
    graph,e=bind(path,root,j.blobs)
    geom=next(n for n in graph.nodes.values() if n.kind=="surface")
    inst=next(n for n in graph.nodes.values() if n.kind=="instance")
    assert set(geom.spec()["params"]["streams"])=={"NORMAL","TEXCOORD_0"}
    row=streams.interpolate(graph,geom.id,0,[.25,.5,.25],j.blobs)
    np.testing.assert_allclose(row["TEXCOORD_0"],[.5,.25])
    np.testing.assert_allclose(row["NORMAL"],[0,0,1])
    sample=streams.sample_surface(graph,inst.id,0,[.25,.5,.25],j.blobs)
    assert len(sample["channels"]["base_color_linear"])==3
    rev=j.create(graph);assert j.verify_history(rev)["verified"]
    restored=j.restore_assets(rev,tmp_path/"restore")
    other=DissectionJournal(tmp_path/"other")
    assert other.verify_history(other.create(graph,asset_roots=[restored]))["verified"]
    assert not e["render_verified"]


def test_streams_cannot_be_dropped_by_legacy_or_geometry_edits(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"j")
    graph,_=bind(path,root,j.blobs);geom=next(n for n in graph.nodes.values() if n.kind=="surface")
    from forge.graph_render import GraphScene
    from forge.blender_adapter import plan_scene
    from forge import mesh_pages
    with pytest.raises(ValueError,match="streams"):GraphScene(graph)
    with pytest.raises(ValueError,match="streams"):plan_scene(graph)
    with pytest.raises(ValueError,match="streams"):mesh_pages.create(geom.spec()["params"],j.blobs,closed=False)
    vertices=geom.spec()["params"]["vertices"];vertices[0][0]+=.1
    with pytest.raises(ValueError,match="rebind"):
        commit(graph,[{"op":"set","node":geom.id,"path":["params","vertices"],"value":vertices}],
               expected_source_hash=graph.source_hash)
    from forge.skin_kernel import auto_bind
    doc=graph_document(graph)
    inst=next(n for n in graph.nodes.values() if n.kind=="instance")
    doc["nodes"].append({"id":"rig","kind":"rig","inputs":[],"params":{"joints":[
        {"id":"root","parent":None,"translation":[0,0,0],"rotation":[0,0,0,1]}]}})
    def n(id,kind,params,inputs):
        doc["nodes"].append({"id":id,"kind":kind,"params":params,"inputs":inputs})
    n("body","body",{},[inst.id,"rig"]);n("character","character",{},["body"])
    n("camera","camera",{"position":[0,0,4],"look_at":[0,0,0],"up":[0,1,0],
                         "fov_deg":40,"width":64,"height":48},[])
    n("sky","environment",{"radiance":[1,1,1]},[])
    n("world","world",{"time_seconds":0},[doc["outputs"][0],"camera","sky","character"])
    doc["outputs"]=["world"];g=compile_graph(doc)
    skin=auto_bind(g,inst.id,"rig","skin")
    assert skin["kind"]=="skin" and set(skin["params"]["weights"])==set(
        g.nodes[inst.inputs[0]].spec()["params"]["vertex_ids"])


def test_missing_uv_binding_and_stale_frame_are_rejected(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"j")
    graph,_=bind(path,root,j.blobs);doc=graph_document(graph)
    geom=next(n for n in doc["nodes"] if n["kind"]=="surface")
    del geom["params"]["streams"]["TEXCOORD_0"]
    with pytest.raises(ValueError,match="UV stream"):compile_graph(doc)
    with pytest.raises(ValueError):streams.interpolate(graph,next(n.id for n in graph.nodes.values()
        if n.kind=="surface"),0,[.5,.5,.5],j.blobs)


def test_nonidentity_frame_is_not_silently_baked(tmp_path):
    root=tmp_path/"source";path,doc=gltf(root)
    doc["nodes"][0]["scale"]=[2,1,1];path.write_text(json.dumps(doc))
    j=DissectionJournal(tmp_path/"j")
    with pytest.raises(ValueError,match="frame-aware"):bind(path,root,j.blobs)


def test_source_texture_without_uv_is_rejected(tmp_path):
    root=tmp_path/"source";path,doc=gltf(root)
    del doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"]
    path.write_text(json.dumps(doc));j=DissectionJournal(tmp_path/"j")
    with pytest.raises(ValueError,match="missing UV"):bind(path,root,j.blobs)

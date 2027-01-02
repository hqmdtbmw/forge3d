import json
import pytest
Image=pytest.importorskip("PIL.Image")

from forge.gltf_pbr import bind
from forge.dissection import DissectionJournal
from forge.pbr_kernel import evaluate
from test_gltf_seed import source


def test_source_pbr_slots_bind_to_canonical_texture_nodes(tmp_path):
    root=tmp_path/"source";path,doc,_=source(root,normal=True)
    Image.new("RGBA",(2,2),(128,64,32,255)).save(root/"tex.png")
    doc["images"]=[{"uri":"tex.png"}];doc["textures"]=[{"source":0}]
    doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]={"index":0}
    doc["materials"][0]["pbrMetallicRoughness"]["metallicRoughnessTexture"]={"index":0}
    path.write_text(json.dumps(doc))
    j=DissectionJournal(tmp_path/"journal")
    graph,report=bind(path,root,j.blobs)
    mat=next(n for n in graph.nodes.values() if n.kind=="pbr_material")
    assert len(mat.inputs)==2 and mat.inputs[0]==mat.inputs[1]  # shared immutable image
    assert report["textures"]==1 and not report["full_fidelity_pass"]
    assert evaluate(graph,mat.id,{0:[.5,.5]},j.blobs)["roughness"]<.5
    rev=j.create(graph)
    assert j.verify_history(rev)["verified"]
    restored=j.restore_assets(rev,tmp_path/"restored")
    other=DissectionJournal(tmp_path/"other")
    assert other.create(graph,asset_roots=[restored])

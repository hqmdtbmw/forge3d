"""Image/mesh kernel regression; no production realism or physical proof."""
import copy
import json
from pathlib import Path
import shutil

import numpy as np
import pytest

Image=pytest.importorskip("PIL.Image")
from forge.image_seed import ingest, write_bundle, verify_bundle, project
from forge.mesh_solid import validate
from forge.crr import compile_recipe
from forge.dissection import DissectionJournal


def image(tmp_path,name="front",shape=(10,12)):
    a=np.zeros((*shape,4),np.uint8)
    y,x=np.indices(shape)
    mask=((x-(shape[1]-1)/2)/(shape[1]*.33))**2+((y-(shape[0]-1)/2)/(shape[0]*.35))**2<=1
    a[mask]=[150,80,40,255]
    path=tmp_path/(name+".png");Image.fromarray(a).save(path)
    return path


def test_seed_is_closed_crr2_and_source_replayable(tmp_path):
    front=image(tmp_path)
    graph,report=ingest({"front":{"image":front}},depth_cells=5)
    assert report["silhouette_pass"] and report["silhouette_iou"]["front"]==1
    assert report["physical_proof"] is False and report["realism_pass"] is False
    mesh=next(n for n in graph.nodes.values() if n.kind=="mesh")
    recipe=graph.as_crr(mesh.id)
    assert recipe["version"]==2
    solid=compile_recipe(json.dumps(recipe))
    hit=solid.hit((0,.05,1),(0,0,-1))
    assert hit is not None and hit.t>0
    with pytest.raises(ValueError):
        compile_recipe(json.dumps(dict(recipe,version=1)))
    bundle=tmp_path/"bundle"
    write_bundle({"front":{"image":front}},bundle,depth_cells=5)
    assert verify_bundle(bundle)["source_hash"]==graph.source_hash
    src=next((bundle/"sources").iterdir());src.write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="source hash"):
        verify_bundle(bundle)


def test_multiview_intersection_and_bad_calibration(tmp_path):
    front=image(tmp_path,"front",(8,10))
    side=image(tmp_path,"side",(8,6))
    top=image(tmp_path,"top",(6,10))
    graph,r=ingest({"front":{"image":front},"side":{"image":side},"top":{"image":top}})
    assert r["volume_shape_zyx"]==[6,8,10] and set(r["silhouette_iou"])=={"front","side","top"}
    with pytest.raises(ValueError,match="consistent depth"):
        ingest({"front":{"image":front},"side":{"image":side}},depth_cells=8)
    wrong=image(tmp_path,"wrong",(7,6))
    with pytest.raises(ValueError,match="side height"):
        ingest({"front":{"image":front},"side":{"image":wrong}})
    opaque=tmp_path/"opaque.png";Image.new("RGB",(10,8),"white").save(opaque)
    with pytest.raises(ValueError,match="no alpha"):
        ingest({"front":{"image":opaque}},depth_cells=4)


def test_mesh_wire_edits_persist_and_keep_topology(tmp_path):
    graph,_=ingest({"front":{"image":image(tmp_path)}},depth_cells=4)
    node=next(n for n in graph.nodes.values() if n.kind=="mesh")
    p=node.spec()["params"]
    idx=max(range(len(p["vertices"])),key=lambda i:p["vertices"][i][0])
    vid=p["vertex_ids"][idx];point=p["vertices"][idx].copy();point[0]+=.0001
    j=DissectionJournal(tmp_path/"journal");base=j.create(graph)
    view=j.pin_mesh(base,node.id,[vid])
    head=j.apply_mesh(base,view,[{"id":vid,"point":point}])
    q=j.checkout(head).nodes[node.id].spec()["params"]
    assert q["vertices"][idx]==point and q["triangles"]==p["triangles"]
    assert q["vertex_ids"]==p["vertex_ids"] and q["face_ids"]==p["face_ids"]
    assert j.checkout(base).source_hash==graph.source_hash and j.verify_history(head)["verified"]
    with pytest.raises(ValueError,match="stale"):
        j.apply_mesh(head,view,[{"id":vid,"point":point}])


def test_mesh_rejects_open_reversed_and_duplicate_topology(tmp_path):
    graph,_=ingest({"front":{"image":image(tmp_path)}},depth_cells=3)
    p=next(n for n in graph.nodes.values() if n.kind=="mesh").spec()["params"]
    bad=copy.deepcopy(p);bad["triangles"].pop();bad["face_ids"].pop()
    with pytest.raises(ValueError,match="closed"):
        validate(bad)
    bad=copy.deepcopy(p);bad["triangles"][0].reverse()
    with pytest.raises(ValueError,match="oriented"):
        validate(bad)
    bad=copy.deepcopy(p);bad["vertex_ids"][0]=bad["vertex_ids"][1]
    with pytest.raises(ValueError,match="identity"):
        validate(bad)


def test_seed_exports_to_real_blender_when_available(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("Blender not installed")
    from forge.blender_adapter import execute
    graph,_=ingest({"front":{"image":image(tmp_path)}},depth_cells=4)
    receipt=execute(graph,tmp_path/"export",blender=blender,width=48,height=48,
                    samples=2,artifacts=("glb",))
    assert receipt["structural_pass"] and receipt["glb_verification"]["geometry_probes"]["passed"]



def test_mesh_action_and_csg_preserve_identity(tmp_path):
    from forge.blender_adapter import apply_actions
    from forge.scenegraph_edits import graph_document
    graph,_=ingest({"front":{"image":image(tmp_path)}},depth_cells=4)
    node=next(n for n in graph.nodes.values() if n.kind=="mesh")
    p=node.spec()["params"];i=max(range(len(p["vertices"])),key=lambda i:p["vertices"][i][0])
    point=p["vertices"][i].copy();point[0]+=.0001
    action={"protocol":"forge.blender-edit/1","source_hash":graph.source_hash,
            "actions":[{"op":"mesh.move","id":node.id,
                        "params":{"vertices":[{"id":p["vertex_ids"][i],"point":point}]}}]}
    result=apply_actions(graph,action)
    q=result.graph.nodes[node.id].spec()["params"]
    assert q["vertices"][i]==point and q["provenance"]==p["provenance"]
    assert q["triangles"]==p["triangles"] and q["vertex_ids"]==p["vertex_ids"]
    doc=graph_document(graph)
    doc["nodes"].append({"id":"cut","kind":"box","params":{"center":[0,.05,0],"size":[.01,.02,.2]},"inputs":[]})
    doc["nodes"].append({"id":"cut.mesh","kind":"difference","params":{},"inputs":[node.id,"cut"]})
    inst=next(n for n in doc["nodes"] if n["kind"]=="instance")
    inst["inputs"][0]="cut.mesh"
    from forge.scenegraph import compile_graph
    csg=compile_graph(doc)
    recipe=csg.as_crr("cut.mesh")
    assert recipe["version"]==2
    solid=compile_recipe(json.dumps(recipe))
    assert solid.hit((.02,.05,1),(0,0,-1)) is not None


def test_invalid_mesh_move_does_not_publish(tmp_path):
    graph,_=ingest({"front":{"image":image(tmp_path)}},depth_cells=4)
    node=next(n for n in graph.nodes.values() if n.kind=="mesh")
    p=node.spec()["params"];j=DissectionJournal(tmp_path/"journal");base=j.create(graph)
    first,second=p["vertex_ids"][:2]
    view=j.pin_mesh(base,node.id,[first])
    with pytest.raises(ValueError,match="unselected"):
        j.apply_mesh(base,view,[{"id":second,"point":[0,0,0]}])
    with pytest.raises(ValueError,match="semantic mesh"):
        j.apply(base,[{"op":"set_parameter","node":node.id,"path":["vertices"],"value":p["vertices"]}])
    assert j.head()==base

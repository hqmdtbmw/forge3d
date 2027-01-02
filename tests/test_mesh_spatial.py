import math
import pytest

from forge import mesh_pages as mesh
from forge import mesh_spatial as spatial
from forge.mesh_spatial_verify import compare
from forge.dissection import DissectionJournal
from test_mesh_pages import tetra


def grid(n=8):
    v=[[float(x),float(y),.02*math.sin(x)*math.cos(y)] for y in range(n) for x in range(n)]
    f=[]
    for y in range(n-1):
        for x in range(n-1):
            a=y*n+x;f.extend([[a,a+1,a+n+1],[a,a+n+1,a+n]])
    return {"vertices":v,"triangles":f,"vertex_ids":["v"+str(i) for i in range(len(v))],
            "face_ids":["f"+str(i) for i in range(len(f))]}


def rays():
    return [{"origin":[x*.37-.2,y*.43-.2,2],"direction":[.001,-.002,-1]}
            for x in range(21) for y in range(19)]


def test_bvh_matches_independent_brute_and_reduces_candidates(tmp_path):
    b=DissectionJournal(tmp_path/"journal").blobs
    d=mesh.create(grid(),b,closed=False,page_size=16)
    index=spatial.build(d,b,leaf_size=4)
    assert spatial.verify_index(index,d,b)["verified"]
    report=compare(index,d,b,rays())
    assert report["passed"] and report["faces_tested"]<report["brute_face_tests"]/5
    assert report["max_distance_error_m"]<1e-7
    with pytest.raises(ValueError):spatial.Index(index,d,b).ray([0,0,0],[0,0,0])
    with pytest.raises(ValueError):spatial.Index(index,d,b).ray([0,0,0],[0,0,1],max_distance=-1)


def test_refit_replays_and_preserves_old_index(tmp_path):
    b=DissectionJournal(tmp_path/"journal").blobs;p=grid()
    d=mesh.create(p,b,closed=False,page_size=16)
    index=spatial.build(d,b,leaf_size=4)
    i=27;point=list(p["vertices"][i]);point[2]+=.15
    new=mesh.edit(d,[{"index":i,"id":p["vertex_ids"][i],"point":point}],b,persist=True)
    updated=spatial.refit(index,d,new,b)
    assert spatial.verify_refit(index,d,new,updated,b)["verified"]
    assert spatial.audit_index(updated,new,b)["verified"]
    assert compare(updated,new,b,rays())["passed"]
    assert compare(index,d,b,rays())["passed"]
    with pytest.raises(ValueError,match="stale"):spatial.Index(index,new,b)
    with pytest.raises(ValueError):spatial.verify_refit(index,d,new,index,b)


def test_closed_mesh_ties_and_nonunit_directions(tmp_path):
    b=DissectionJournal(tmp_path/"journal").blobs
    d=mesh.create(tetra(),b,page_size=2)
    index=spatial.build(d,b,leaf_size=1)
    result=compare(index,d,b,[{"origin":[.2,.2,-2],"direction":[0,0,5]},
                               {"origin":[2,2,2],"direction":[1,0,0]},
                               {"origin":[0,0,-1],"direction":[0,0,1]}])
    assert result["passed"]


def test_forged_bounds_or_paths_are_not_a_verified_index(tmp_path):
    b=DissectionJournal(tmp_path/"journal").blobs
    d=mesh.create(grid(4),b,closed=False,page_size=8)
    idx=spatial.build(d,b,leaf_size=2)
    store=spatial.JsonStore(b,True)
    manifest=spatial._manifest(idx,store)
    root=spatial._node(store,manifest["root"])
    root["bounds"]=[[100,100,100],[101,101,101]]
    forged=dict(idx,manifest=store.put(dict(manifest,root=store.put(root))))
    with pytest.raises(ValueError,match="bounds"):spatial.audit_index(forged,d,b)
    with pytest.raises(ValueError,match="rebuild"):spatial.verify_index(forged,d,b)


def test_semantic_pick_to_persistent_wire_edit(tmp_path):
    from forge.mesh_spatial_wire import pick_wire
    from forge.closure_delta import verify_step
    from test_mesh_pages import graph
    j=DissectionJournal(tmp_path/"journal")
    desc=mesh.create(tetra(),j.blobs,page_size=2)
    base=j.create(graph(desc));checkpoint=j.index_closure(base)["checkpoint"]
    idx=spatial.build(desc,j.blobs,leaf_size=1)
    picked=pick_wire(j,base,"shape",idx,[.2,.2,-2],[0,0,1])
    assert picked["hit"]["face_id"]=="f0" and picked["space"]=="mesh-local-metres"
    view=j.read_paged_mesh(picked["wire"])
    assert {v["id"] for v in view["vertices"]}=={"v0","v1","v2"}
    head=j.apply_paged_mesh(base,picked["wire"],[{"index":1,"id":"v1","point":[1.1,0,0]}])
    assert verify_step(j,base,head,trusted_checkpoint=checkpoint)["verified"]
    with pytest.raises(ValueError,match="stale"):j.apply_paged_mesh(head,picked["wire"],[
        {"index":1,"id":"v1","point":[1.2,0,0]}])
    assert pick_wire(j,base,"shape",idx,[9,9,9],[0,0,1])["wire"] is None

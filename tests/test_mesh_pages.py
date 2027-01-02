"""Persistent mesh dissection: structural tests, not visual proof."""
import copy
import json
import pytest

from forge import mesh_pages as mp
from forge.dissection import DissectionJournal
from forge.closure_delta import audit_checkpoint, verify_step
from forge.scenegraph import compile_graph


def tetra():
    return {"vertices":[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],
            "triangles":[[0,2,1],[0,1,3],[0,3,2],[1,2,3]],
            "vertex_ids":["v0","v1","v2","v3"],"face_ids":["f0","f1","f2","f3"]}


def graph(desc):
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    return compile_graph({"version":1,"nodes":[n("shape","paged_mesh",{"descriptor":desc}),
        n("mat","material",{"albedo":[.5,.5,.5]}),
        n("inst","instance",{"translation":[0,0,0]},["shape","mat"])],"outputs":["inst"]})


def setup(tmp_path):
    j=DissectionJournal(tmp_path/"journal")
    d=mp.create(tetra(),j.blobs,page_size=2)
    g=graph(d);base=j.create(g);j.index_closure(base)
    return j,d,g,base


def test_paged_mesh_roundtrip_wire_edit_and_history(tmp_path):
    j,d,g,base=setup(tmp_path)
    assert mp.audit(d,j.blobs)==tetra()
    projection=mp.project_graph(g,j.blobs)
    assert projection.nodes["shape"].kind=="mesh"
    with pytest.raises(ValueError,match="materialization"):g.bounds("shape")
    with pytest.raises(ValueError,match="materialization"):g.as_crr("shape")
    wire=j.pin_paged_mesh(base,"shape",[1])
    view=j.read_paged_mesh(wire)
    assert view["vertices"][0]["id"]=="v1" and len(view["faces"])==3
    changes=[{"index":1,"id":"v1","point":[1.1,0,0]}]
    head=j.apply_paged_mesh(base,wire,changes)
    after=j.checkout(head);nd=after.nodes["shape"].spec()["params"]["descriptor"]
    result=mp.audit(nd,j.blobs)
    assert result["vertices"][1]==[1.1,0,0] and result["triangles"]==tetra()["triangles"]
    assert mp.audit(d,j.blobs)==tetra()
    cat=j.objects.get(j.revision(head)["assets"])
    assert cat["t"]=="asset-closure/2" and cat["transition"]["changed_pages"]==[0]
    assert verify_step(j,base,head)["verified"]
    assert j.verify_history(head)["revisions"]==2
    restored=j.restore_assets(head,tmp_path/"restore")
    j2=DissectionJournal(tmp_path/"second")
    cloned=j2.create(after,asset_roots=[restored])
    assert mp.audit(j2.checkout(cloned).nodes["shape"].spec()["params"]["descriptor"],j2.blobs)==result
    assert mp.verify_commit(g,after,"shape",changes,j.blobs)["verified"]


def test_reject_stale_escape_flip_forgery_and_corrupt_changed_page(tmp_path):
    j,d,g,base=setup(tmp_path);wire=j.pin_paged_mesh(base,"shape",[1])
    for bad in ([{"index":2,"id":"v2","point":[0,1.1,0]}],
                [{"index":1,"id":"wrong","point":[1.1,0,0]}],
                [{"index":1,"id":"v1","point":[0,0,0]}]):
        with pytest.raises(ValueError):j.apply_paged_mesh(base,wire,bad)
    head=j.apply_paged_mesh(base,wire,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    with pytest.raises(ValueError,match="stale"):j.apply_paged_mesh(head,wire,[{"index":1,"id":"v1","point":[1.2,0,0]}])
    nd=j.checkout(head).nodes["shape"].spec()["params"]["descriptor"]
    reader=mp.Reader(nd,j.blobs);ref=reader.v.get(reader.m["vertex_root"],0)
    j.blobs.path(ref["object"]).write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="corrupt"):verify_step(j,base,head)


def test_delta_rejects_topology_changes_and_full_audit_detects_untouched_corruption(tmp_path):
    j,d,g,base=setup(tmp_path)
    store=mp.JsonStore(j.blobs,True);m=mp._manifest(d,store)
    forged=dict(d,manifest=store.put(dict(m,face_root=m["origin_vertex_root"])))
    with pytest.raises(ValueError):mp.delta(d,forged,j.blobs)
    reader=mp.Reader(d,j.blobs);unrelated=reader.v.get(m["vertex_root"],1)
    j.blobs.path(unrelated["object"]).write_bytes(b"corrupt")
    # The chosen vertex shares some faces with the unrelated page, so this
    # corruption must be detected during the local incident-face check.
    with pytest.raises(ValueError,match="corrupt"):mp.edit(d,[{"index":1,"id":"v1","point":[1.1,0,0]}],j.blobs)


def test_closed_inversion_cannot_pass_local_face_checks(tmp_path):
    j,d,g,base=setup(tmp_path)
    # Negation preserves each face normal but reverses the enclosed volume.
    changes=[{"index":i,"id":"v"+str(i),"point":[-x for x in p]}
             for i,p in enumerate(tetra()["vertices"]) if i]
    with pytest.raises(ValueError,match="volume"):mp.edit(d,changes,j.blobs)


def test_untouched_corruption_is_only_found_by_full_audit(tmp_path):
    p={"vertices":[[0,0,0],[1,0,0],[0,1,0],[3,0,0],[4,0,0],[3,1,0]],
       "triangles":[[0,1,2],[3,4,5]],"vertex_ids":["v"+str(i) for i in range(6)],
       "face_ids":["f0","f1"]}
    j=DissectionJournal(tmp_path/"journal")
    d=mp.create(p,j.blobs,closed=False,page_size=3)
    base=j.create(graph(d));j.index_closure(base)
    r=mp.Reader(d,j.blobs);unrelated=r.v.get(r.m["vertex_root"],1)
    j.blobs.path(unrelated["object"]).write_bytes(b"broken")
    wire=j.pin_paged_mesh(base,"shape",[0])
    head=j.apply_paged_mesh(base,wire,[{"index":0,"id":"v0","point":[0,0,.01]}])
    assert verify_step(j,base,head)["verified"]
    with pytest.raises(ValueError,match="corrupt"):j.verify_history(head)


def test_trusted_checkpoint_skips_full_catalog_metadata(tmp_path,monkeypatch):
    j=DissectionJournal(tmp_path/"journal")
    d=mp.create(tetra(),j.blobs,page_size=2);base=j.create(graph(d))
    checkpoint=j.index_closure(base)["checkpoint"]
    assert audit_checkpoint(j,base,checkpoint)["verified"]
    catalog_hash=j.revision(base)["assets"]
    original=j.objects.get
    def guarded(h):
        if h==catalog_hash:raise AssertionError("full catalog was scanned")
        return original(h)
    monkeypatch.setattr(j.objects,"get",guarded)
    wire=j.pin_paged_mesh(base,"shape",[1])
    head=j.apply_paged_mesh(base,wire,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    assert verify_step(j,base,head,trusted_checkpoint=checkpoint)["verified"]
    with pytest.raises(ValueError,match="checkpoint mismatch"):
        verify_step(j,base,head,trusted_checkpoint="0"*64)

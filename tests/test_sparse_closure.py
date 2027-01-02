"""Selective authenticated transition checks, not a full-history proof."""
import copy
import pytest

from forge.sparse_closure import verify_sparse_step, ReadThroughOverlay
from forge.dissection import Radix
from forge.closure_delta import verify_step
from forge.scenegraph import digest
from test_incremental_closure import fixture
from test_mesh_pages import setup


@pytest.mark.parametrize("kind",["grid","instances","mesh"])
def test_sparse_matches_full_without_checkout_or_catalog_scan(tmp_path,monkeypatch,kind):
    if kind=="mesh":
        j,_,_,parent=setup(tmp_path)
        checkpoint=(j.root/"closure-checkpoints"/parent).read_text().strip()
        wire=j.pin_paged_mesh(parent,"shape",[1])
        child=j.apply_paged_mesh(parent,wire,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    else:
        j,base,_,_=fixture(tmp_path)
        parent=j.page_array(base,"terrain","height",[3,4])
        parent=j.page_array(parent,"trees","trees",[16,7])
        checkpoint=j.index_closure(parent)["checkpoint"]
        if kind=="grid":
            wire=j.pin_grid(parent,"terrain",[0,0,2,2])
            child=j.apply_grid(parent,wire,[{"row":0,"col":0,"value":5}])
        else:
            wire=j.pin_instances(parent,"trees","trees",[15,3])
            child=j.apply_instances(parent,wire,[{"row":16,"scale":42.25}])
    full=verify_step(j,parent,child,trusted_checkpoint=checkpoint)
    assert full["verified"]
    catalog=j.revision(parent)["assets"]
    original=j.objects.get
    def guard(h):
        if h==catalog:raise AssertionError("full parent catalog read")
        return original(h)
    monkeypatch.setattr(j.objects,"get",guard)
    monkeypatch.setattr(j.objects,"put",lambda *a,**k:pytest.fail("verifier wrote journal"))
    monkeypatch.setattr(j,"checkout",lambda *a,**k:pytest.fail("full scene checkout"))
    monkeypatch.setattr(j,"specs",lambda *a,**k:pytest.fail("full scene scan"))
    result=verify_sparse_step(j,parent,child,trusted_checkpoint=checkpoint)
    assert result["verified"] and result["changed_pages"]==full["changed_pages"]
    assert result["new_bytes"]==full["new_bytes"]
    assert result["legacy_flat_source_hash"]=="LINKED_NOT_REBUILT"
    assert result["published_objects_checked"]>0


def test_sparse_rejects_forged_tree_context_receipt_and_closure(tmp_path):
    j,_,_,parent=setup(tmp_path)
    checkpoint=(j.root/"closure-checkpoints"/parent).read_text().strip()
    wire=j.pin_paged_mesh(parent,"shape",[1])
    child=j.apply_paged_mesh(parent,wire,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    revision=j.revision(child)
    with pytest.raises(ValueError,match="checkpoint"):
        verify_sparse_step(j,parent,child,trusted_checkpoint="0"*64)
    overlay=ReadThroughOverlay(j.objects)
    assert overlay.put({"a":1})==digest({"a":1})
    assert not j.objects.path(digest({"a":1})).exists()
    other=j.objects.put({"t":"spec/1","v":{"id":"alien","kind":"material",
                      "params":{"albedo":[1,0,0]},"inputs":[]}})
    tree=j.index.change(revision["tree"],"alien",other)
    receipt=j._receipt(child);receipt["patches"][0]["value"]["manifest"]["bytes"]+=1
    receipt["receipt_hash"]=digest({k:v for k,v in receipt.items() if k!="receipt_hash"})
    receipt_hash=j.objects.put({"t":"receipt/1","v":receipt})
    cat=j.objects.get(revision["assets"]);cat["added"]=[]
    cases=[dict(revision,tree=tree),dict(revision,outputs=["shape"]),
           dict(revision,receipt=receipt_hash),dict(revision,assets=j.objects.put(cat)),
           dict(revision,view=None)]
    for forged in cases:
        with pytest.raises(ValueError):
            verify_sparse_step(j,parent,j.objects.put(forged),trusted_checkpoint=checkpoint)


def test_sparse_chain_and_corrupted_changed_page(tmp_path):
    j,_,_,parent=setup(tmp_path)
    checkpoint=(j.root/"closure-checkpoints"/parent).read_text().strip()
    v=j.pin_paged_mesh(parent,"shape",[1])
    child=j.apply_paged_mesh(parent,v,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    v=j.pin_paged_mesh(child,"shape",[1])
    grandchild=j.apply_paged_mesh(child,v,[{"index":1,"id":"v1","point":[1.2,0,0]}])
    assert verify_sparse_step(j,parent,child,trusted_checkpoint=checkpoint)["verified"]
    assert verify_sparse_step(j,child,grandchild,trusted_checkpoint=checkpoint)["verified"]
    from forge.mesh_pages import Reader
    desc=j.spec(grandchild,"shape")["params"]["descriptor"]
    reader=Reader(desc,j.blobs);ref=reader.v.get(reader.m["vertex_root"],0)
    j.blobs.path(ref["object"]).write_bytes(b"broken")
    with pytest.raises(ValueError):
        verify_sparse_step(j,child,grandchild,trusted_checkpoint=checkpoint)


def test_sparse_rejects_missing_published_index_path(tmp_path):
    j,_,_,parent=setup(tmp_path)
    checkpoint=(j.root/"closure-checkpoints"/parent).read_text().strip()
    v=j.pin_paged_mesh(parent,"shape",[1])
    child=j.apply_paged_mesh(parent,v,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    cat=j.objects.get(j.revision(child)["assets"])
    j.objects.path(cat["index"]).unlink()
    with pytest.raises(ValueError,match="missing"):
        verify_sparse_step(j,parent,child,trusted_checkpoint=checkpoint)

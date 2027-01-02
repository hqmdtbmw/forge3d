"""Nonvisual tests of persistent arrays and independently replayed closure."""
import copy
import hashlib
from pathlib import Path

import numpy as np
import pytest

from forge.dissection import DissectionJournal
from forge.merkle_arrays import ArrayPages, JsonStore, Vector
from forge.scenegraph import compile_graph


def fixture(tmp_path, shape=(37,41), instances=1200, dtype="<f4"):
    root=tmp_path/"source"
    (root/"objects").mkdir(parents=True)
    def save(a):
        path=root/"temp.npy"
        np.save(path,a,allow_pickle=False)
        raw=path.read_bytes()
        sha=hashlib.sha256(raw).hexdigest()
        path.rename(root/"objects"/(sha+".npy"))
        return {"object":sha,"bytes":len(raw),"dtype":a.dtype.str,"shape":list(a.shape)}
    height=np.arange(np.prod(shape),dtype=np.float32).reshape(shape)/8
    rows=np.arange(instances*7,dtype=np.float32).reshape(instances,7)
    rows[:,4]+=1
    height=height.astype(dtype);rows=rows.astype(dtype)
    hd,rd=save(height),save(rows)
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    doc={"version":1,"nodes":[
        n("terrain","layer",{"type":"heightfield","payload":{"height":hd,"original_height":hd},
                             "attributes":{"width_m":90,"height_m":70}}),
        n("trees","layer",{"type":"vegetation-instances","payload":{"trees":rd},"attributes":{}}),
        n("layers","layer_set",{"format":"forge.world-graph/1"},["terrain","trees"]),
        n("camera","camera",{"position":[1,2,3],"look_at":[0,0,0],"up":[0,1,0],
                            "fov_deg":40,"width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":0},["layers","camera","sky"])],"outputs":["world"]}
    j=DissectionJournal(tmp_path/"journal")
    base=j.create(compile_graph(doc),asset_roots=[root])
    return j,base,height,rows


def desc(j,rev,node,field):
    return j.checkout(rev).nodes[node].spec()["params"]["payload"][field]


def test_hierarchical_height_and_instances_replay(tmp_path):
    j,base,height,rows=fixture(tmp_path)
    h=j.page_array(base,"terrain","height",[3,4])
    p=j.page_array(h,"trees","trees",[16,7])
    checkpoint=j.index_closure(p)
    assert checkpoint["audited_objects"]>0
    hd=desc(j,p,"terrain","height")
    rd=desc(j,p,"trees","trees")
    np.testing.assert_array_equal(ArrayPages(hd,j.blobs).materialize(),height)
    np.testing.assert_array_equal(ArrayPages(rd,j.blobs).materialize(),rows)
    v=j.pin_grid(p,"terrain",[2,3,3,3])
    edited=j.apply_grid(p,v,[{"row":3,"col":4,"value":-3.5}])
    cat=j.objects.get(j.revision(edited)["assets"])
    assert cat["t"]=="asset-closure/2" and cat["transition"]["changed_pages"]==[12]
    iw=j.pin_instances(edited,"trees","trees",[15,3])
    final=j.apply_instances(edited,iw,[{"row":16,"scale":42.25}])
    cat2=j.objects.get(j.revision(final)["assets"])
    assert cat2["t"]=="asset-closure/2" and cat2["parent_revision"]==edited
    assert cat2["transition"]["changed_pages"]==[1]
    actual=ArrayPages(desc(j,final,"trees","trees"),j.blobs).materialize()
    expected=rows.copy();expected[16,4]=42.25
    np.testing.assert_array_equal(actual,expected)
    expected_h=height.copy();expected_h[3,4]=-3.5
    np.testing.assert_array_equal(ArrayPages(desc(j,final,"terrain","height"),j.blobs).materialize(),expected_h)
    assert desc(j,final,"terrain","original_height")==desc(j,base,"terrain","original_height")
    assert j.verify_history(final)["revisions"]==5
    restored=j.restore_assets(final,tmp_path/"restored")
    final_rd=desc(j,final,"trees","trees")
    assert (restored/"objects"/(final_rd["object"]+".json")).exists()
    assert (restored/"objects"/(rd["object"]+".json")).exists() is False
    with pytest.raises(ValueError,match="stale"):
        j.apply_instances(final,iw,[{"row":16,"scale":2}])


def test_no_full_scan_fast_path_and_full_audit_detects_unrelated_corruption(tmp_path):
    j,base,height,_=fixture(tmp_path,shape=(65,65))
    p=j.page_array(base,"terrain","height",[4,4])
    j.index_closure(p)
    hd=desc(j,p,"terrain","height")
    a=ArrayPages(hd,j.blobs)
    unrelated=a.vector.get(a.obj["root"],a.nr*a.nc-1)
    # Fast edits do not assert physical integrity of untouched objects.
    j.blobs.path(unrelated["object"]).write_bytes(b"corrupt")
    v=j.pin_grid(p,"terrain",[0,0,2,2])
    head=j.apply_grid(p,v,[{"row":0,"col":0,"value":3}])
    assert j.objects.get(j.revision(head)["assets"])["t"]=="asset-closure/2"
    with pytest.raises(ValueError,match="corrupt archived asset"):
        j.verify_history(head)


def test_forged_closure_and_checkpoint_are_rejected(tmp_path):
    j,base,_,_=fixture(tmp_path)
    p=j.page_array(base,"terrain","height",[3,4])
    j.index_closure(p)
    v=j.pin_grid(p,"terrain",[0,0,2,2])
    head=j.apply_grid(p,v,[{"row":0,"col":0,"value":5}])
    rev=j.revision(head)
    cat=j.objects.get(rev["assets"])
    for mutate in ("added","index","checkpoint","transition","parent"):
        bad=copy.deepcopy(cat)
        if mutate=="added": bad["added"]=[]
        elif mutate=="index": bad["index"]="0"*64
        elif mutate=="checkpoint":
            cp=j.objects.get(bad["checkpoint"]);cp["index"]="0"*64
            bad["checkpoint"]=j.objects.put(cp)
        elif mutate=="transition": bad["transition"]["changed_pages"]=[999]
        else: bad["parent_revision"]=base
        fake=dict(rev,assets=j.objects.put(bad))
        with pytest.raises((ValueError,KeyError)):
            j.verify_history(j.objects.put(fake))


def test_instance_wire_rejects_invalid_and_preserves_non_scale_columns(tmp_path):
    j,base,_,rows=fixture(tmp_path)
    p=j.page_array(base,"trees","trees",[32,7])
    j.index_closure(p)
    v=j.pin_instances(p,"trees","trees",[30,4])
    for changes in ([],[{"row":29,"scale":2}],[{"row":30,"scale":float("nan")}],
                    [{"row":30,"scale":0}],[{"row":30,"scale":1},{"row":30,"scale":2}]):
        with pytest.raises(ValueError):j.apply_instances(p,v,changes)
    head=j.apply_instances(p,v,[{"row":31,"scale":4},{"row":32,"scale":5}])
    actual=ArrayPages(desc(j,head,"trees","trees"),j.blobs).materialize()
    expected=rows.copy();expected[31,4]=4;expected[32,4]=5
    np.testing.assert_array_equal(actual,expected)
    assert j.read_instances(v)["rows"][0]["id"].endswith("/30")
    assert j.verify_history(head)["verified"]


def test_checkpoint_binding_and_unsupported_edits_fall_back(tmp_path):
    j,base,_,_=fixture(tmp_path)
    p=j.page_array(base,"terrain","height",[3,4])
    cp=j.index_closure(p)
    assert j.index_closure(p)==cp
    other=j.apply(p,[{"op":"set_parameter","node":"camera","path":["fov_deg"],"value":45}])
    assert j.objects.get(j.revision(other)["assets"])["t"]=="asset-closure/1"
    assert j.verify_history(other)["verified"]
    # A checkpoint for another revision cannot be used to authenticate this one.
    pointer=j.root/"closure-checkpoints"/other
    pointer.write_text(cp["checkpoint"]+"\n")
    v=j.pin_grid(other,"terrain",[0,0,2,2])
    with pytest.raises(ValueError,match="checkpoint binding"):
        j.apply_grid(other,v,[{"row":0,"col":0,"value":9}])
    assert j.head()==other


def test_vector_boundaries_and_structural_sharing(tmp_path):
    j,_,_,_=fixture(tmp_path)
    s=JsonStore(j.blobs,True)
    entries=[s.put({"v":i}) for i in range(1057)]
    v=Vector(s,len(entries));root=v.build(entries)
    replacement=s.put({"v":-1})
    new=v.replace(root,{32:replacement,1056:replacement})
    assert v.get(root,32)==entries[32] and v.get(new,32)==replacement
    assert [i for i,_,_ in v.diff(root,new)]==[32,1056]
    assert len(list(v.changed_nodes(root,new)))<=2*(v.level+1)
    assert len(list(v.nodes(root)))>len(list(v.changed_nodes(root,new)))
    assert v.replace(new,{32:entries[32],1056:entries[1056]})==root


def test_independent_step_requires_trusted_parent_and_checks_receipt(tmp_path):
    from forge.closure_delta import verify_step
    j,base,_,_=fixture(tmp_path)
    p=j.page_array(base,"terrain","height",[3,4])
    j.index_closure(p)
    view=j.pin_grid(p,"terrain",[0,0,2,2])
    head=j.apply_grid(p,view,[{"row":0,"col":0,"value":7}])
    assert verify_step(j,p,head)["changed_pages"]==[0]
    with pytest.raises(ValueError,match="trusted parent"):
        verify_step(j,base,head)
    r=j.revision(head)
    c=j.objects.get(r["assets"]);c["added"]=[]
    forged=j.objects.put(dict(r,assets=j.objects.put(c)))
    with pytest.raises(ValueError,match="independently verified"):
        verify_step(j,p,forged)


def test_step_detects_corrupt_changed_page(tmp_path):
    from forge.closure_delta import verify_step
    j,base,_,_=fixture(tmp_path)
    p=j.page_array(base,"terrain","height",[3,4])
    j.index_closure(p)
    v=j.pin_grid(p,"terrain",[0,0,2,2])
    h=j.apply_grid(p,v,[{"row":0,"col":0,"value":987.25}])
    a=ArrayPages(desc(j,h,"terrain","height"),j.blobs)
    page=a.vector.get(a.obj["root"],0)
    j.blobs.path(page["object"]).write_bytes(b"corrupted changed page")
    with pytest.raises(ValueError,match="corrupt archived asset"):
        verify_step(j,p,h)


def test_step_chain_preserves_old_revision_and_reuses_reverted_objects(tmp_path):
    from forge.closure_delta import verify_step
    j,base,height,_=fixture(tmp_path)
    p=j.page_array(base,"terrain","height",[3,4])
    j.index_closure(p)
    v=j.pin_grid(p,"terrain",[0,0,2,2])
    h=j.apply_grid(p,v,[{"row":0,"col":0,"value":987.25}])
    w=j.pin_grid(h,"terrain",[0,0,2,2])
    back=j.apply_grid(h,w,[{"row":0,"col":0,"value":float(height[0,0])}])
    assert desc(j,p,"terrain","height")==desc(j,back,"terrain","height")
    assert verify_step(j,h,back)["new_objects"]==0
    assert j.verify_history(back)["verified"]


@pytest.mark.parametrize("dtype",["<f4",">f4","<f8",">f8"])
def test_paged_storage_preserves_dtype_and_exact_other_columns(tmp_path,dtype):
    j,base,_,rows=fixture(tmp_path,instances=33,dtype=dtype)
    p=j.page_array(base,"trees","trees",[8,7])
    j.index_closure(p)
    v=j.pin_instances(p,"trees","trees",[7,3])
    h=j.apply_instances(p,v,[{"row":8,"scale":2.5}])
    actual=ArrayPages(desc(j,h,"trees","trees"),j.blobs).materialize()
    expected=rows.copy();expected[8,4]=2.5
    assert actual.dtype.str==rows.dtype.str and actual.tobytes()==expected.tobytes()
    assert j.verify_history(h)["verified"]

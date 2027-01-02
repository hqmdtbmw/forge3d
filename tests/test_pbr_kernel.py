import hashlib
import io
import math

import numpy as np
import pytest
Image=pytest.importorskip("PIL.Image")

from forge import pbr_kernel as pbr
from forge.dissection import DissectionJournal
from forge.merkle_arrays import put_bytes
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from forge.kernel_transactions import commit


def image(j,rgba,size=(1,1)):
    b=io.BytesIO();Image.new("RGBA",size,rgba).save(b,format="PNG")
    return dict(put_bytes(b.getvalue(),j.blobs,True),mime="image/png")


def material():
    sampler={"wrap_s":10497,"wrap_t":10497,"mag":9729,"min":9987}
    return {"base_color":[1,1,1,1],"metallic":.8,"roughness":.6,"normal_scale":1,
            "occlusion_strength":.5,"emissive":[1,1,1],"alpha_mode":"BLEND",
            "alpha_cutoff":.5,"double_sided":False,
            "slots":[{"role":r,"texcoord":0,"sampler":sampler} for r in pbr.ROLES]}


def scene(j):
    colors=[(128,64,32,128),(0,128,64,255),(128,128,255,255),(64,0,0,255),(128,0,0,255)]
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    nodes=[n("tex."+str(i),"texture",image(j,c)) for i,c in enumerate(colors)]
    nodes.extend([n("mat","pbr_material",material(),["tex."+str(i) for i in range(5)]),
        n("sphere","sphere",{"center":[0,0,0],"radius":1}),
        n("instance","instance",{"translation":[0,0,0]},["sphere","mat"])])
    return compile_graph({"version":1,"nodes":nodes,"outputs":["instance"]})


def linear(x):return ((x/255+.055)/1.055)**2.4 if x/255>.04045 else x/255/12.92


def test_pbr_channels_and_batch_match_known_texels(tmp_path):
    j=DissectionJournal(tmp_path/"j");g=scene(j)
    rows=pbr.evaluate_many(g,"mat",[{0:[.5,.5]},{0:[-2,4]}],j.blobs)
    r=rows[0]
    np.testing.assert_allclose(r["base_color_linear"],[linear(128),linear(64),linear(32)],atol=1e-7)
    assert r["alpha"]==pytest.approx(128/255,abs=1e-7)
    assert r["metallic"]==pytest.approx(.8*64/255,abs=1e-7)
    assert r["roughness"]==pytest.approx(.6*128/255,abs=1e-7)
    assert r["occlusion"]==pytest.approx(1+.5*(64/255-1),abs=1e-7)
    assert np.linalg.norm(r["normal_tangent"])==pytest.approx(1)
    assert rows[0]==rows[1]==pbr.evaluate(g,"mat",{0:[.5,.5]},j.blobs)
    with pytest.raises(ValueError,match="UV"):pbr.evaluate(g,"mat",{},j.blobs)


def test_pbr_asset_closure_and_dependency_invalidation(tmp_path):
    j=DissectionJournal(tmp_path/"j");g=scene(j);base=j.create(g)
    assert j.verify_history(base)["verified"]
    restored=j.restore_assets(base,tmp_path/"restore")
    other=DissectionJournal(tmp_path/"other")
    assert other.verify_history(other.create(g,asset_roots=[restored]))["verified"]
    desc=image(j,(255,0,0,255))
    changed=commit(g,[{"op":"set","node":"tex.0","path":["params","object"],"value":desc["object"]},
                      {"op":"set","node":"tex.0","path":["params","bytes"],"value":desc["bytes"]}],
                   expected_source_hash=g.source_hash).graph
    assert changed.nodes["mat"].content_hash!=g.nodes["mat"].content_hash
    assert changed.nodes["instance"].content_hash!=g.nodes["instance"].content_hash
    assert changed.nodes["sphere"].content_hash==g.nodes["sphere"].content_hash


def test_legacy_renderer_and_bad_bindings_fail_closed(tmp_path):
    from forge.graph_render import GraphScene
    from forge.blender_adapter import plan_scene
    j=DissectionJournal(tmp_path/"j");g=scene(j)
    with pytest.raises(ValueError,match="PBR"):GraphScene(g)
    with pytest.raises(ValueError,match="unsupported"):plan_scene(g)
    doc=graph_document(g);mat=next(n for n in doc["nodes"] if n["id"]=="mat")
    mat["inputs"].pop()
    with pytest.raises(ValueError,match="slots"):compile_graph(doc)
    doc=graph_document(g);mat=next(n for n in doc["nodes"] if n["id"]=="mat")
    mat["params"]["slots"][0]["sampler"]["min"]=123
    with pytest.raises(ValueError):compile_graph(doc)


def test_wrap_filter_and_mips_are_explicit(tmp_path):
    j=DissectionJournal(tmp_path/"j")
    im=Image.new("RGBA",(2,2));im.putdata([(255,0,0,255),(0,255,0,255),(0,0,255,255),(255,255,255,255)])
    b=io.BytesIO();im.save(b,format="PNG")
    desc=dict(put_bytes(b.getvalue(),j.blobs,True),mime="image/png")
    path=j.blobs.verify(desc["object"],desc["bytes"])
    s={"wrap_s":10497,"wrap_t":33071,"mag":9728,"min":9987}
    np.testing.assert_allclose(pbr.sample_texture(path,desc,[1.25,.25],s),[1,0,0,1])
    np.testing.assert_allclose(pbr.sample_texture(path,desc,[.1,.1],s,lod=1),[.5,.5,.5,1])
    s["wrap_s"]=33648
    np.testing.assert_allclose(pbr.sample_texture(path,desc,[1.25,.25],s),[0,1,0,1])
    bad=dict(desc,mime="image/jpeg")
    with pytest.raises(ValueError,match="signature"):pbr.validate_bytes(path,bad)

import json,struct
import pytest
from forge.glb_animation import join,split,JSON,BIN

def glb(duplicate=False):
    d={"nodes":[{},{}],"accessors":[{},{}],"animations":[
       {"name":"rig","samplers":[{"input":0,"output":1}],"channels":[{"sampler":0,"target":{"node":0,"path":"rotation"}}]},
       {"name":"morph","samplers":[{"input":0,"output":1}],"channels":[{"sampler":0,"target":{"node":0 if duplicate else 1,"path":"rotation" if duplicate else "weights"}}]}]}
    j=json.dumps(d).encode();j+=b" "*((-len(j))%4);b=b"abcd"
    return struct.pack("<4sII",b"glTF",2,28+len(j)+len(b))+struct.pack("<II",len(j),JSON)+j+struct.pack("<II",len(b),BIN)+b

def test_join_remaps_samplers_and_preserves_binary():
    d,b=split(join(glb()))
    assert b==b"abcd" and len(d["animations"])==1
    assert [c["sampler"] for c in d["animations"][0]["channels"]]==[0,1]

def test_duplicate_and_truncated_fail():
    with pytest.raises(ValueError):join(glb(True))
    with pytest.raises(ValueError):join(glb()[:-1])


def test_asset_attribution_keeps_binary_and_rejects_overwrite():
    from forge.glb_animation import with_asset_metadata
    raw=join(glb())
    doc,b=split(raw)
    # glTF fixtures must contain the required asset object.
    doc["asset"]={"version":"2.0"}
    js=json.dumps(doc).encode();js+=b" "*((-len(js))%4)
    raw=struct.pack("<4sII",b"glTF",2,28+len(js)+len(b))+struct.pack("<II",len(js),JSON)+js+struct.pack("<II",len(b),BIN)+b
    tagged=with_asset_metadata(raw,copyright="Source CC BY 4.0",provenance={"source":"example"})
    d,b2=split(tagged)
    assert b2==b and d["asset"]["copyright"]=="Source CC BY 4.0"
    with pytest.raises(ValueError):with_asset_metadata(tagged,copyright="other",provenance={})

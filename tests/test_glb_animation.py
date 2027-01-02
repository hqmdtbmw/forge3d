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

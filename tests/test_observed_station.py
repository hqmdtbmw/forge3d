import hashlib
import importlib.util
import io
import json
import zipfile
from pathlib import Path
from forge.human_scan import ScanMesh
from forge.observed_station import PARTS, partition, split_all
import pytest


def sample():
    return ScanMesh(vertices=((0,0,.03),(1,0,.03),(0,1,.03),
        (0,0,1.2),(1,0,1.2),(0,1,1.2),(0,0,1.65),(1,0,1.65),(0,1,1.65)),
        colours=((.1,.1,.1),)*9,uvs=((0,0),(1,0),(0,1))*3,
        faces=(((0,0),(1,1),(2,2)),((3,3),(4,4),(5,5)),((6,6),(7,7),(8,8))))


def test_partition_preserves_each_source_face_and_uv():
    src=sample()
    parts,groups,confidence=split_all(src)
    assert set(groups)==set(PARTS)
    assert sorted(i for ids in groups.values() for i in ids)==list(range(len(src.faces)))
    assert len(confidence)==len(src.faces)
    for name,(ids,faces,uvs) in parts.items():
        for source_id,local,tex in zip(groups[name],faces,uvs):
            original=src.faces[source_id]
            assert tuple(ids[i] for i in local)==tuple(v for v,_ in original)
            assert tex==tuple(src.uvs[t] for _,t in original)


def test_partition_labels_are_not_deletions():
    groups,confidence=partition(sample())
    assert groups["boots"]==[0] and groups["outerwear"]==[1] and groups["knit_hat"]==[2]
    assert all(0<=x<=1 for x in confidence)


def fetch_module():
    p=Path(__file__).resolve().parents[1]/"tools/fetch-observed-station.py"
    spec=importlib.util.spec_from_file_location("fetch_observed_station",p)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def test_archive_extracts_only_pinned_members(tmp_path):
    mod=fetch_module();out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("mesh.obj",b"mesh");z.writestr("../escape",b"no")
    raw=out.getvalue()
    mod.extract(raw,hashlib.sha256(raw).hexdigest(),
                {"mesh.obj":hashlib.sha256(b"mesh").hexdigest()},tmp_path)
    assert (tmp_path/"mesh.obj").read_bytes()==b"mesh"
    assert not (tmp_path.parent/"escape").exists()


def test_archive_and_paths_fail_closed(tmp_path):
    mod=fetch_module();out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:z.writestr("../escape",b"x")
    raw=out.getvalue();h=hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError):mod.extract(raw,h,{"../escape":h},tmp_path)
    with pytest.raises(ValueError):mod.extract(raw,"0"*64,{},tmp_path)
    for name in ("/abs","../bad","a\\b",""):
        with pytest.raises(ValueError):mod.safe_path(name)


def test_source_closures_are_pinned():
    pins=json.loads((Path(__file__).resolve().parents[1]/"assets/observed-station-pins.json").read_text())
    for entry in (pins["scan"],pins["set"]):
        hashes=[entry["archive_sha256"],*entry["files"].values()]
        assert all(len(h)==64 and all(c in "0123456789abcdef" for c in h) for h in hashes)
    assert "pawn_shop.blend" in pins["set"]["files"]
    assert len(pins["set"]["files"])>400


def test_breath_field_keeps_feet_fixed_and_is_small_continuous():
    from forge.observed_station import breath_delta
    assert breath_delta((.1,.1,.1))==(0.,0.,0.)
    for z in (.82,1.10,1.39,1.61):
        a=breath_delta((.2,.2,z-1e-7));b=breath_delta((.2,.2,z+1e-7))
        assert max(abs(x-y) for x,y in zip(a,b))<1e-7
    assert max(abs(x) for x in breath_delta((.3,.25,1.25)))<.006


def test_nod_is_neck_weighted_and_seam_consistent():
    from forge.observed_station import nod_delta
    assert nod_delta((0.,.1,1.1))==(0.,0.,0.)
    assert max(abs(x) for x in nod_delta((0.,.1,1.65)))<.02
    for z in (1.34,1.53):
        a,b=nod_delta((.05,.1,z-1e-7)),nod_delta((.05,.1,z+1e-7))
        assert max(abs(x-y) for x,y in zip(a,b))<1e-7

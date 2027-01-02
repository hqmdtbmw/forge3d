"""Nonvisual exact-storage and history tests; not a physical/realism proof."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from forge.dissection import DissectionJournal
from forge.height_tiles import TileArray, manifest, materialize, migrate
from forge.scenegraph import compile_graph


def fixture(tmp_path, dtype="<f4"):
    root = tmp_path/"source"
    (root/"objects").mkdir(parents=True)
    a = (np.arange(63, dtype=np.float64).reshape(7,9) / 8).astype(dtype)
    path = root/"height.npy"
    np.save(path, a, allow_pickle=False)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    path.rename(root/"objects"/(sha+".npy"))
    desc = {"object":sha,"bytes":len(raw),"dtype":a.dtype.str,"shape":list(a.shape)}
    def n(id, kind, params, inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    doc = {"version":1,"nodes":[
        n("terrain","layer",{"type":"heightfield","payload":{"height":desc,"original_height":desc},
                             "attributes":{"width_m":90,"height_m":70}}),
        n("layers","layer_set",{"format":"forge.world-graph/1"},["terrain"]),
        n("camera","camera",{"position":[1,2,3],"look_at":[0,0,0],"up":[0,1,0],
                             "fov_deg":40,"width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":0},["layers","camera","sky"])],
        "outputs":["world"]}
    journal = DissectionJournal(tmp_path/"journal")
    base = journal.create(compile_graph(doc), asset_roots=[root])
    return journal, base, a


def descriptor(j, rev):
    return j.checkout(rev).nodes["terrain"].spec()["params"]["payload"]


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_exact_tile_migration_edit_and_history(tmp_path, dtype):
    j, base, original = fixture(tmp_path, dtype)
    tiled = j.tile_grid(base, "terrain", [3,4])
    old = descriptor(j, tiled)
    td = old["height"]
    ar = TileArray(td, j.blobs)
    np.testing.assert_array_equal(ar.materialize(), original)
    assert ar.materialize().dtype.str == original.dtype.str
    before = ar.obj["tiles"]
    assert len(before) == 9
    view = j.pin_grid(tiled, "terrain", [2,3,3,3])
    head = j.apply_grid(tiled, view, [
        {"row":2,"col":3,"value":-2.5},  # tile corner, first tile
        {"row":3,"col":4,"value":123.25}, # adjacent tile
    ])
    new = descriptor(j, head)
    assert new["original_height"] == old["original_height"]
    edited = TileArray(new["height"], j.blobs)
    changed = [i for i, (a,b) in enumerate(zip(before,edited.obj["tiles"])) if a != b]
    assert changed == [0,4]
    expected = original.copy()
    expected[2,3], expected[3,4] = -2.5, 123.25
    np.testing.assert_array_equal(edited.materialize(), expected)
    np.testing.assert_array_equal(TileArray(td, j.blobs).materialize(), original)
    assert j.read_grid(view)["revision"] == tiled
    assert j.verify_history(head)["revisions"] == 3
    out = j.restore_assets(head, tmp_path/"restored")
    assert (out/"objects"/(new["height"]["object"]+".json")).exists()
    def resolve(sha, size):
        path = out/"objects"/(sha+".npy")
        if not path.exists():
            path = out/"objects"/(sha+".json")
        assert path.stat().st_size == size
        return path
    np.testing.assert_array_equal(materialize(new["height"], resolve), expected)
    # Reverting regenerates the exact manifest and original tile hashes.
    view2 = j.pin_grid(head, "terrain", [2,3,3,3])
    reverted = j.apply_grid(head, view2, [
        {"row":2,"col":3,"value":float(original[2,3])},
        {"row":3,"col":4,"value":float(original[3,4])}])
    assert descriptor(j, reverted)["height"] == td
    assert j.verify_history(reverted)["revisions"] == 4


def test_reject_invalid_migration_and_stale_wire(tmp_path):
    j, base, _ = fixture(tmp_path)
    for shape in ([0,4], [3], [True,4], [2048,2048]):
        with pytest.raises(ValueError):
            j.tile_grid(base, "terrain", shape)
    tiled = j.tile_grid(base, "terrain", [3,4])
    with pytest.raises(ValueError, match="already tiled"):
        j.tile_grid(tiled, "terrain", [2,2])
    v = j.pin_grid(tiled, "terrain", [0,0,2,2])
    with pytest.raises(ValueError, match="no representable effect"):
        j.apply_grid(tiled, v, [{"row":0,"col":0,"value":0}])
    with pytest.raises(ValueError, match="outside|out-of-window"):
        j.apply_grid(tiled, v, [{"row":2,"col":2,"value":1}])
    h = j.apply_grid(tiled, v, [{"row":0,"col":0,"value":4}])
    with pytest.raises(ValueError, match="stale"):
        j.apply_grid(h, v, [{"row":0,"col":0,"value":5}])
    assert j.head() == h


def test_corrupt_missing_or_forged_tiles_fail_closed(tmp_path):
    j, base, _ = fixture(tmp_path)
    tiled = j.tile_grid(base, "terrain", [3,4])
    desc = descriptor(j,tiled)["height"]
    path = j.blobs.verify(desc["object"], desc["bytes"])
    obj = manifest(desc,path)
    tile = obj["tiles"][0]
    j.blobs.path(tile["object"]).write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="corrupt archived asset"):
        TileArray(desc,j.blobs)[0,0]
    with pytest.raises(ValueError, match="corrupt archived asset"):
        j.verify_history(tiled)


def test_migration_cannot_lie_about_source_or_layout(tmp_path):
    j, base, _ = fixture(tmp_path)
    d = descriptor(j,base)["height"]
    path = j.blobs.verify(d["object"],d["bytes"])
    result = migrate(d,path,[3,4],j.blobs,persist=True)
    with pytest.raises(ValueError, match="differs from source"):
        j.apply(base,[{"op":"tile_grid_storage","node":"terrain",
                       "tile_shape":[2,4],"result":result}])
    assert j.head() == base


def test_window_crosses_tiles_without_reading_unrelated_tile(tmp_path):
    j, base, original = fixture(tmp_path)
    tiled = j.tile_grid(base, "terrain", [3,4])
    desc = descriptor(j,tiled)["height"]
    a = TileArray(desc,j.blobs)
    # An unrelated corrupt tile must not be read for this local window.
    last = a.obj["tiles"][-1]
    j.blobs.path(last["object"]).write_bytes(b"corrupt")
    np.testing.assert_array_equal(a.read_window(2,3,3,3), original[2:5,3:6])
    for window in ((-1,0,1,1),(0,0,0,1),(6,8,2,2),(0,0,True,2)):
        with pytest.raises(ValueError, match="outside"):
            a.read_window(*window)
    with pytest.raises(ValueError, match="outside"):
        a.tile(-1,0)
    with pytest.raises(ValueError, match="corrupt archived asset"):
        j.verify_history(tiled)


def test_manifest_rejects_missing_duplicate_and_noncanonical_tiles(tmp_path):
    import copy
    from forge.scenegraph import canonical
    j, base, _ = fixture(tmp_path)
    tiled = j.tile_grid(base, "terrain", [3,4])
    desc = descriptor(j,tiled)["height"]
    obj = manifest(desc,j.blobs.verify(desc["object"],desc["bytes"]))
    for kind in ("missing","duplicate","wrong-size","wrong-dtype","noncanonical"):
        bad = copy.deepcopy(obj)
        if kind == "missing":
            bad["tiles"].pop()
        elif kind == "duplicate":
            bad["tiles"][1] = bad["tiles"][0]
        elif kind == "wrong-size":
            bad["tiles"][0]["bytes"] = 10**12
        elif kind == "wrong-dtype":
            bad["dtype"] = "<f8"
        raw = canonical(bad) + (b" " if kind == "noncanonical" else b"")
        path = tmp_path/(kind+".json")
        path.write_bytes(raw)
        forged = dict(desc,object=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        with pytest.raises(ValueError):
            manifest(forged,path)


def test_migration_checks_source_hash(tmp_path):
    j, base, _ = fixture(tmp_path)
    desc = descriptor(j,base)["height"]
    bad = tmp_path/"bad.npy"
    bad.write_bytes(b"not the source")
    with pytest.raises(ValueError, match="source height hash mismatch"):
        migrate(desc,bad,[3,4],j.blobs)

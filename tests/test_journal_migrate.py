"""Version migration is a verified copy, never execution of archived code."""
import json
from pathlib import Path
import pytest
pytest.importorskip("PIL.Image")

from forge.dissection import DissectionJournal
from forge.journal_migrate import migrate,verify
from forge.gltf_streams import bind
from test_mesh_streams import gltf
from test_incremental_closure import fixture


def old_revision(j,rev):
    r=j.revision(rev);e=j.objects.get(r["engine"])
    e["runtime"]["python"]=[0,0,0]
    # Source text is never executed, even when it contains executable code.
    name=next(iter(e["modules"]));mod=j.objects.get(e["modules"][name])
    mod["text"]='raise RuntimeError("must never execute archived code")\n'
    e["modules"][name]=j.objects.put(mod)
    return j.objects.put(dict(r,engine=j.objects.put(e)))


def inventory(root):
    return {str(p.relative_to(root)):p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_copy_old_engine_snapshot_preserves_source_and_assets(tmp_path):
    root=tmp_path/"asset";path,_=gltf(root);old=DissectionJournal(tmp_path/"old")
    g,_=bind(path,root,old.blobs);rev=old.create(g);legacy=old_revision(old,rev)
    with pytest.raises(ValueError,match="pinned engine"):old.checkout(legacy)
    before=inventory(old.root)
    receipt=migrate(old.root,legacy,tmp_path/"new")
    assert receipt["source_hash"]==g.source_hash and receipt["asset_objects"]>0
    assert receipt["history_replayed"] is False and inventory(old.root)==before
    assert verify(old.root,tmp_path/"new")["verified"]
    new=DissectionJournal(tmp_path/"new")
    assert new.checkout(receipt["target_revision"]).source_hash==g.source_hash
    assert new.revision(receipt["target_revision"])["parent"] is None
    with pytest.raises(ValueError):migrate(old.root,legacy,tmp_path/"new")
    with pytest.raises(ValueError):migrate(old.root,legacy,old.root/"nested")


def test_migration_rejects_corrupt_asset_or_receipt(tmp_path):
    root=tmp_path/"asset";path,_=gltf(root);old=DissectionJournal(tmp_path/"old")
    g,_=bind(path,root,old.blobs);rev=old.create(g);legacy=old_revision(old,rev)
    rec=migrate(old.root,legacy,tmp_path/"new")
    p=tmp_path/"new"/"migration.json";doc=json.loads(p.read_bytes());doc["asset_bytes"]+=1
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="hash mismatch"):verify(old.root,tmp_path/"new")
    cat=old.asset_catalog(rev);h=next(iter(cat["objects"]))
    old.blobs.path(h).write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="corrupt"):migrate(old.root,legacy,tmp_path/"failed")
    assert not (tmp_path/"failed").exists()


def test_migrate_incremental_asset_closure(tmp_path):
    j,base,_,_=fixture(tmp_path,shape=(9,9),instances=40)
    paged=j.page_array(base,"terrain","height",[3,3]);j.index_closure(paged)
    wire=j.pin_grid(paged,"terrain",[0,0,2,2])
    rev=j.apply_grid(paged,wire,[{"row":0,"col":0,"value":4}])
    assert j.objects.get(j.revision(rev)["assets"])["t"]=="asset-closure/2"
    receipt=migrate(j.root,rev,tmp_path/"new")
    assert receipt["asset_objects"]>0 and verify(j.root,tmp_path/"new")["verified"]

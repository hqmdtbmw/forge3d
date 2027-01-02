"""Engine attestation is reused within, never across, a journal operation."""
import pytest

from forge import dissection
from forge.closure_delta import verify_step
from test_mesh_pages import setup


def test_nested_operation_checks_engine_once_and_next_operation_rechecks(tmp_path,monkeypatch):
    j,d,g,base=setup(tmp_path)
    real=dissection.engine_archive;calls=[]
    def measured(*a,**kw):
        calls.append(1)
        return real(*a,**kw)
    monkeypatch.setattr(dissection,"engine_archive",measured)
    wire=j.pin_paged_mesh(base,"shape",[1])
    assert len(calls)==1
    head=j.apply_paged_mesh(base,wire,[{"index":1,"id":"v1","point":[1.1,0,0]}])
    assert len(calls)==2
    assert verify_step(j,base,head)["verified"]
    assert len(calls)==3
    j.checkout(head)
    assert len(calls)==4


def test_a_later_operation_does_not_trust_a_corrupted_archive(tmp_path):
    j,d,g,base=setup(tmp_path)
    j.checkout(base)  # Successful earlier operation must not create global trust.
    r=j.revision(base);engine=j.objects.get(r["engine"])
    path=j.objects.path(engine["modules"]["scenegraph.py"])
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError,match="hash mismatch"):j.checkout(base)


def test_later_runtime_mismatch_is_not_cached(tmp_path,monkeypatch):
    j,d,g,base=setup(tmp_path)
    j.checkout(base)
    monkeypatch.setattr(dissection,"engine_archive",lambda *a,**kw:{"t":"changed"})
    with pytest.raises(ValueError,match="pinned engine"):j.checkout(base)

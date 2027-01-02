import pytest
from forge.scan_physical_bundle import safe,stats,run_id,pinned_sources,validate_sources

def test_timing_nearest_rank_and_empty():
    assert stats([]) is None
    r=stats(list(range(1,21)))
    assert r["median"]==10.5 and r["p95"]==19 and r["p99"]==20

def test_paths_and_ids_fail_closed(tmp_path):
    (tmp_path/"ok").write_text("x")
    assert safe(tmp_path,"ok").read_text()=="x"
    for n in ("../ok","/etc/passwd",""):
        with pytest.raises((ValueError,FileNotFoundError)):safe(tmp_path,n)
    with pytest.raises(ValueError):run_id("../x")


def test_sources_are_bound_to_repository_pins():
    pins=pinned_sources()
    assert len(pins)==3 and all(len(v)==64 for v in pins.values())
    validate_sources(dict(pins),pins)
    for name in pins:
        with pytest.raises(ValueError,match="pinned"):
            validate_sources({**pins,name:"0"*64},pins)

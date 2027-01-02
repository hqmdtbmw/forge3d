import pytest
from forge.scan_physical_bundle import safe,stats,run_id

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

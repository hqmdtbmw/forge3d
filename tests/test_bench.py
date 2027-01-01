import json

import numpy as np

from forge import bench
from forge.score import AxisResult, combine, score_cost


def test_all_manifests_load():
    ms = bench.load_manifests()
    assert {"furnace-white-interreflect", "furnace-grey-sphere", "sphere-drop", "sphere-drop-trio"} <= set(ms)


def test_baselines_pass_and_naive_fails():
    results = {(r["scene"], r["solver"]): r for r in bench.run()}
    for (scene, solver), r in results.items():
        if solver == "naive-euler":
            assert not r["passed"] and r["reality_score"] == 0.0
        else:
            assert r["passed"], (scene, solver, r)
            assert r["reality_score"] >= 90.0


def test_score_external_csv_candidate(tmp_path):
    m = bench.load_manifests()["sphere-drop"]
    ref = bench.reference_for(m)
    path = tmp_path / "cand.csv"
    np.savetxt(path, ref, delimiter=",", header="t,x,y,z", comments="")
    rep = bench.score_candidate(m, bench.load_candidate(path), seconds=0.1)
    assert rep.passed and rep.reality_score > 99.9


def test_cli_writes_json(tmp_path, capsys):
    out = tmp_path / "report.json"
    assert bench.main(["run", "--scene", "sphere-drop", "--json", str(out)]) == 0
    data = json.loads(out.read_text())
    assert {d["solver"] for d in data} == {"event-driven", "naive-euler"}
    assert "sphere-drop" in capsys.readouterr().out


def test_over_budget_fails_gate_and_geometric_mean_punishes_weak_axis():
    assert not score_cost(20.0, 10.0).passed
    strong = AxisResult("image", 1.0)
    weak = AxisResult("physics", 0.01)
    rep = combine("x", [strong, weak])
    assert rep.reality_score < 15.0   # arithmetic mean would have given ~50


def test_headerless_csv_in_scientific_notation_keeps_first_row(tmp_path):
    m = bench.load_manifests()["sphere-drop"]
    ref = bench.reference_for(m)
    path = tmp_path / "cand.csv"
    np.savetxt(path, ref, delimiter=",")   # numpy default: 1.000e+00 style, no header
    cand = bench.load_candidate(path)
    assert cand.shape == ref.shape
    assert bench.score_candidate(m, cand, seconds=0.1).passed


def test_scenes_ship_inside_the_package():
    from pathlib import Path
    import forge
    assert any((Path(forge.__file__).parent / "scenes").glob("*.json"))


def test_omitted_time_is_unverified_not_a_pass(tmp_path, capsys):
    m = bench.load_manifests()["sphere-drop"]
    path = tmp_path / "cand.csv"
    np.savetxt(path, bench.reference_for(m), delimiter=",")
    rep = bench.score_candidate(m, bench.load_candidate(path), seconds=None)
    assert not rep.passed and rep.reality_score == 0.0
    cost = [a for a in rep.axes if a.axis == "cost"][0]
    assert cost.gates == {"timing_verified": False}
    out = tmp_path / "r.json"
    assert bench.main(["score", "--scene", "sphere-drop", "--candidate", str(path), "--json", str(out)]) == 0
    assert json.loads(out.read_text())[0]["timing"] == "unverified"


def test_negative_or_nonfinite_time_is_rejected():
    import pytest
    for bad in (-1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            score_cost(bad, 1.0)


def test_run_measures_time_end_to_end(tmp_path):
    import sys
    m = bench.load_manifests()["sphere-drop"]
    ref_path = tmp_path / "ref.csv"
    np.savetxt(ref_path, bench.reference_for(m), delimiter=",")
    out = tmp_path / "cand.csv"
    script = tmp_path / "solver.py"
    script.write_text(f"import shutil; shutil.copy({str(ref_path)!r}, {str(out)!r})\n")
    rj = tmp_path / "r.json"
    bench.main(["score", "--scene", "sphere-drop", "--candidate", str(out),
                "--run", f"{sys.executable} -I {script}", "--json", str(rj)])
    rep = json.loads(rj.read_text())[0]
    assert rep["timing"] == "measured" and rep["passed"]
    secs = [a for a in rep["axes"] if a["axis"] == "cost"][0]["metrics"]["seconds"]
    assert 0 < secs < 30

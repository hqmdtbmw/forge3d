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

"""The challenge registry validator: the real registry passes, and each kind of
broken registry fails."""

import json
import shutil

from forge.challenges import ROOT, validate


def _copy(tmp_path):
    d = tmp_path / "challenges"
    shutil.copytree(ROOT / "challenges", d)
    return d, json.loads((d / "ENG.json").read_text())


def _write(d, data):
    (d / "ENG.json").write_text(json.dumps(data))


def test_the_registry_passes_with_more_than_100_eng_challenges():
    errors, counts = validate(ROOT / "challenges")
    assert errors == []
    assert counts["ENG"] > 100


def test_the_footage_gate_stays_fail():
    data = json.loads((ROOT / "challenges" / "ENG.json").read_text())
    first = data["challenges"][0]
    assert first["id"] == "ENG-001" and first["status"] == "FAIL"
    assert not any(c["status"] == "PROVEN" for c in data["challenges"])


def test_100_or_fewer_fails(tmp_path):
    d, data = _copy(tmp_path)
    data["challenges"] = data["challenges"][:100]
    _write(d, data)
    errors, _ = validate(d)
    assert any("at least 101" in e for e in errors)


def test_duplicate_id_fails(tmp_path):
    d, data = _copy(tmp_path)
    data["challenges"][5]["id"] = data["challenges"][4]["id"]
    _write(d, data)
    errors, _ = validate(d)
    assert any("duplicate id" in e for e in errors)


def test_duplicate_id_across_files_fails(tmp_path):
    d, data = _copy(tmp_path)
    other = {"lane": "compiler", "prefix": "CMP", "statuses": {"OPEN": "not started"},
             "challenges": [dict(data["challenges"][0], id="CMP-001", status="OPEN", challenge="x")]}
    (d / "CMP.json").write_text(json.dumps(other))
    assert validate(d)[0] == []
    other["challenges"][0]["id"] = "ENG-001"
    (d / "CMP.json").write_text(json.dumps(other))
    errors, _ = validate(d)
    assert any("duplicate id" in e for e in errors) and any("must be CMP-NNN" in e for e in errors)


def test_same_challenge_twice_fails(tmp_path):
    d, data = _copy(tmp_path)
    data["challenges"][7]["challenge"] = data["challenges"][6]["challenge"].upper() + "!"
    _write(d, data)
    errors, _ = validate(d)
    assert any("same challenge" in e for e in errors)


def test_missing_field_and_unknown_status_fail(tmp_path):
    d, data = _copy(tmp_path)
    del data["challenges"][3]["gate"]
    data["challenges"][2]["status"] = "DONE"
    _write(d, data)
    errors, _ = validate(d)
    assert any("'gate' is missing" in e for e in errors)
    assert any("status 'DONE'" in e for e in errors)


def test_proven_without_evidence_fails(tmp_path):
    d, data = _copy(tmp_path)
    data["challenges"][0]["status"] = "PROVEN"
    _write(d, data)
    errors, _ = validate(d)
    assert any("PROVEN needs evidence_ref" in e for e in errors)

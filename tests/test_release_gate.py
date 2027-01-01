import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from examples.benchmark_law_demo import fixture
from forge.benchmark_law import Invalid
from forge.capture_run import capture, store_receipt, verify_captures
from forge.release_gate import json_bytes, public_fingerprint, sha, sign, verify

CHALLENGE = "fresh-coordinator-nonce-12345"


def keys():
    k = Ed25519PrivateKey.generate()
    private = k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption())
    public = k.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo)
    return private, public, public_fingerprint(k.public_key())


@pytest.fixture
def observed(tmp_path):
    # Mocked quality/device/model data; actual subprocess receipts, not a release benchmark.
    p, r = fixture()
    p["profile_kind"] = r["profile_kind"] = "physical"  # deliberately mocked for unit tests
    pb = json_bytes(p)
    r["policy_sha256"] = sha(pb)
    index = {}
    captures = tmp_path / "captures"
    for run in [r["frontier"], *r["candidates"]]:
        rid = run["run_id"]
        filename = rid + ".bin"
        script = "from pathlib import Path; Path(" + repr(filename) + ").write_bytes(" + repr(rid.encode()) + ")"
        receipt = capture([sys.executable, "-c", script], tmp_path, filename, rid, 10, CHALLENGE)
        assert receipt["status"] == "ok" and receipt["elapsed_ns"] > 0
        index[rid] = store_receipt(receipt, captures)
        run["artifact_sha256"] = receipt["artifact_sha256"]
        run["size"].update(artifact_bytes=receipt["artifact_bytes"], warm_delta_bytes=0)
        run["timing"].update(build_ms=1, first_preview_ms=1, verified_ms=2, export_ms=2)
    return pb, json_bytes(r), index, captures


def test_signed_gate_and_tamper(observed):
    pb, rb, index, directory = observed
    private, public, pin = keys()
    now = datetime.now(timezone.utc)
    env = sign(pb, rb, private, CHALLENGE, index, directory, now=now)
    args = dict(policy_pin=sha(pb), key_pin=pin, challenge=CHALLENGE, now=now)
    assert verify(pb, rb, env, public, directory, directory.parent / "small.bin", **args)["attested_gate_pass"]
    for changes in ({"key_pin": "0"*64}, {"policy_pin": "0"*64},
                    {"challenge": "different-coordinator-nonce"},
                    {"now": now + timedelta(hours=2)}):
        with pytest.raises(Invalid):
            verify(pb, rb, env, public, directory, directory.parent / "small.bin", **dict(args, **changes))
    with pytest.raises(Invalid):
        verify(pb, rb + b" ", env, public, directory, directory.parent / "small.bin", **args)
    bad = copy.deepcopy(env)
    bad["payload"]["collector_revision"] = "forged"
    with pytest.raises(Invalid):
        verify(pb, rb, bad, public, directory, directory.parent / "small.bin", **args)
    wrong = directory.parent / "wrong.bin"
    wrong.write_bytes(b"modified")
    with pytest.raises(Invalid, match="release artifact"):
        verify(pb, rb, env, public, directory, wrong, **args)
    _, other_public, _ = keys()
    with pytest.raises(Invalid):
        verify(pb, rb, env, other_public, directory, directory.parent / "small.bin", **args)


def test_capture_binding_and_replay(observed):
    pb, rb, index, directory = observed
    private, public, pin = keys()
    with pytest.raises(Invalid):
        sign(pb, rb, private, "different-coordinator-nonce", index, directory)
    with pytest.raises(Invalid):
        sign(pb, rb, private, CHALLENGE, {}, directory)
    env = sign(pb, rb, private, CHALLENGE, index, directory)
    receipt = directory / (next(iter(index.values())) + ".json")
    receipt.write_bytes(receipt.read_bytes() + b" ")
    with pytest.raises(Invalid, match="digest"):
        verify(pb, rb, env, public, directory, directory.parent / "small.bin",
               policy_pin=sha(pb), key_pin=pin, challenge=CHALLENGE)


def test_capture_fails_closed_on_stale_output_timeout_and_stage_lie(tmp_path, observed):
    (tmp_path / "old").write_bytes(b"stale")
    with pytest.raises(Invalid, match="fresh"):
        capture([sys.executable, "-c", "pass"], tmp_path, "old", "old", 1, CHALLENGE)
    timeout = capture([sys.executable, "-c", "import time; time.sleep(3)"],
                      tmp_path, "never", "timeout", .05, CHALLENGE)
    assert timeout["status"] == "timeout"
    missing = capture([sys.executable, "-c", "pass"], tmp_path, "missing", "missing", 1, CHALLENGE)
    assert missing["status"] == "artifact_missing_or_invalid"
    pb, rb, index, directory = observed
    record = json.loads(rb)
    record["candidates"][0]["timing"]["export_ms"] = 9999999
    with pytest.raises(Invalid, match="wall time"):
        verify_captures(record, index, directory, CHALLENGE, datetime.now(timezone.utc))


def test_cli_requires_signature_and_unsigned_gate_never_releases(tmp_path, observed):
    pb, rb, index, directory = observed
    private, public, pin = keys()
    for name, content in (("policy.json", pb), ("record.json", rb), ("private.pem", private),
                          ("public.pem", public), ("index.json", json_bytes(index))):
        (tmp_path / name).write_bytes(content)
    common = ["--policy", str(tmp_path / "policy.json"), "--record", str(tmp_path / "record.json"),
              "--captures-dir", str(directory), "--challenge", CHALLENGE]
    p = subprocess.run([sys.executable, "-m", "forge.release_gate", "sign", *common,
                        "--private-key", str(tmp_path / "private.pem"),
                        "--capture-index", str(tmp_path / "index.json"), "--out", str(tmp_path / "signed.json")],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    p = subprocess.run([sys.executable, "-m", "forge.release_gate", "verify", *common,
                        "--public-key", str(tmp_path / "public.pem"), "--artifact", str(tmp_path / "small.bin"),
                        "--trusted-key-sha256", pin,
                        "--policy-sha256", sha(pb), "--attestation", str(tmp_path / "signed.json")],
                       capture_output=True, text=True)
    assert p.returncode == 0 and json.loads(p.stdout)["attested_gate_pass"]
    p = subprocess.run([sys.executable, "-m", "forge.benchmark_law", "--policy", str(tmp_path / "policy.json"),
                        "--policy-sha256", sha(pb), "--record", str(tmp_path / "record.json"),
                        "--record-sha256", sha(rb)], capture_output=True, text=True)
    assert p.returncode == 1 and not json.loads(p.stdout)["release_authorized"]

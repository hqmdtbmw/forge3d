"""Verify signed benchmark evidence from an independently trusted collector.

The private key belongs only to the evaluator, never the candidate. The
coordinator pins the public-key fingerprint and issues a fresh challenge.
A signature proves who signed a record, not that its measurements are true.
"""
from __future__ import annotations

import argparse
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from .benchmark_law import (Invalid, LIMIT_BYTES, _bad, _pairs, digest, evaluate,
                            fields, load, number, string)

DOMAIN = b"FORGE-BENCHMARK-ATTESTATION/1\n"
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path, limit=LIMIT_BYTES):
    with Path(path).open("rb") as f:
        b = f.read(limit + 1)
    if len(b) > limit:
        raise Invalid("file exceeds byte limit")
    return b


def json_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def parse(b):
    try:
        return json.loads(b, object_pairs_hook=_pairs, parse_constant=_bad)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise Invalid(f"invalid JSON: {exc}") from exc


def _crypto():
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature
        return serialization, Ed25519PrivateKey, Ed25519PublicKey, InvalidSignature
    except ImportError as exc:
        raise Invalid("install the attestation extra for Ed25519 verification") from exc


def public_fingerprint(key):
    ser, _, Public, _ = _crypto()
    if not isinstance(key, Public):
        raise Invalid("expected an Ed25519 public key")
    raw = key.public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return sha(raw)


def challenge_value(c):
    string(c)
    if not 16 <= len(c) <= 128 or not re.fullmatch(r"[A-Za-z0-9_-]+", c):
        raise Invalid("challenge must be 16–128 URL-safe characters")


def sign(policy_bytes, record_bytes, private_pem, challenge, captures, capture_dir, *, now=None):
    """For an isolated collector only; inputs must be independently observed."""
    ser, Private, _, _ = _crypto()
    challenge_value(challenge)
    try:
        key = ser.load_pem_private_key(private_pem, password=None)
    except (ValueError, TypeError) as exc:
        raise Invalid("invalid unencrypted PEM private key") from exc
    if not isinstance(key, Private):
        raise Invalid("expected an Ed25519 private key")
    policy, record = parse(policy_bytes), parse(record_bytes)
    # Validate binding and structure, but sign failures too, so they can be audited.
    evaluate(policy, record, sha(policy_bytes))
    from .capture_run import verify_captures
    when = now or datetime.now(timezone.utc)
    verify_captures(record, captures, capture_dir, challenge, when)
    payload = {"protocol": "forge.benchmark-attestation/1",
               "key_id": public_fingerprint(key.public_key()),
               "policy_sha256": sha(policy_bytes), "record_sha256": sha(record_bytes),
               "profile_sha256": policy["profile_sha256"],
               "collector_revision": record["collector_revision"], "captures": captures,
               "challenge": challenge, "issued_at": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    sig = key.sign(DOMAIN + json_bytes(payload))
    return {"payload": payload, "signature": base64.b64encode(sig).decode("ascii")}


def verify(policy_bytes, record_bytes, envelope, public_pem, capture_dir, artifact_path, *, policy_pin, key_pin,
           challenge, max_age_seconds=3600, now=None):
    ser, _, Public, BadSignature = _crypto()
    digest(policy_pin); digest(key_pin); challenge_value(challenge)
    number(max_age_seconds)
    if max_age_seconds <= 0:
        raise Invalid("maximum age must be positive")
    if sha(policy_bytes) != policy_pin:
        raise Invalid("policy pin mismatch")
    try:
        key = ser.load_pem_public_key(public_pem)
    except (ValueError, TypeError) as exc:
        raise Invalid("invalid PEM public key") from exc
    if not isinstance(key, Public) or public_fingerprint(key) != key_pin:
        raise Invalid("untrusted collector key")
    fields(envelope, ("payload", "signature"))
    p = envelope["payload"]
    fields(p, ("protocol", "key_id", "policy_sha256", "record_sha256", "profile_sha256",
               "collector_revision", "challenge", "issued_at", "captures"))
    for k in set(p) - {"captures"}:
        string(p[k])
    if p["protocol"] != "forge.benchmark-attestation/1" or p["key_id"] != key_pin:
        raise Invalid("attestation protocol or key mismatch")
    try:
        sig = base64.b64decode(envelope["signature"], validate=True)
        if len(sig) != 64:
            raise Invalid("invalid Ed25519 signature length")
        key.verify(sig, DOMAIN + json_bytes(p))
    except (ValueError, TypeError, binascii.Error, BadSignature) as exc:
        raise Invalid("invalid attestation signature") from exc
    if p["policy_sha256"] != policy_pin or p["record_sha256"] != sha(record_bytes):
        raise Invalid("attestation does not bind policy and record")
    if p["challenge"] != challenge:
        raise Invalid("challenge mismatch")
    if not STAMP.fullmatch(p["issued_at"]):
        raise Invalid("invalid UTC issue time")
    try:
        issued = datetime.strptime(p["issued_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise Invalid("invalid issue time") from exc
    age = ((now or datetime.now(timezone.utc)) - issued).total_seconds()
    if age < -30 or age > max_age_seconds:
        raise Invalid("attestation expired or issued in the future")
    policy, record = parse(policy_bytes), parse(record_bytes)
    if not isinstance(policy, dict) or not isinstance(record, dict):
        raise Invalid("invalid policy or record")
    if p["profile_sha256"] != policy.get("profile_sha256") or p["collector_revision"] != record.get("collector_revision"):
        raise Invalid("attestation profile or collector revision mismatch")
    result = evaluate(policy, record, policy_pin)
    from .capture_run import verify_captures
    verify_captures(record, p["captures"], capture_dir, challenge, issued)
    from .capture_run import artifact_info
    selected = [r for r in record["candidates"] if r["model"]["id"] == record["selected"]]
    if len(selected) != 1:
        raise Invalid("selected artifact is not uniquely identified")
    artifact_path = Path(artifact_path)
    actual_sha, actual_size = artifact_info(artifact_path, artifact_path.parent.resolve(strict=True))
    if (actual_sha != selected[0]["artifact_sha256"]
            or actual_size != selected[0]["size"]["artifact_bytes"]):
        raise Invalid("release artifact does not match the attested selected run")
    result["artifact_verified"] = True
    result["attestation"] = {"key_id": key_pin, "issued_at": p["issued_at"],
                             "challenge": challenge, "signature_verified": True}
    result["attested_gate_pass"] = result["passed"]
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sign")
    v = sub.add_parser("verify")
    for x in (s, v):
        x.add_argument("--policy", required=True, type=Path)
        x.add_argument("--record", required=True, type=Path)
        x.add_argument("--challenge", required=True)
        x.add_argument("--captures-dir", required=True, type=Path)
    s.add_argument("--capture-index", required=True, type=Path, help="JSON mapping run IDs to receipt digests")
    s.add_argument("--private-key", required=True, type=Path)
    s.add_argument("--out", required=True, type=Path)
    v.add_argument("--attestation", required=True, type=Path)
    v.add_argument("--public-key", required=True, type=Path)
    v.add_argument("--artifact", required=True, type=Path, help="actual selected release artifact")
    v.add_argument("--policy-sha256", required=True)
    v.add_argument("--trusted-key-sha256", required=True, help="SHA-256 of raw 32-byte Ed25519 public key")
    v.add_argument("--max-age-seconds", type=int, default=3600)
    a = ap.parse_args(argv)
    try:
        pb, rb = read_bytes(a.policy), read_bytes(a.record)
        if a.command == "sign":
            index = parse(read_bytes(a.capture_index))
            env = sign(pb, rb, read_bytes(a.private_key, 16384), a.challenge, index, a.captures_dir)
            with a.out.open("xb") as f:
                f.write(json_bytes(env) + b"\n")
            print(json.dumps({"signed": True, "key_id": env["payload"]["key_id"]}))
            return 0
        result = verify(pb, rb, parse(read_bytes(a.attestation)), read_bytes(a.public_key, 16384),
                        a.captures_dir, a.artifact, policy_pin=a.policy_sha256, key_pin=a.trusted_key_sha256,
                        challenge=a.challenge, max_age_seconds=a.max_age_seconds)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["attested_gate_pass"] else 1
    except (Invalid, OSError, KeyError, TypeError, AttributeError) as exc:
        print(json.dumps({"attested_gate_pass": False, "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Capture end-to-end process wall time and a fresh artifact digest.

Run only in an isolated evaluator. This receipt is not a physical-device
attestation; a trusted collector must collect stage, model, quality, energy,
and part-replacement evidence separately before signing.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import time

from .benchmark_law import Invalid, digest, fields, string
from .release_gate import STAMP, challenge_value, json_bytes, parse, read_bytes, sha


def artifact_info(path, root):
    if path.is_symlink():
        raise Invalid("artifact cannot be a symlink")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise Invalid("artifact must be a regular file inside the working directory")
    h, size = hashlib.sha256(), 0
    with resolved.open("rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise Invalid("artifact is not regular")
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk); size += len(chunk)
        after = os.fstat(f.fileno())
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise Invalid("artifact changed while hashing")
    return h.hexdigest(), size


def capture(command, cwd, artifact, run_id, timeout_seconds, challenge):
    string(run_id)
    challenge_value(challenge)
    if not command or not all(isinstance(v, str) and v for v in command):
        raise Invalid("a nonempty argv is required")
    if type(timeout_seconds) not in (int, float) or not 0 < timeout_seconds <= 86400:
        raise Invalid("timeout must be in (0, 86400] seconds")
    root = Path(cwd).resolve(strict=True)
    dest = root / artifact
    if dest.exists() or dest.is_symlink() or not dest.resolve().is_relative_to(root):
        raise Invalid("artifact must be a fresh path inside the working directory")
    start = time.perf_counter_ns()
    try:
        # No shell, and no potentially secret command output in the receipt.
        proc = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=timeout_seconds, check=False)
        status, code = ("ok" if proc.returncode == 0 else "failed"), proc.returncode
    except subprocess.TimeoutExpired:
        status, code = "timeout", None
    except OSError:
        status, code = "launch_failed", None
    elapsed = time.perf_counter_ns() - start
    artifact_sha, size = None, None
    if status == "ok":
        try:
            artifact_sha, size = artifact_info(dest, root)
        except (OSError, Invalid):
            status = "artifact_missing_or_invalid"
    return {"protocol": "forge.process-capture/1", "run_id": run_id,
            "command_sha256": sha(json_bytes(command)), "clock": "perf_counter_ns", "challenge": challenge,
            "elapsed_ns": elapsed, "status": status, "returncode": code,
            "artifact_sha256": artifact_sha, "artifact_bytes": size,
            "environment_observed": {"os": platform.system(), "release": platform.release(),
                                     "machine": platform.machine()},
            "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def store_receipt(receipt, directory):
    b = json_bytes(receipt)
    pin = sha(b)
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    path = d / (pin + ".json")
    try:
        with path.open("xb") as f:
            f.write(b)
    except FileExistsError:
        if read_bytes(path) != b:
            raise Invalid("content-address collision or corrupt receipt")
    return pin


def verify_captures(record, index, directory, challenge, issued_at):
    runs = [record["frontier"], *record["candidates"]]
    expected = {r["run_id"] for r in runs}
    if not isinstance(index, dict) or set(index) != expected:
        raise Invalid("one process capture is required for every run")
    for r in runs:
        pin = index[r["run_id"]]
        digest(pin)
        b = read_bytes(Path(directory) / (pin + ".json"))
        if sha(b) != pin:
            raise Invalid("capture digest mismatch")
        c = parse(b)
        fields(c, ("protocol", "run_id", "command_sha256", "clock", "elapsed_ns", "status",
                   "returncode", "artifact_sha256", "artifact_bytes", "environment_observed", "captured_at", "challenge"))
        digest(c["command_sha256"])
        fields(c["environment_observed"], ("os", "release", "machine"))
        for v in c["environment_observed"].values():
            string(v)
        string(c["captured_at"])
        if not STAMP.fullmatch(c["captured_at"]):
            raise Invalid("invalid capture time")
        try:
            captured = datetime.strptime(c["captured_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise Invalid("invalid capture time") from exc
        age = (issued_at - captured).total_seconds()
        if not -30 <= age <= 86400 or c["challenge"] != challenge:
            raise Invalid("stale capture or challenge mismatch")
        if (c["protocol"] != "forge.process-capture/1" or c["run_id"] != r["run_id"]
                or c["clock"] != "perf_counter_ns" or c["status"] != "ok" or c["returncode"] != 0
                or type(c["elapsed_ns"]) is not int or c["elapsed_ns"] <= 0
                or type(c["artifact_bytes"]) is not int or c["artifact_bytes"] < 0):
            raise Invalid("invalid or unsuccessful process capture")
        if c["artifact_sha256"] != r["artifact_sha256"] or c["artifact_bytes"] != r["size"]["artifact_bytes"]:
            raise Invalid("capture artifact does not match benchmark record")
        ms = c["elapsed_ns"] / 1e6
        if ms < max(r["timing"][k] for k in ("build_ms", "first_preview_ms", "verified_ms", "export_ms")):
            raise Invalid("stage time exceeds captured end-to-end wall time")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cwd", type=Path, required=True)
    ap.add_argument("--artifact", type=Path, required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--challenge", required=True)
    ap.add_argument("--receipts", type=Path, required=True)
    ap.add_argument("--timeout-seconds", type=float, default=600)
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    command = a.command[1:] if a.command[:1] == ["--"] else a.command
    try:
        r = capture(command, a.cwd, a.artifact, a.run_id, a.timeout_seconds, a.challenge)
        pin = store_receipt(r, a.receipts)
        print(json.dumps({"receipt_sha256": pin, "status": r["status"], "elapsed_ns": r["elapsed_ns"]}))
        return 0 if r["status"] == "ok" else 1
    except (Invalid, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

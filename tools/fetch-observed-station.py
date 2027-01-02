#!/usr/bin/env python3
"""Materialize a pinned CC-BY scan and CC0 set outside the checkout."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PINS = ROOT / "assets/observed-station-pins.json"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(url, expected, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "FORGE-asset-fetch/1"})
    with urllib.request.urlopen(req, timeout=180) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit or sha(raw) != expected:
        raise ValueError("asset changed or exceeded budget: " + url)
    return raw


def safe_path(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or ".." in p.parts or "\\" in name:
        raise ValueError("unsafe archive path")
    return p


def extract(raw, expected_archive, files, out):
    if sha(raw) != expected_archive:
        raise ValueError("archive hash mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        if len({e.filename for e in entries}) != len(entries):
            raise ValueError("duplicate archive member")
        for name, expected in files.items():
            rel = safe_path(name)
            entry = z.getinfo(name)
            if entry.is_dir() or (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("non-regular archive member")
            if entry.file_size > 100 * 1024**2:
                raise ValueError("member exceeds size budget")
            data = z.read(entry)
            if sha(data) != expected:
                raise ValueError("member hash mismatch: " + name)
            path = out.joinpath(*rel.parts)
            if not path.resolve().is_relative_to(out.resolve()):
                raise ValueError("destination escapes output")
            if any(p.is_symlink() for p in (path, *path.parents) if p != out.parent):
                raise ValueError("symlink destination")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if not path.is_file() or sha(path.read_bytes()) != expected:
                    raise ValueError("refusing to overwrite changed file")
            else:
                with path.open("xb") as f:
                    f.write(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scan-archive", type=Path)
    p.add_argument("--set-archive", type=Path)
    a = p.parse_args()
    out = a.out.resolve()
    if out.is_relative_to(ROOT):
        p.error("source assets must be outside the checkout")
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads(PINS.read_text())
    scan, stage = pins["scan"], pins["set"]
    scan_url = ("https://huggingface.co/datasets/" + scan["dataset"] + "/resolve/" +
                scan["revision"] + "/" + scan["archive_path"] + "?download=true")
    for entry, url, local, folder, limit in (
        (scan, scan_url, a.scan_archive, "scan", 100 * 1024**2),
        (stage, stage["url"], a.set_archive, "set", 300 * 1024**2),
    ):
        raw = local.read_bytes() if local else fetch(url, entry["archive_sha256"], limit)
        if len(raw) > limit:
            raise ValueError("archive exceeds size budget")
        extract(raw, entry["archive_sha256"], entry["files"], out / folder)
    print("Verified scan and set:", out)


if __name__ == "__main__":
    main()

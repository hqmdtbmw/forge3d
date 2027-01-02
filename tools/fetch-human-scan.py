#!/usr/bin/env python3
"""Fetch one explicitly licensed, hash-pinned source scan outside the checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PINS = json.loads((ROOT / "assets/human-scan-pins.json").read_text())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def extract(archive, destination):
    """Extract only named and verified members; never trust paths in the ZIP."""
    if digest(archive) != PINS["archive_sha256"]:
        raise ValueError("archive digest mismatch")
    with zipfile.ZipFile(archive) as z:
        names = [i.filename for i in z.infolist()]
        if len(names) != len(set(names)):
            raise ValueError("duplicate archive entries")
        for name, expected in PINS["files"].items():
            info = z.getinfo(name)
            if info.file_size > 80 * 1024 * 1024 or info.is_dir():
                raise ValueError("invalid member size")
            raw = z.read(name)
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError("member digest mismatch: " + name)
            path = destination / name
            if path.is_symlink():
                raise ValueError("linked destination")
            path.write_bytes(raw)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--archive", type=Path, help="use an already downloaded pinned archive")
    a = p.parse_args()
    out = a.out.resolve()
    if out.is_relative_to(ROOT):
        p.error("use a cache outside the repository")
    out.mkdir(parents=True, exist_ok=True)
    if a.archive:
        extract(a.archive, out)
    else:
        url = ("https://huggingface.co/datasets/" + PINS["repository"] + "/resolve/" +
               PINS["commit"] + "/" + PINS["archive_path"] + "?download=true")
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "scan.zip"
            with urllib.request.urlopen(url, timeout=120) as response, archive.open("wb") as f:
                total = 0
                for block in iter(lambda: response.read(1 << 20), b""):
                    total += len(block)
                    if total > 100 * 1024 * 1024:
                        raise ValueError("archive exceeds pinned download budget")
                    f.write(block)
            extract(archive, out)
    for name, expected in PINS["files"].items():
        print(name, digest(out / name), expected, flush=True)


if __name__ == "__main__":
    main()

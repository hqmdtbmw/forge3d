#!/usr/bin/env python3
"""Fetch the pinned CMU walking clip to an external cache, not a resale bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
PINS=json.loads((ROOT/"assets/cmu-walk-pins.json").read_text())

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();out=a.out.resolve()
    if out.is_relative_to(ROOT):p.error("use a cache outside the checkout")
    url=f"https://raw.githubusercontent.com/{PINS['repository']}/{PINS['commit']}/{PINS['path']}"
    with urllib.request.urlopen(url,timeout=60) as r:raw=r.read(2**20)
    if hashlib.sha256(raw).hexdigest()!=PINS["sha256"]:raise ValueError("CMU digest mismatch")
    out.mkdir(parents=True,exist_ok=True);dest=out/"07_01.bvh"
    if dest.is_symlink():raise ValueError("linked output")
    dest.write_bytes(raw);print(dest,PINS["sha256"])

if __name__=="__main__":main()

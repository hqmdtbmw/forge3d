#!/usr/bin/env python3
"""Fetch and verify the CC0 MakeHuman core assets outside the checkout."""
import argparse,hashlib,json,os,tempfile,urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()

def fetch(pins,out):
    p=json.loads(Path(pins).read_text());out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    if p.get("protocol")!="forge.makehuman-core-pins/1" or p.get("license")!="CC0-1.0":
        raise ValueError("unexpected source license")
    for name,entry in p["files"].items():
        if Path(name).name!=name or not entry["url"].startswith("https://raw.githubusercontent.com/makehumancommunity/makehuman/"):
            raise ValueError("invalid pinned path")
        dest=out/name
        if dest.exists() and digest(dest)==entry["sha256"]:continue
        fd,tmp=tempfile.mkstemp(dir=out);os.close(fd);tmp=Path(tmp)
        try:
            with urllib.request.urlopen(entry["url"],timeout=60) as response,tmp.open("wb") as f:
                size=0
                while True:
                    b=response.read(1<<20)
                    if not b:break
                    size+=len(b)
                    if size>8<<20:raise ValueError("asset exceeds pinned size budget")
                    f.write(b)
            if digest(tmp)!=entry["sha256"]:raise ValueError("asset hash mismatch: "+name)
            tmp.replace(dest)
        finally:tmp.unlink(missing_ok=True)
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    p.add_argument("--pins",type=Path,default=ROOT/"assets/makehuman-core-pins.json");a=p.parse_args()
    print(fetch(a.pins,a.out))

"""Fetch and verify the pinned, licensed Real Valley source closure."""
import argparse, concurrent.futures, hashlib, json, os
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"worlds/realvalley/asset-manifest.json"

def file_hash(path):
    h=hashlib.sha256();n=0
    with Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b);n+=len(b)
    return h.hexdigest(),n

def entries():
    m=json.loads(MANIFEST.read_text())
    if m["protocol"]!="forge.world-assets/1":raise ValueError("unknown asset manifest")
    return m["assets"]

def check(root):
    root=Path(root)
    for name,m in entries().items():
        p=root/name
        if not p.is_file() or file_hash(p)!=(m["sha256"],m["bytes"]):
            raise ValueError("missing or changed asset: "+name)

def fetch(root,workers=6):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    def one(item):
        name,m=item
        if Path(name).is_absolute() or ".." in Path(name).parts:raise ValueError("unsafe asset path")
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists() and file_hash(p)==(m["sha256"],m["bytes"]):return name
        tmp=p.with_suffix(p.suffix+".part")
        req=urllib.request.Request(m["url"],headers={"User-Agent":"iBOGin-Labs-FORGE/1.0"})
        try:
            with urllib.request.urlopen(req,timeout=120) as r,tmp.open("wb") as f:
                for b in iter(lambda:r.read(1024*1024),b""):f.write(b)
            if file_hash(tmp)!=(m["sha256"],m["bytes"]):raise ValueError("source changed: "+name)
            os.replace(tmp,p)
        finally:
            if tmp.exists():tmp.unlink()
        return name
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        for name in ex.map(one,entries().items()):print(name,flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--check",action="store_true")
    a=p.parse_args();check(a.root) if a.check else fetch(a.root)

if __name__=="__main__":main()

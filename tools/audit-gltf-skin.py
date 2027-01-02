#!/usr/bin/env python3
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.gltf_skin_audit import inspect

p=argparse.ArgumentParser();p.add_argument("--glb",type=Path,required=True)
p.add_argument("--out",type=Path,required=True);p.add_argument("--min-active",type=int,default=1)
a=p.parse_args()
if a.out.exists() or a.out.is_symlink() or not 1<=a.min_active<=32:raise ValueError("invalid output or threshold")
r=inspect(a.glb);r["source_sha256"]=hashlib.sha256(a.glb.read_bytes()).hexdigest()
r["required_max_active"]=a.min_active;r["passed"]=r["max_active"]>=a.min_active
a.out.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))
raise SystemExit(0 if r["passed"] else 2)

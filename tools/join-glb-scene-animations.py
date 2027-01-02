#!/usr/bin/env python3
"""Join disjoint channels exported from one scene; never join unrelated clips."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.glb_animation import convert,split
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--scene-export",action="store_true",required=True,help="confirm all clips came from one scene timeline")
p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
a=p.parse_args();convert(a.source,a.out)
doc,_=split(a.out.read_bytes())
print(json.dumps({"animations":len(doc["animations"]),"channels":len(doc["animations"][0]["channels"]),
                  "sha256":hashlib.sha256(a.out.read_bytes()).hexdigest()}))

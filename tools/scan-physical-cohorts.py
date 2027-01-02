#!/usr/bin/env python3
"""Assemble hash-bound optical candidates without attesting physical proof."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from forge.scan_physical_bundle import collect
p=argparse.ArgumentParser()
for n in ("station","evidence","out"):p.add_argument("--"+n,type=Path,required=True)
a=p.parse_args()
if a.out.exists():raise FileExistsError(a.out)
report=collect(a.station,a.evidence)
a.out.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps({k:v for k,v in report.items() if k!="cohorts"}))

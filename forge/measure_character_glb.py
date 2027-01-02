"""Measure decoded animated GLB parity on the pinned photo-seed study.

No rendered visual proof or physical timing is inferred from this CPU test.
"""
import argparse
import json
from pathlib import Path
import tempfile
import time

from .character_glb import encode
from .character_glb_verify import verify
from .measure_character_bindings import build
from .measure_image_seed import SOURCE_URL, SOURCE_SHA256


def measure(source):
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="forge-character-glb-") as td:
        graph,seed,_,_=build(source,Path(td))
        raw=encode(graph,"character","motion")
        result=verify(graph,"character","motion",raw,times=[0,.125,.25,.5,.75,.875,1])
        return {"protocol":"forge.character-glb-study/1","source_url":SOURCE_URL,
                "source_sha256":SOURCE_SHA256,
                "source":"NASA public-domain photo, manually outlined 32x32 crop",
                "geometry":{"vertices":seed["vertices"],"triangles":seed["triangles"],
                            "inferred_depth":True},
                "parity":result,"wall_seconds":time.perf_counter()-start,
                "realism":"FAIL","physical_timed_instant":"FAIL",
                "identity":"UNVERIFIED","frontier_comparator":"UNMEASURED",
                "scope":"One inferred photo surface, supplied two-joint rig. No garment fit, "
                        "anatomy or visual realism claim. Real Blender import is a separate test."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=measure(a.source)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    raise SystemExit(0 if result["parity"]["passed"] else 2)


if __name__=="__main__":main()

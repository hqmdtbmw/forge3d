"""Reproduce the CC0 Khronos SciFi Helmet static geometry import study."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time

from .gltf_seed import write_bundle,verify_bundle

COMMIT="6927e3f720516e33929f0361d564a2c075f4b3d2"
BASE="https://github.com/KhronosGroup/glTF-Sample-Assets/tree/"+COMMIT+"/Models/SciFiHelmet"
PIN={
 "SciFiHelmet.gltf":"4b9e64c5337ddaba5b44821d76786bcad3b5b78f877cf034ec6163dc8baca35a",
 "SciFiHelmet.bin":"6a7af42896359f8e0d9ba65260cbb7b1a1d36aa787439d3775a48aba1f9a25ba",
 "SciFiHelmet_Normal.png":"437c034b60900b503bb41be3328011ab3b7602c8454f8eebcab98929ea25fe99",
 "SciFiHelmet_MetallicRoughness.png":"f38f025af3201697679e2a04ba4cf01b4506e68ce4e0e0f09c268a7dfb80b2c3",
 "SciFiHelmet_BaseColor.png":"bda08dd029775ea0964d5721b779a639da091222eaa750233ba34e01e3eeace2",
 "SciFiHelmet_AmbientOcclusion.png":"95823e77b0a6e45308b53be4fdf1b7a7b6ac085c190dc1c5ef47097d0e35eb2f",
}


def measure(root):
    root=Path(root)
    for name,sha in PIN.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=sha:
            raise ValueError("pinned source hash mismatch: "+name)
    start=time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="forge-gltf-study-") as td:
        out=Path(td)/"bundle"
        evidence=write_bundle(root/"SciFiHelmet.gltf",root,out,allow_source_only=True)
        verified=verify_bundle(out)
        return {"protocol":"forge.gltf-seed-study/1","source":BASE,"license":"CC0-1.0",
                "source_commit":COMMIT,"source_sha256":PIN,
                "source_bytes":sum(x["bytes"] for x in evidence["source_files"].values()),
                "geometry_parity":evidence["geometry_parity"],"losses":evidence["losses"],
                "graph_hash":evidence["graph_hash"],"evidence_hash":evidence["evidence_hash"],
                "bundle_replay":verified,"wall_seconds":time.perf_counter()-start,
                "full_fidelity":"FAIL","realism":"FAIL","physical_timed_instant":"FAIL",
                "scope":"Real static source geometry; original PBR textures and vertex streams are "
                        "retained in the source bundle, not rendered or reconstructed by this adapter."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=measure(a.source_root)
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")


if __name__=="__main__":main()

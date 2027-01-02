"""Measure surface-frame transport on the pinned CC0 SciFi Helmet mesh.

The rigid pose is synthetic. This is a numerical differential test, not an
anatomical, visual-realism or physical-device proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import struct
import time

import numpy as np

from . import mesh_streams,skin_kernel,gltf_streams
from .dissection import DissectionJournal
from .measure_gltf_seed import PIN,BASE,COMMIT
from .scenegraph import digest


def measure(source):
    source=Path(source)
    for name,h in PIN.items():
        if hashlib.sha256((source/name).read_bytes()).hexdigest()!=h:
            raise ValueError("source hash mismatch: "+name)
    with tempfile.TemporaryDirectory(prefix="forge-skin-frames-") as td:
        j=DissectionJournal(Path(td)/"journal")
        graph,binding=gltf_streams.bind(source/"SciFiHelmet.gltf",source,j.blobs)
        geom=next(n for n in graph.nodes.values() if n.kind in ("mesh","surface")).spec()
        p=geom["params"];v=np.asarray(p["vertices"],float)
        # An independent analytic rigid transform, axis-angle Rodrigues.
        axis=np.array([1.,2.,3.]);axis/=np.linalg.norm(axis);angle=.73
        x,y,z=axis
        cross=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        rot=np.eye(3)+np.sin(angle)*cross+(1-np.cos(angle))*(cross@cross)
        posed=v@rot.T+[.3,-.2,.1]
        t=time.perf_counter();out=skin_kernel.transport_streams(geom,posed,j.blobs);elapsed=time.perf_counter()-t
        # Independently unpack the pinned glTF accessors, rather than trusting
        # the stream descriptors when reporting source frame defects.
        from .gltf_seed import _capture
        _,_,doc,buffers,_=_capture(source/"SciFiHelmet.gltf",source)
        attrs=doc["meshes"][0]["primitives"][0]["attributes"]
        source_parity={}
        for role,width in (("NORMAL",3),("TANGENT",4)):
            acc=doc["accessors"][attrs[role]];view=doc["bufferViews"][acc["bufferView"]]
            if acc["componentType"]!=5126 or acc.get("normalized") or "sparse" in acc:
                raise ValueError("study requires float source frame accessors")
            start=view.get("byteOffset",0)+acc.get("byteOffset",0)
            stride=view.get("byteStride",4*width);buf=buffers[view["buffer"]]
            direct=np.asarray([struct.unpack_from("<"+"f"*width,buf,start+i*stride)
                               for i in range(acc["count"])],dtype=float)
            stored=mesh_streams.read(role,p["streams"][role],j.blobs)
            source_parity[role]=float(np.max(np.abs(direct-stored)))
        stats={}
        for role in ("NORMAL","TANGENT"):
            before=mesh_streams.read(role,p["streams"][role],j.blobs)
            after=mesh_streams.read(role,out[role],j.blobs)
            expected=before[:,:3]@rot.T
            stats[role]={"max_vector_error":float(np.linalg.norm(after[:,:3]-expected,axis=1).max())}
            if role=="TANGENT":
                stats[role]["handedness_changes"]=int(np.count_nonzero(after[:,3]!=before[:,3]))
        n=mesh_streams.read("NORMAL",out["NORMAL"],j.blobs)
        t=mesh_streams.read("TANGENT",out["TANGENT"],j.blobs)[:,:3]
        orth=float(np.max(np.abs(np.sum(n*t,axis=1))))
        old_n=mesh_streams.read("NORMAL",p["streams"]["NORMAL"],j.blobs)
        old_t=mesh_streams.read("TANGENT",p["streams"]["TANGENT"],j.blobs)[:,:3]
        old_dot=np.sum(old_n*old_t,axis=1)
        dot_drift=float(np.max(np.abs(np.sum(n*t,axis=1)-old_dot)))
        uv_preserved=out.get("TEXCOORD_0")==p["streams"].get("TEXCOORD_0")
        negative=posed.copy();face=p["triangles"][0];negative[face[2]]=negative[face[1]]
        rejected=False
        try:skin_kernel.transport_streams(geom,negative,j.blobs)
        except ValueError:rejected=True
        passed=(all(x==0 for x in source_parity.values()) and
                all(s["max_vector_error"]<=2e-6 for s in stats.values()) and
                stats["TANGENT"]["handedness_changes"]==0 and dot_drift<=1e-6 and uv_preserved and rejected)
        result={"protocol":"forge.skin-frame-study/1","source":BASE,"source_commit":COMMIT,
                "source_sha256":PIN,"graph_hash":graph.source_hash,"binding_hash":binding["evidence_hash"],
                "vertices":len(v),"triangles":len(p["triangles"]),"pose":"synthetic rigid axis-angle",
                "frame_errors":stats,"source_accessor_max_error":source_parity,
                "source_abs_dot_p50_p95_p99":np.percentile(np.abs(old_dot),[50,95,99]).tolist(),
                "source_abs_dot_above_0_1":int(np.count_nonzero(np.abs(old_dot)>.1)),
                "max_normal_tangent_dot":orth,
                "source_max_normal_tangent_dot":float(np.max(np.abs(old_dot))),
                "max_normal_tangent_dot_drift":dot_drift,"uv_unchanged":uv_preserved,
                "collapsed_face_rejected":rejected,"local_transport_seconds":elapsed,
                "gates":{"max_vector_error":2e-6,"max_normal_tangent_dot_drift":1e-6},
                "passed":passed,"physical_timed_instant":"FAIL","realism":"FAIL",
                "frontier_comparator":"UNMEASURED",
                "scope":"Numerical frame transport on one static source mesh; no anatomical or visual proof."}
        result["evidence_hash"]=digest(result)
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--source-root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=measure(a.source_root)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    raise SystemExit(0 if r["passed"] else 2)


if __name__=="__main__":main()

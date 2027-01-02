"""Render the canonical world at its current time using its authored camera.

This adapter binds derived Blender projections to the source world revision.
It does not certify physical frame latency or artistic/real-world fidelity.
"""
from pathlib import Path
import tempfile

from . import blender_pbr
from .scenegraph import canonical,digest
from .world_runtime import evaluate_world


def render_world(graph,blobs,output,*,blender="blender",width,height,samples=16,timeout=300):
    ids=graph.world_ids()
    if not ids:raise ValueError("canonical world required")
    camera=graph.nodes[ids["camera"]]
    if "fov_deg" not in camera.spec()["params"]:
        raise ValueError("Z-up lens camera requires an explicit coordinate adapter")
    env=graph.nodes[ids["environment"]].spec()["params"]
    if set(env)!={"radiance"}:
        raise ValueError("physical sky requires a compatible environment backend")
    evaluated=evaluate_world(graph,blobs=blobs)
    dest=Path(output).absolute()
    if dest.exists():raise FileExistsError(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".forge-world-camera-",dir=dest.parent) as temp:
        result=Path(temp)/"render"
        receipt=blender_pbr.render(evaluated.projection,blobs,result,blender=blender,width=width,
                                   height=height,samples=samples,camera_mode="canonical",timeout=timeout)
        body={"protocol":"forge.world-camera-render/1","world_hash":graph.source_hash,
              "projection_hash":evaluated.projection.source_hash,
              "camera_id":camera.id,"camera_hash":camera.content_hash,
              "environment_hash":graph.nodes[ids["environment"]].content_hash,
              "world_time_seconds":evaluated.time_seconds,
              "render_receipt_hash":digest(receipt),"projection_check":receipt["camera_projection_check"],
              "lighting_mode":receipt["lighting_mode"],
              "physical_timed_instant":"FAIL","realism":"FAIL"}
        (result/"world-camera.json").write_bytes(canonical(dict(body,receipt_hash=digest(body))))
        if dest.exists():raise FileExistsError(dest)
        result.rename(dest)
    return dict(body,receipt_hash=digest(body))

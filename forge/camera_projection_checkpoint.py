"""Project camera-only cuts without re-evaluating unchanged world geometry.

The world and its executable projection are fully checked once. The only
permitted mutation is a camera cut produced by CameraCheckpoint; time, stage,
physics, animation and assets remain fixed. This is not a general world cache.
"""
from dataclasses import dataclass
import hashlib

from .fast_camera import CameraCheckpoint
from .scenegraph import CompiledGraph,canonical
from .world_runtime import evaluate_world


@dataclass(frozen=True)
class ProjectedCut:
    transaction: object
    projection: object
    work: dict


class CameraProjectionCheckpoint:
    def __init__(self,world,blobs):
        self.index=CameraCheckpoint(world)
        self.base_hash=self.index.base_hash
        evaluation=evaluate_world(self.index.graph,blobs=blobs)
        base=evaluation.projection
        if base.settings().get("camera")!=self.index.graph.scene_settings()["camera"]:
            raise ValueError("base projection camera mismatch")
        self.base_projection=base
        # This exact v1 source prefix contains the immutable projection geometry.
        prefix=b'{"nodes":['+b",".join(base.nodes[k]._spec for k in sorted(base.nodes))
        prefix+=b'],"outputs":'+canonical(list(base.outputs))+b',"settings":'
        self.prefix=hashlib.sha256(prefix);self.suffix=b',"version":1}'
        h=self.prefix.copy();h.update(base._settings);h.update(self.suffix)
        if h.hexdigest()!=base.source_hash:raise ValueError("projection checkpoint source mismatch")
        self.projection_source_bytes=len(prefix)+len(base._settings)+len(self.suffix)

    def cut(self,camera,*,expected_source_hash,parent_receipt=None):
        result,work=self.index.cut(camera,expected_source_hash=expected_source_hash,
                                   parent_receipt=parent_receipt)
        base=self.base_projection
        settings=base.settings();settings["camera"]=result.graph.scene_settings()["camera"]
        raw=canonical(settings);h=self.prefix.copy();h.update(raw);h.update(self.suffix)
        projection=CompiledGraph(base.nodes,base.order,base.outputs,h.hexdigest(),(),base.order,(),raw)
        return ProjectedCut(result,projection,dict(work,projection_source_bytes=self.projection_source_bytes,
                            projection_hash_bytes_updated=len(raw)+len(self.suffix),
                            projection_nodes_reused=len(base.nodes)))


def audit_projection(base,cut,blobs):
    from .kernel_transactions import replay
    receipt=cut.transaction.receipt
    clean=replay(base,[receipt],parent_receipt=receipt["parent_receipt"],
                 expected_head=receipt["receipt_hash"])
    candidate_world=cut.transaction.graph
    if (clean.source_hash!=candidate_world.source_hash or set(clean.nodes)!=set(candidate_world.nodes) or
        any(clean.nodes[k].content_hash!=candidate_world.nodes[k].content_hash for k in clean.nodes)):
        raise ValueError("cached camera world differs from full replay")
    full=evaluate_world(clean,blobs=blobs).projection
    candidate=cut.projection
    if (full.source_hash!=candidate.source_hash or set(full.nodes)!=set(candidate.nodes) or
        any(full.nodes[k].content_hash!=candidate.nodes[k].content_hash for k in full.nodes)):
        raise ValueError("cached camera projection differs from full world evaluation")
    return {"verified":True,"world_hash":clean.source_hash,"projection_hash":full.source_hash,
            "nodes":len(full.nodes)}

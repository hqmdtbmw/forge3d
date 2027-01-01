"""Hash-bound atomic patches on the canonical scene DAG.

Receipts establish integrity relative to an externally held head; they are not
signatures. Storage must compare-and-swap the current source hash on commit.
"""
from dataclasses import dataclass
import copy
from .scenegraph import compile_graph, digest
from .scenegraph_edits import apply_patches

PROTOCOL = "forge.kernel-transaction/1"


@dataclass(frozen=True)
class Commit:
    graph: object
    receipt: dict


def _verify_compilation(result):
    clean = compile_graph(result.document)
    if clean.source_hash != result.graph.source_hash or any(
        clean.nodes[k].content_hash != result.graph.nodes[k].content_hash for k in clean.nodes
    ):
        raise ValueError("incremental compilation differs from clean compilation")


def commit(graph, patches, *, expected_source_hash, parent_receipt=None):
    if parent_receipt is not None and (not isinstance(parent_receipt,str) or
            len(parent_receipt)!=64 or any(c not in "0123456789abcdef" for c in parent_receipt)):
        raise ValueError("invalid parent receipt hash")
    result = apply_patches(graph, patches, expected_source_hash=expected_source_hash)
    _verify_compilation(result)
    body = {"protocol":PROTOCOL, "base_hash":graph.source_hash,
            "parent_receipt":parent_receipt, "patches":copy.deepcopy(list(result.patches)),
            "result_hash":result.graph.source_hash}
    return Commit(result.graph, {**body, "receipt_hash":digest(body)})


def replay(graph, receipts, *, parent_receipt=None, expected_head=None):
    """Replay from a trusted base; reject tampering, gaps and reordered records."""
    current, parent = graph, parent_receipt
    for receipt in receipts:
        fields = {"protocol","base_hash","parent_receipt","patches","result_hash","receipt_hash"}
        if not isinstance(receipt,dict) or set(receipt)!=fields or receipt["protocol"]!=PROTOCOL:
            raise ValueError("invalid transaction receipt")
        body = {k:v for k,v in receipt.items() if k!="receipt_hash"}
        if digest(body)!=receipt["receipt_hash"]:
            raise ValueError("transaction receipt hash mismatch")
        if receipt["base_hash"]!=current.source_hash or receipt["parent_receipt"]!=parent:
            raise ValueError("transaction chain does not match current revision")
        result = commit(current, receipt["patches"], expected_source_hash=current.source_hash,
                        parent_receipt=parent)
        if result.receipt != receipt:
            raise ValueError("transaction result does not match receipt")
        current, parent = result.graph, receipt["receipt_hash"]
    if expected_head is not None and parent!=expected_head:
        raise ValueError("transaction head does not match external anchor")
    return current


def advance_world(graph, seconds=None, *, parent_receipt=None):
    ids=graph.world_ids()
    if not ids:
        raise ValueError("expected canonical world")
    from .semantic_domains import number
    if seconds is None:
        steps=[graph.nodes[k].spec()["params"]["step_seconds"] for k in graph.reachable()
               if graph.nodes[k].kind=="physics"]
        if not steps:
            raise ValueError("seconds required when world has no physics clock")
        seconds=min(steps)
    if not number(seconds) or seconds <= 0:
        raise ValueError("clock advance must be finite and positive")
    world=graph.outputs[0]
    now=graph.nodes[world].spec()["params"]["time_seconds"]
    return commit(graph,[{"op":"set","node":world,"path":["params","time_seconds"],
                          "value":now+seconds}],expected_source_hash=graph.source_hash,
                  parent_receipt=parent_receipt)


def camera_cut(graph, camera, *, parent_receipt=None):
    ids=graph.world_ids()
    if not ids:
        raise ValueError("expected canonical world")
    current=graph.nodes[ids["camera"]].spec()["params"]
    if not isinstance(camera,dict) or set(camera)!=set(current):
        raise ValueError("camera cut needs a complete camera in the same projection")
    patches=[{"op":"set","node":ids["camera"],"path":["params",k],"value":v}
             for k,v in camera.items()]
    return commit(graph,patches,expected_source_hash=graph.source_hash,parent_receipt=parent_receipt)


def zoom(graph, factor, *, parent_receipt=None):
    import math
    from .semantic_domains import number
    ids=graph.world_ids()
    if not ids or not number(factor) or factor <= 0:
        raise ValueError("expected canonical world and positive finite zoom factor")
    camera=graph.nodes[ids["camera"]].spec()["params"]
    if "lens_mm" in camera:
        camera["lens_mm"] = float(camera["lens_mm"])*float(factor)
    else:
        camera["fov_deg"]=math.degrees(2*math.atan(math.tan(math.radians(camera["fov_deg"])/2)/factor))
    return camera_cut(graph,camera,parent_receipt=parent_receipt)

"""Atomic, typed graph patches and dependency-verified incremental compilation."""
from __future__ import annotations

import copy
from dataclasses import dataclass
from .scenegraph import compile_graph


@dataclass(frozen=True)
class PatchResult:
    document: dict
    graph: object
    patches: tuple


def graph_document(graph):
    doc = {"version": 1, "nodes": [graph.nodes[k].spec() for k in sorted(graph.nodes)],
           "outputs": list(graph.outputs)}
    if graph.settings():
        doc["settings"] = graph.settings()
    return doc


def apply_patches(graph, patches, *, expected_source_hash):
    """Apply a whole patch batch or nothing; reject stale writers and bad DAGs.

    set: node + path ['params', field] or ['inputs']; add/remove: node + []
    (whole node), or node + ['inputs', index] (an ordered dependency).
    """
    if expected_source_hash != graph.source_hash:
        raise ValueError("stale graph patch: source hash changed")
    doc = graph_document(graph)
    nodes = {n["id"]: n for n in doc["nodes"]}
    batch = copy.deepcopy(list(patches))
    for p in batch:
        if not isinstance(p, dict) or not {"op", "node", "path"} <= p.keys():
            raise ValueError("patch requires op, node and path")
        op, key, path = p["op"], p["node"], p["path"]
        if op not in ("set", "add", "remove") or not isinstance(path, list):
            raise ValueError("invalid patch operation")
        if set(p) != ({"op", "node", "path"} if op == "remove" else {"op", "node", "path", "value"}):
            raise ValueError("unexpected or missing patch fields")
        if key == "$scene":
            if len(path) != 1 or path[0] not in ("camera","environment"):
                raise ValueError("unsupported scene setting path")
            settings = doc.setdefault("settings", {})
            if op == "set":
                settings[path[0]] = copy.deepcopy(p["value"])
            elif op == "remove" and path[0] in settings:
                del settings[path[0]]
            else:
                raise ValueError("invalid scene setting operation")
            continue
        if not path:
            if op == "add":
                value = p["value"]
                if key in nodes or not isinstance(value, dict) or value.get("id") != key:
                    raise ValueError("invalid new node")
                nodes[key] = copy.deepcopy(value)
            elif op == "remove" and key in nodes:
                del nodes[key]
            else:
                raise ValueError("node operation not supported")
        else:
            if key not in nodes:
                raise ValueError("unknown patch node")
            node = nodes[key]
            if op == "set" and len(path) == 2 and path[0] == "params" and path[1] in node["params"]:
                node["params"][path[1]] = copy.deepcopy(p["value"])
            elif op == "set" and path == ["inputs"]:
                node["inputs"] = copy.deepcopy(p["value"])
            elif len(path) == 2 and path[0] == "inputs" and type(path[1]) is int:
                i, refs = path[1], node["inputs"]
                if op == "add" and 0 <= i <= len(refs):
                    refs.insert(i, copy.deepcopy(p["value"]))
                elif op == "remove" and 0 <= i < len(refs):
                    refs.pop(i)
                else:
                    raise ValueError("invalid input patch")
            else:
                raise ValueError("unsupported patch path")
    for key,old in graph.nodes.items():
        if old.kind not in ("mesh","surface") or key not in nodes:continue
        before=old.spec()["params"];after=nodes[key]["params"]
        frames=set(before.get("streams",{})) & {"NORMAL","TANGENT"}
        if frames and any(before.get(k)!=after.get(k) for k in ("vertices","triangles","vertex_ids","face_ids")):
            if any(after.get("streams",{}).get(role) in (None,before["streams"][role]) for role in frames):
                raise ValueError("geometry edits require explicit normal/tangent stream rebind")
    doc["nodes"] = [nodes[k] for k in sorted(nodes)]
    compiled = compile_graph(doc, previous=graph)
    return PatchResult(doc, compiled, tuple(batch))

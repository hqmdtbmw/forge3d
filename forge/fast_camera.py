"""Verified-checkpoint camera transactions without re-parsing unrelated geometry.

A full clean compile seals the checkpoint once. A cut changes only camera
parameters, never graph topology or camera representation. The source SHA-256
is still the exact v1 canonical JSON hash: a cached prefix hash and immutable
suffix avoid re-serializing geometry, but the suffix must still be hashed.
"""
from __future__ import annotations
import hashlib
from types import MappingProxyType

from .kernel_transactions import Commit,replay
from .scenegraph import (CompiledGraph,CompiledNode,_build_artifact,_validate_spec,
                         canonical,compile_graph,digest)
from .scenegraph_edits import graph_document


class CameraCheckpoint:
    def __init__(self,graph):
        world=graph.world_ids()
        if not world:raise ValueError("canonical world required")
        # One full independent compile establishes the trusted executable base.
        clean=compile_graph(graph_document(graph))
        if clean.source_hash!=graph.source_hash or any(
            clean.nodes[k].content_hash!=graph.nodes[k].content_hash for k in clean.nodes):
            raise ValueError("checkpoint does not match clean compilation")
        self.graph=clean;self.camera=world["camera"];self.base_hash=clean.source_hash
        keys=sorted(clean.nodes);at=keys.index(self.camera)
        before=b'{"nodes":['
        if at:before+=b",".join(clean.nodes[k]._spec for k in keys[:at])+b","
        after=b"".join(b","+clean.nodes[k]._spec for k in keys[at+1:])
        after+=b'],"outputs":'+canonical(list(clean.outputs))
        if clean.settings():after+=b',"settings":'+clean._settings
        after+=b',"version":1}'
        self.prefix=hashlib.sha256(before);self.suffix=after
        full=self.prefix.copy();full.update(clean.nodes[self.camera]._spec);full.update(after)
        if full.hexdigest()!=clean.source_hash:raise ValueError("canonical source checkpoint mismatch")
        self.source_bytes=len(before)+len(clean.nodes[self.camera]._spec)+len(after)
        reverse={k:[] for k in keys}
        for k,n in clean.nodes.items():
            for parent in n.inputs:reverse[parent].append(k)
        changed=set();todo=[self.camera]
        while todo:
            k=todo.pop()
            if k not in changed:
                changed.add(k);todo.extend(reverse[k])
        if any(clean.nodes[k].kind not in ("camera","world","intelligence") for k in changed):
            raise ValueError("camera has unsupported dependent kind")
        self.affected=frozenset(changed)

    def cut(self,camera,*,expected_source_hash,parent_receipt=None):
        if expected_source_hash!=self.base_hash:raise ValueError("stale camera checkpoint")
        if parent_receipt is not None and (not isinstance(parent_receipt,str) or len(parent_receipt)!=64 or
                                           any(c not in "0123456789abcdef" for c in parent_receipt)):
            raise ValueError("invalid parent receipt hash")
        old=self.graph.nodes[self.camera].spec()
        if not isinstance(camera,dict) or set(camera)!=set(old["params"]):
            raise ValueError("camera representation must not change")
        # Normalize and copy; validation also rejects nonfinite JSON.
        import json
        new_camera=json.loads(canonical(camera))
        if new_camera==old["params"]:raise ValueError("camera cut has no effect")
        spec=dict(old,params=new_camera)
        _validate_spec(spec)  # edges/topology are unchanged from the sealed base
        nodes=dict(self.graph.nodes);rebuilt=[];hash_bytes=0
        for k in self.graph.order:
            if k not in self.affected:continue
            prior=nodes[k];s=spec if k==self.camera else prior.spec()
            body={"spec":s,"dependencies":[nodes[i].content_hash for i in s["inputs"]]}
            raw=canonical(body);hash_bytes+=len(raw);h=hashlib.sha256(raw).hexdigest()
            if h!=prior.content_hash:
                nodes[k]=CompiledNode(k,prior.kind,prior.inputs,h,canonical(s),_build_artifact(s,nodes))
                rebuilt.append(k)
        camera_bytes=nodes[self.camera]._spec
        h=self.prefix.copy();h.update(camera_bytes);h.update(self.suffix)
        source_hash=h.hexdigest()
        out=CompiledGraph(MappingProxyType(nodes),self.graph.order,self.graph.outputs,source_hash,
                          tuple(rebuilt),tuple(k for k in self.graph.order if k not in rebuilt),(),
                          self.graph._settings)
        patches=[{"op":"set","node":self.camera,"path":["params",k],"value":v}
                 for k,v in new_camera.items()]
        body={"protocol":"forge.kernel-transaction/1","base_hash":self.base_hash,
              "parent_receipt":parent_receipt,"patches":patches,"result_hash":source_hash}
        receipt=dict(body,receipt_hash=digest(body))
        stats={"checkpoint_source_bytes":self.source_bytes,"source_hash_bytes_updated":len(camera_bytes)+len(self.suffix),
               "node_hash_bytes":hash_bytes,"nodes_rehashed":len(self.affected),
               "nodes_rebuilt":len(rebuilt),"nodes_reused":len(out.reused)}
        return Commit(out,receipt),stats


def audit(base,result):
    """Independent full replay, not a fast-path or optical verification."""
    clean=replay(base,[result.receipt],parent_receipt=result.receipt["parent_receipt"],
                 expected_head=result.receipt["receipt_hash"])
    if (clean.source_hash!=result.graph.source_hash or set(clean.nodes)!=set(result.graph.nodes) or
        any(clean.nodes[k].content_hash!=result.graph.nodes[k].content_hash for k in clean.nodes)):
        raise ValueError("fast camera differs from clean replay")
    return {"verified":True,"source_hash":clean.source_hash,"nodes":len(clean.nodes)}

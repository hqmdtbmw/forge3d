"""Source-feature inventory and explicit, non-certifying target loss planning.

The OBJ scanner reads bytes once and does not open referenced files. It is a
feature inventory, not an OBJ parser or a fidelity validator. A target plan
never certifies an export: the target backend must produce and verify evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import BinaryIO, Mapping

from .scenegraph import CompiledGraph, compile_graph, digest

_FEATURE = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+\Z")
_SUPPORT = {"exact", "approximate", "unsupported"}
_FREEFORM = {"vp", "cstype", "deg", "bmat", "step", "curv", "curv2", "surf",
             "parm", "trim", "hole", "scrv", "sp", "end", "con"}
_LIMIT = 1_048_576


@dataclass(frozen=True)
class FeatureInventory:
    source_format: str
    source_sha256: str
    validation: str
    features: Mapping[str, int]
    unresolved_external: bool = False

    def __post_init__(self):
        if (not isinstance(self.source_sha256, str)
                or not re.fullmatch(r"[a-f0-9]{64}", self.source_sha256)):
            raise ValueError("invalid source SHA-256")
        if (not isinstance(self.source_format, str) or not self.source_format
                or type(self.unresolved_external) is not bool):
            raise ValueError("invalid inventory metadata")
        if self.validation not in ("scan_only", "compiled"):
            raise ValueError("invalid inventory validation state")
        copy = dict(self.features)
        if any(not isinstance(k, str) or not _FEATURE.fullmatch(k)
               or type(v) is not int or v < 1 for k, v in copy.items()):
            raise ValueError("invalid feature count")
        object.__setattr__(self, "features", MappingProxyType(copy))

    def to_dict(self):
        return dict(source_format=self.source_format, source_sha256=self.source_sha256,
                    validation=self.validation, features=dict(self.features),
                    unresolved_external=self.unresolved_external)

    def fingerprint(self):
        return digest(self.to_dict())


def scan_obj_stream(stream: BinaryIO) -> FeatureInventory:
    """Inventory a UTF-8 OBJ in bounded memory, without loading MTL/texture paths."""
    counts = Counter()
    sha = hashlib.sha256()
    continuation = b""
    line_no = 0
    while True:
        raw = stream.readline(_LIMIT + 1)
        if not raw:
            break
        line_no += 1
        sha.update(raw)
        if len(raw) > _LIMIT:
            raise ValueError(f"OBJ line {line_no} exceeds {_LIMIT} bytes")
        try:
            text = raw.decode("utf-8-sig" if line_no == 1 else "utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"OBJ line {line_no}: expected UTF-8") from exc
        part = text.split("#", 1)[0].strip()
        if part.endswith("\\"):
            counts["obj.line_continuation"] += 1
            continuation += (part[:-1] + " ").encode()
            if len(continuation) > _LIMIT:
                raise ValueError(f"OBJ logical line {line_no} exceeds {_LIMIT} bytes")
            continue
        if continuation:
            part = continuation.decode() + part
            continuation = b""
        if not part:
            continue
        tokens = part.split()
        op, args = tokens[0], tokens[1:]
        if op in ("v", "vt", "vn"):
            try:
                numeric = all(math.isfinite(float(x)) for x in args)
            except (ValueError, OverflowError):
                numeric = False
            if not numeric or (op == "vt" and not 1 <= len(args) <= 3) or (op == "vn" and len(args) != 3):
                counts[{"v": "obj.invalid_position", "vt": "obj.invalid_texcoord",
                        "vn": "obj.invalid_normal"}[op]] += 1
        if op == "v":
            counts["obj.positions"] += 1
            if len(args) == 4:
                counts["obj.position_w"] += 1
            elif len(args) in (6, 7):
                counts["obj.vertex_color"] += 1
            elif len(args) != 3:
                counts["obj.invalid_position_arity"] += 1
        elif op == "vt":
            counts["obj.texcoords"] += 1
        elif op == "vn":
            counts["obj.normals"] += 1
        elif op == "f":
            counts["obj.faces"] += 1
            if len(args) == 3:
                counts["obj.triangles"] += 1
            elif len(args) > 3:
                counts["obj.ngons"] += 1
            else:
                counts["obj.invalid_face"] += 1
            for ref in args:
                fields = ref.split("/")
                if len(fields) > 3 or not fields[0]:
                    counts["obj.invalid_face"] += 1
                    continue
                if len(fields) > 1 and fields[1]:
                    counts["obj.face_texcoords"] += 1
                if len(fields) > 2 and fields[2]:
                    counts["obj.face_normals"] += 1
                for field in fields:
                    if not field:
                        continue
                    try:
                        index = int(field)
                    except ValueError:
                        counts["obj.invalid_face"] += 1
                        continue
                    if index == 0:
                        counts["obj.invalid_face"] += 1
                    if index < 0:
                        counts["obj.relative_indices"] += 1
        elif op == "usemtl":
            counts["obj.material_assignments"] += 1
            if not args:
                counts["obj.invalid_material"] += 1
        elif op == "mtllib":
            counts["obj.material_libraries"] += 1
            if not args:
                counts["obj.invalid_material"] += 1
        elif op in ("o", "g"):
            counts["obj.groups"] += 1
        elif op == "s":
            counts["obj.smoothing"] += 1
        elif op == "l":
            counts["obj.lines"] += 1
        elif op == "p":
            counts["obj.points"] += 1
        elif op in _FREEFORM:
            counts["obj.freeform"] += 1
        else:
            counts["obj.unknown"] += 1
    if continuation:
        counts["obj.incomplete_continuation"] += 1
    return FeatureInventory("wavefront.obj", sha.hexdigest(), "scan_only",
                            dict(sorted(counts.items())), bool(counts["obj.material_libraries"]))


def scan_obj(data: bytes) -> FeatureInventory:
    return scan_obj_stream(io.BytesIO(data))


def inventory_graph(graph: CompiledGraph) -> FeatureInventory:
    """Count unique reachable semantic nodes, not expanded instance copies."""
    counts = Counter()
    for key in sorted(graph.reachable()):
        node = graph.nodes[key]
        if node.kind in ("sphere", "box", "cylinder", "plane"):
            counts["geometry." + node.kind] += 1
        elif node.kind in ("union", "intersection", "difference"):
            counts["geometry." + node.kind] += 1
        elif node.kind == "material":
            counts["material.diffuse"] += 1
        elif node.kind == "pbr_material":
            counts["material.pbr"] += 1
            for slot in node.spec()["params"]["slots"]:counts["material."+slot["role"]+"_texture"] += 1
        elif node.kind == "texture":
            counts["asset.texture"] += 1
        elif node.kind == "instance":
            counts["scene.instance"] += 1
            if any(node.spec()["params"]["translation"]):
                counts["transform.translation"] += 1
        elif node.kind == "group":
            counts["scene.group"] += 1
        elif node.kind == "layer":
            layer_type=node.spec()["params"]["type"].replace("-","_")
            counts["world.layer_"+layer_type] += 1
            for desc in node.spec()["params"]["payload"].values():
                if desc.get("storage")=="instance-scale-overlay/1":
                    counts["storage.instance_scale_overlay"] += 1
        elif node.kind in {"world","layer_set","composition"}:
            counts["world."+node.kind] += 1
        elif node.kind in {"body","garment","hair","accessory","character"}:
            counts["character."+node.kind] += 1
        elif node.kind == "rig":
            counts["animation.rig"] += 1
        elif node.kind == "motion":
            counts["animation.motion"] += 1
        elif node.kind == "physics":
            counts["physics.solver"] += 1
        elif node.kind == "intelligence":
            counts["agent.intelligence"] += 1
        elif node.kind == "camera":
            counts["scene.camera"] += 1
        elif node.kind == "environment":
            counts["scene.environment"] += 1
            if node.spec()["params"].get("model")=="nishita":
                counts["light.physical_sky"] += 1
        elif node.kind == "field":
            counts["field.procedural_fbm"] += 1
            counts["field.continuous_filter"] += 1
        elif node.kind == "detail_layer":
            counts["terrain.height_detail"] += 1
        else:
            raise ValueError("unclassified semantic node: "+node.kind)
    settings=graph.settings()
    if "camera" in settings:
        counts["scene.camera"] += 1
    if "environment" in settings:
        counts["scene.environment"] += 1
    return FeatureInventory("forge.semantic-graph/1", graph.source_hash, "compiled",
                            dict(sorted(counts.items())))


def plan_target(inventory: FeatureInventory, profile: dict, *, allow_approx=(),
                allow_drop=()) -> dict:
    """Produce a loss plan, never a fidelity certificate.

    Unknown support blocks. Approximation and omission require per-feature
    opt-in. External dependencies and malformed source require another pass.
    """
    if (not isinstance(profile, dict) or set(profile) != {"id", "capabilities"}
            or not isinstance(profile["id"], str) or not profile["id"]
            or not isinstance(profile["capabilities"], dict)):
        raise ValueError("profile requires id and capabilities")
    capabilities = profile["capabilities"]
    for feature, support in capabilities.items():
        if not isinstance(feature, str) or not _FEATURE.fullmatch(feature) or not isinstance(support, str) or support not in _SUPPORT:
            raise ValueError(f"invalid capability {feature!r}: {support!r}")
    approx, drop = set(allow_approx), set(allow_drop)
    if approx & drop:
        raise ValueError("a feature cannot be both approximated and dropped")
    if not (approx | drop) <= set(inventory.features):
        raise ValueError("loss policy references a feature absent from the inventory")
    entries = []
    for feature, count in sorted(inventory.features.items()):
        support = capabilities.get(feature, "unknown")
        if feature.startswith(("obj.invalid_", "obj.incomplete_")):
            decision, reason = "blocked", "malformed source requires validation"
        elif support == "exact":
            decision, reason = "planned_exact", "target declares support; verify after export"
        elif support == "approximate" and feature in approx:
            decision, reason = "planned_approximation", "explicit loss policy permits approximation"
        elif support == "unsupported" and feature in drop:
            decision, reason = "planned_omission", "explicit loss policy permits omission"
        else:
            decision, reason = "blocked", "no verified support or permitted loss policy"
        entries.append(dict(feature=feature, count=count, support=support,
                            decision=decision, reason=reason))
    blockers = [e["feature"] for e in entries if e["decision"] == "blocked"]
    if inventory.unresolved_external:
        blockers.append("external_resources_unresolved")
    if not entries:
        blockers.append("empty_inventory")
    return {"protocol": "forge.loss-plan/0", "source_sha256": inventory.source_sha256,
            "inventory_sha256": inventory.fingerprint(), "source_format": inventory.source_format,
            "source_validation": inventory.validation, "target_id": profile["id"],
            "target_profile_sha256": digest(profile), "entries": entries, "blockers": blockers,
            "status": "blocked" if blockers else "planned", "certified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=("obj", "scene"))
    parser.add_argument("source", type=Path)
    parser.add_argument("--target", type=Path, help="JSON target capability profile")
    parser.add_argument("--allow-approx", action="append", default=[])
    parser.add_argument("--allow-drop", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        if args.format == "obj":
            with args.source.open("rb") as stream:
                inv = scan_obj_stream(stream)
        else:
            inv = inventory_graph(compile_graph(args.source.read_text(encoding="utf-8")))
        if args.target:
            result = plan_target(inv, json.loads(args.target.read_text(encoding="utf-8")),
                                 allow_approx=args.allow_approx, allow_drop=args.allow_drop)
        else:
            if args.allow_approx or args.allow_drop:
                raise ValueError("loss policies require a target profile")
            result = inv.to_dict()
        print(json.dumps(result, indent=2))
        return 1 if result.get("status") == "blocked" else 0
    except (ValueError, OSError) as exc:
        parser.exit(2, f"features: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())

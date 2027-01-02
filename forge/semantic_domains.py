"""Typed world domains for the *same* executable scene DAG.

These are declarative semantic bindings, not alternate simulation/render stores.
A runtime must explicitly advertise which bindings it can execute.
"""
from dataclasses import dataclass
import math
import re

KINDS = frozenset({"world", "camera", "environment", "rig", "motion", "body",
                   "garment", "hair", "accessory", "character", "physics", "intelligence", "layer", "layer_set", "composition", "field", "detail_layer",
                   "skin", "pattern"})
PARTS = frozenset({"body", "garment", "hair", "accessory"})
EXTRAS = frozenset({"character", "motion", "physics", "intelligence"})
LAYER_PAYLOAD = {
    "source-closure": (), "pbr-material-bindings": (), "heightfield": ("height","original_height"),
    "indexed-water-surface": ("water","water_vertices","water_faces"), "land-cover": ("forest",),
    "vegetation-instances": ("trees",), "rock-instances": ("rocks",),
}
SKY_FIELDS = {"model","altitude_m","sun_elevation_deg","sun_rotation_deg",
              "sun_angular_diameter_deg","sun_strength","sky_strength",
              "air_density","dust_density","ozone_density"}
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.:/-]{0,127}\Z")


@dataclass(frozen=True)
class DomainArtifact:
    id: str
    kind: str
    inputs: tuple[str, ...]


def fields(x, keys, where):
    if not isinstance(x, dict) or set(x) != set(keys):
        raise ValueError(f"{where}: expected fields {sorted(keys)}")


def number(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def name(x, where):
    if not isinstance(x, str) or not _NAME.fullmatch(x):
        raise ValueError(f"{where}: invalid identifier")


def vec(x, n, where):
    if not isinstance(x, list) or len(x) != n or not all(number(v) for v in x):
        raise ValueError(f"{where}: expected {n} finite numbers")


def quat(x, where):
    vec(x, 4, where)
    if abs(sum(v*v for v in x) - 1.) > 1e-6:
        raise ValueError(f"{where}: rotation must be a unit quaternion [x,y,z,w]")


def validate_spec(n, validate_camera):
    kind, p, key = n["kind"], n["params"], n["id"]
    if kind == "camera":
        if "lens_mm" in p:
            fields(p, {"position","look_at","lens_mm"}, key)
            vec(p["position"],3,key); vec(p["look_at"],3,key)
            if p["position"]==p["look_at"] or not number(p["lens_mm"]) or not 1<=p["lens_mm"]<=2000:
                raise ValueError(f"{key}: invalid Z-up lens camera")
        else:
            validate_camera({"camera": p})
    elif kind == "environment":
        if p.get("model")=="nishita":
            fields(p,SKY_FIELDS,key)
            if any(not number(p[k]) for k in SKY_FIELDS-{"model"}):
                raise ValueError(f"{key}: invalid physical sky")
            if not -90<=p["sun_elevation_deg"]<=90 or any(p[k]<0 for k in
                ("sun_angular_diameter_deg","sun_strength","sky_strength","air_density","dust_density","ozone_density")):
                raise ValueError(f"{key}: invalid physical sky parameters")
        else:
            fields(p, {"radiance"}, key)
            vec(p["radiance"], 3, key)
            if min(p["radiance"]) < 0:
                raise ValueError(f"{key}: negative radiance")
    elif kind == "rig":
        fields(p, {"joints","fit"} if "fit" in p else {"joints"}, key)
        if not isinstance(p["joints"], list) or not p["joints"]:
            raise ValueError(f"{key}: rig needs joints")
        seen = set()
        for joint in p["joints"]:
            fields(joint, {"id", "parent", "translation", "rotation"}, key)
            name(joint["id"], key)
            if joint["id"] in seen or (joint["parent"] is not None and
                    (not isinstance(joint["parent"],str) or joint["parent"] not in seen)):
                raise ValueError(f"{key}: joints must be unique and parent-first")
            vec(joint["translation"], 3, key)
            quat(joint["rotation"], key)
            seen.add(joint["id"])
        if "fit" in p:
            from .rig_fit import validate_fit
            validate_fit(p)
    elif kind == "skin":
        from .skin_kernel import validate_params
        validate_params(p,key)
    elif kind == "pattern":
        from .garment_pattern import validate
        validate(p,key)
    elif kind == "motion":
        fields(p, {"duration", "tracks"}, key)
        if not number(p["duration"]) or p["duration"] <= 0:
            raise ValueError(f"{key}: duration must be positive")
        if not isinstance(p["tracks"], list) or not p["tracks"]:
            raise ValueError(f"{key}: motion needs tracks")
        seen = set()
        for track in p["tracks"]:
            fields(track, {"joint", "keys"}, key)
            name(track["joint"], key)
            if track["joint"] in seen:
                raise ValueError(f"{key}: duplicate joint track")
            seen.add(track["joint"])
            if not isinstance(track["keys"], list) or not track["keys"]:
                raise ValueError(f"{key}: track needs keys")
            last = -1.
            for frame in track["keys"]:
                fields(frame, {"time", "translation", "rotation"}, key)
                t = frame["time"]
                if not number(t) or not 0 <= t <= p["duration"] or t <= last:
                    raise ValueError(f"{key}: keys must be strictly ordered within duration")
                vec(frame["translation"], 3, key)
                quat(frame["rotation"], key)
                last = t
    elif kind == "world":
        fields(p, {"time_seconds","legacy_attributes"} if "legacy_attributes" in p else {"time_seconds"}, key)
        if "legacy_attributes" in p:
            a=p["legacy_attributes"]
            fields(a,{"name","seed","coordinate_system","instance_columns"},key)
            if not isinstance(a["name"],str) or type(a["seed"]) is not int or not isinstance(a["coordinate_system"],str) or not isinstance(a["instance_columns"],list) or any(not isinstance(x,str) for x in a["instance_columns"]):
                raise ValueError(f"{key}: invalid imported world metadata")
        if not number(p["time_seconds"]) or p["time_seconds"] < 0:
            raise ValueError(f"{key}: time_seconds must be nonnegative")
    elif kind == "layer":
        fields(p,{"type","payload","attributes"},key)
        if p["type"] not in LAYER_PAYLOAD or not isinstance(p["payload"],dict):
            raise ValueError(f"{key}: invalid typed layer payload")
        expected=set(LAYER_PAYLOAD[p["type"]])
        if p["type"]=="vegetation-instances":
            choices={"trees","grass","ferns","young","broadleaf"}
            if len(p["payload"])!=1 or not set(p["payload"])<=choices:
                raise ValueError(f"{key}: invalid vegetation payload")
        elif set(p["payload"])!=expected:
            raise ValueError(f"{key}: invalid typed layer payload")
        if not isinstance(p["attributes"],dict):
            raise ValueError(f"{key}: invalid layer attributes")
        import json
        json.dumps(p["attributes"],allow_nan=False)
        for payload_name, desc in p["payload"].items():
            if not isinstance(desc,dict):
                raise ValueError(f"{key}: invalid array descriptor")
            keys={"object","bytes","dtype","shape"}
            if "storage" in desc:
                keys.add("storage")
                overlay = (desc["storage"]=="instance-scale-overlay/1" and
                           p["type"] in {"vegetation-instances","rock-instances"})
                tiles = (desc["storage"]=="height-tiles/1" and
                         p["type"]=="heightfield" and payload_name=="height")
                tree_height = (desc["storage"]=="height-tiles/2" and
                               p["type"]=="heightfield" and payload_name=="height")
                tree_instances = (desc["storage"]=="instance-pages/1" and
                                  p["type"] in {"vegetation-instances","rock-instances"})
                if not (overlay or tiles or tree_height or tree_instances):
                    raise ValueError(f"{key}: unsupported array storage")
            fields(desc,keys,key)
            if (not isinstance(desc["object"],str) or not re.fullmatch(r"[0-9a-f]{64}",desc["object"])
                or type(desc["bytes"]) is not int or desc["bytes"]<=0
                or not isinstance(desc["dtype"],str) or not re.fullmatch(r"[<|>][fiu b][0-9]+".replace(" ",""),desc["dtype"])
                or not isinstance(desc["shape"],list) or not desc["shape"]
                or any(type(x) is not int or x<0 for x in desc["shape"])):
                raise ValueError(f"{key}: invalid content-addressed array descriptor")
            if "storage" in desc:
                if (len(desc["shape"])!=2 or desc["dtype"] not in {"<f4",">f4","<f8",">f8"}
                    or (desc["storage"]=="instance-scale-overlay/1" and desc["shape"][1]!=7)
                    or (desc["storage"] in {"height-tiles/1","height-tiles/2"} and min(desc["shape"])<2)
                    or (desc["storage"]=="instance-pages/1" and desc["shape"][1]!=7)):
                    raise ValueError(f"{key}: invalid stored array shape or dtype")
    elif kind == "field":
        from .multiscale import validate_field_params
        validate_field_params(p,key)
    elif kind == "detail_layer":
        fields(p,{"mode","units"},key)
        if p!={"mode":"add-height","units":"metres"}:
            raise ValueError(f"{key}: unsupported detail operation")
    elif kind == "composition":
        fields(p,{"coordinates"},key)
        if p["coordinates"]!="z-up-metres":
            raise ValueError(f"{key}: composition requires explicit Z-up metres")
    elif kind == "layer_set":
        fields(p,{"format"},key)
        if p["format"]!="forge.world-graph/1":
            raise ValueError(f"{key}: unsupported layer format")
    elif kind == "physics":
        fields(p, {"solver", "gravity", "step_seconds", "bodies"}, key)
        name(p["solver"], key)
        vec(p["gravity"], 3, key)
        if not number(p["step_seconds"]) or p["step_seconds"] <= 0:
            raise ValueError(f"{key}: step_seconds must be positive")
        if not isinstance(p["bodies"],dict) or not p["bodies"]:
            raise ValueError(f"{key}: bodies must map instance IDs to initial conditions")
        for ident,body in p["bodies"].items():
            name(ident,key)
            fields(body,{"velocity","restitution"},key)
            vec(body["velocity"],3,key)
            if not number(body["restitution"]) or not 0 <= body["restitution"] < 1:
                raise ValueError(f"{key}: restitution must be in [0,1)")
    elif kind == "intelligence":
        fields(p, {"role", "objectives"}, key)
        name(p["role"], key)
        if (not isinstance(p["objectives"], list) or not p["objectives"] or
            any(not isinstance(x, str) or not x.strip() for x in p["objectives"])):
            raise ValueError(f"{key}: expected nonempty objective strings")
    else:
        fields(p, set(), key)


def validate_edges(n, specs):
    kind, refs, key = n["kind"], n["inputs"], n["id"]
    kinds = [specs[r]["kind"] for r in refs]
    if len(refs) != len(set(refs)):
        raise ValueError(f"{key}: duplicate domain input")
    if kind == "camera":
        ok = kinds == ["layer"] if "lens_mm" in n["params"] else not refs
    elif kind == "environment":
        ok = kinds == ["layer"] if n["params"].get("model")=="nishita" else not refs
    elif kind == "skin":
        ok = kinds == ["instance","rig"]
        if ok:
            from .skin_kernel import validate_binding
            validate_binding(n,specs)
    elif kind == "pattern":
        ok = kinds == ["surface"]
        if ok:
            from .garment_pattern import bind
            bind(n["params"],specs[refs[0]])
    elif kind == "rig":
        ok = not refs
    elif kind == "layer":
        ok = all(k=="layer" for k in kinds)
    elif kind == "layer_set":
        ok = bool(kinds) and all(k=="layer" for k in kinds)
    elif kind == "field":
        ok = not refs
    elif kind == "detail_layer":
        ok = kinds == ["layer","field"]
        if ok and specs[refs[0]]["params"]["type"]!="heightfield":
            raise ValueError(f"{key}: height detail requires a heightfield layer")
    elif kind == "composition":
        ok = (len(kinds)>=2 and "layer_set" in kinds and
              any(k in {"group","instance","detail_layer"} for k in kinds) and
              all(k in {"layer_set","group","instance","detail_layer"} for k in kinds))
    elif kind == "motion":
        ok = kinds == ["rig"]
        if ok:
            joints = {j["id"] for j in specs[refs[0]]["params"]["joints"]}
            if any(t["joint"] not in joints for t in n["params"]["tracks"]):
                raise ValueError(f"{key}: motion references an unknown rig joint")
    elif kind in PARTS:
        ok = (len(kinds)>=2 and kinds[:2]==["instance","rig"]
              and kinds[2:] in ([],["skin"],["pattern"],["skin","pattern"])
              and ("pattern" not in kinds or kind=="garment"))
        if ok:
            for ref,k in zip(refs[2:],kinds[2:]):
                if k=="skin" and specs[ref]["inputs"]!=refs[:2]:
                    raise ValueError(f"{key}: skin must bind this instance and rig")
                if k=="pattern" and specs[ref]["inputs"]!=[specs[refs[0]]["inputs"][0]]:
                    raise ValueError(f"{key}: pattern must bind this garment surface")
    elif kind == "character":
        ok = bool(kinds) and kinds[0] == "body" and all(
            k in (PARTS - {"body"}) | {"motion"} for k in kinds[1:])
        if ok:
            if any((not 2<=len(specs[r]["inputs"])<=4) if k in PARTS
                   else len(specs[r]["inputs"])!=1 for r,k in zip(refs,kinds)):
                raise ValueError(f"{key}: invalid part or motion binding")
            rig = specs[refs[0]]["inputs"][1]
            pieces = []
            for ref, k in zip(refs, kinds):
                child = specs[ref]
                if k in PARTS:
                    pieces.append(child["inputs"][0])
                    if child["inputs"][1] != rig:
                        raise ValueError(f"{key}: part uses a different rig")
                elif child["inputs"] != [rig]:
                    raise ValueError(f"{key}: motion uses a different rig")
            if len(set(pieces)) != len(pieces):
                raise ValueError(f"{key}: body and garments must be separate instances")
    elif kind == "physics":
        ok = bool(kinds) and all(k == "instance" for k in kinds)
        if ok and not set(n["params"]["bodies"]) <= set(refs):
            raise ValueError(f"{key}: body conditions must refer to physics inputs")
    elif kind == "intelligence":
        ok = all(k != "world" for k in kinds)
    elif kind == "world":
        ok = (len(kinds) >= 3 and kinds[0] in {"group", "instance", "layer_set", "composition"} and
              kinds[1:3] == ["camera", "environment"] and all(k in EXTRAS for k in kinds[3:]))
    else:
        ok = False
    if not ok:
        raise ValueError(f"{key}: invalid {kind} inputs {kinds}")


def validate_worlds(specs, outputs, settings):
    worlds = [key for key, n in specs.items() if n["kind"] == "world"]
    if not worlds:
        if any(n["kind"] in KINDS for n in specs.values()):
            raise ValueError("domain nodes require a canonical world output")
        return
    if len(worlds) != 1 or outputs != worlds or settings:
        raise ValueError("a world must be the sole output and cannot duplicate legacy settings")
    world = specs[worlds[0]]
    reachable, todo = set(), list(worlds)
    while todo:
        key = todo.pop()
        if key not in reachable:
            reachable.add(key)
            todo.extend(specs[key]["inputs"])
    orphan_domains = [k for k,n in specs.items() if n["kind"] in KINDS and k not in reachable]
    if orphan_domains:
        raise ValueError(f"unbound domain nodes: {sorted(orphan_domains)[:8]}")
    pending = [world["inputs"][0]]
    seen, instances = set(), set()
    while pending:
        key = pending.pop()
        if key in seen:
            continue
        seen.add(key)
        n = specs[key]
        if n["kind"] == "instance":
            instances.add(key)
        elif n["kind"] in {"group","composition"}:
            pending.extend(n["inputs"])
    stage=specs[world["inputs"][0]]
    if stage["kind"]=="composition":
        layer_nodes=set()
        for child in stage["inputs"]:
            if specs[child]["kind"]=="layer_set":
                pending_layers=[child]
                while pending_layers:
                    layer=pending_layers.pop()
                    if layer not in layer_nodes:
                        layer_nodes.add(layer);pending_layers.extend(specs[layer]["inputs"])
        targets=set()
        for child in stage["inputs"]:
            if specs[child]["kind"]=="detail_layer":
                target=specs[child]["inputs"][0]
                if target not in layer_nodes or target in targets:
                    raise ValueError("detail layer must target one existing base layer exactly once")
                targets.add(target)
        if ("lens_mm" not in specs[world["inputs"][1]]["params"] or
            specs[world["inputs"][2]]["params"].get("model")!="nishita"):
            raise ValueError("Z-up composition requires the physical Z-up camera and sky")
    owned, rigs, simulated = set(), set(), set()
    extras = world["inputs"][3:]
    for key in reachable:
        if specs[key]["kind"] in {"character","physics"} and key not in extras:
            raise ValueError(f"{key}: character and physics must be direct world bindings")
    for key in extras:
        n = specs[key]
        if n["kind"] == "character":
            for part_id in n["inputs"]:
                part = specs[part_id]
                if part["kind"] in PARTS:
                    instance, rig = part["inputs"][:2]
                    if instance not in instances or instance in owned:
                        raise ValueError(f"{key}: missing or multiply owned stage instance {instance}")
                    owned.add(instance)
                    rigs.add(rig)
        elif n["kind"] == "physics":
            if not set(n["inputs"]) <= instances:
                raise ValueError(f"{key}: physics references an instance outside the stage")
            bodies = set(n["params"]["bodies"])
            if bodies & simulated:
                raise ValueError(f"{key}: multiple physics owners for an instance")
            simulated.update(bodies)
    for key in extras:
        n = specs[key]
        if n["kind"] == "character":
            part_nodes=[specs[p] for p in n["inputs"] if specs[p]["kind"] in PARTS]
            if part_nodes:
                origin=specs[part_nodes[0]["inputs"][0]]["params"]["translation"]
                for part in part_nodes:
                    if any(specs[x]["kind"]=="skin" for x in part["inputs"][2:]) and (
                            specs[part["inputs"][0]]["params"]["translation"]!=origin):
                        raise ValueError(f"{key}: skinned parts must share the character frame")
            parts=[specs[p]["inputs"][0] for p in n["inputs"] if specs[p]["kind"] in PARTS]
            if parts and parts[0] in simulated and any(p in simulated for p in parts[1:]):
                raise ValueError(f"{key}: attached parts cannot have independent physics owners")
        if n["kind"] == "motion" and n["inputs"][0] not in rigs:
            raise ValueError(f"{key}: world motion has no character rig")


def sample_motion(graph, motion_id, time):
    """Sample local joint poses; does not claim skin deformation or simulation."""
    node = graph.nodes[motion_id]
    if node.kind != "motion" or not number(time):
        raise ValueError("expected a motion node and finite time")
    spec = node.spec()
    p = spec["params"]
    rig = graph.nodes[node.inputs[0]].spec()["params"]["joints"]
    t = min(max(time, 0.), p["duration"])
    pose = {j["id"]: {"translation": list(j["translation"]), "rotation": list(j["rotation"])}
            for j in rig}
    def slerp(a, b, u):
        dot = sum(x*y for x,y in zip(a,b))
        if dot < 0:
            b, dot = [-v for v in b], -dot
        dot = min(1., max(-1., dot))
        if dot > .9995:
            q = [x+u*(y-x) for x,y in zip(a,b)]
        else:
            theta = math.acos(dot)
            q = [(math.sin((1-u)*theta)*x + math.sin(u*theta)*y)/math.sin(theta)
                 for x,y in zip(a,b)]
        norm = math.sqrt(sum(v*v for v in q))
        return [v/norm for v in q]
    for track in p["tracks"]:
        keys = track["keys"]
        if t <= keys[0]["time"]:
            a = b = keys[0]; u = 0.
        elif t >= keys[-1]["time"]:
            a = b = keys[-1]; u = 0.
        else:
            for a,b in zip(keys,keys[1:]):
                if a["time"] <= t <= b["time"]:
                    break
            u = (t-a["time"])/(b["time"]-a["time"])
        pose[track["joint"]] = {
            "translation": [x+u*(y-x) for x,y in zip(a["translation"],b["translation"])],
            "rotation": slerp(a["rotation"],b["rotation"],u)}
    return pose

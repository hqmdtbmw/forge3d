"""Deterministic world-time projection using the existing contact solver.

The source graph owns initial conditions and time. Projections are disposable
render inputs, never a second editable source. Unsupported physics or skinning
fails closed instead of silently showing a frozen or fabricated world.
"""
from dataclasses import dataclass, field
from .scenegraph import compile_graph
from .semantic_domains import sample_motion


@dataclass(frozen=True)
class WorldEvaluation:
    source_hash: str
    projection: object
    time_seconds: float
    poses: dict
    deformed_parts: dict = field(default_factory=dict)


def _stage_nodes(graph, stage):
    todo, seen = [stage], set()
    while todo:
        key = todo.pop()
        if key not in seen:
            seen.add(key)
            todo.extend(graph.nodes[key].inputs)
    return seen


def evaluate_world(graph, *, strict=True, blobs=None):
    """Project the world at its canonical clock time.

    The v1 executable contact capability is one sphere and one horizontal plane
    per solver binding. Bound mesh/surface parts use linear-blend skinning.
    Unbound moving parts fail in strict mode; cloth dynamics are not implied.
    """
    ids = graph.world_ids()
    if ids is None:
        raise ValueError("expected a canonical world output")
    world = graph.nodes[graph.outputs[0]].spec()
    time = world["params"]["time_seconds"]
    nodes = {key: graph.nodes[key].spec() for key in _stage_nodes(graph, ids["stage"])}
    extras = set()
    todo = list(ids["bindings"])
    while todo:
        key = todo.pop()
        if key not in extras:
            extras.add(key)
            todo.extend(graph.nodes[key].inputs)
    poses = {key: sample_motion(graph, key, time) for key in sorted(extras)
             if graph.nodes[key].kind == "motion"}
    motions={}
    for key in poses:
        rig=graph.nodes[key].inputs[0]
        if rig in motions:
            raise ValueError(f"{rig}: multiple active motions need an explicit blend")
        motions[rig]=key
    deformed={}
    from .skin_kernel import deform,transport_streams
    from .scenegraph import digest
    for key in sorted(extras):
        char=graph.nodes[key]
        if char.kind!="character":continue
        for part_id in char.inputs:
            part=graph.nodes[part_id]
            if part.kind not in {"body","garment","hair","accessory"}:continue
            instance,rig=part.inputs[:2]
            if rig not in motions:continue
            skin=next((x for x in part.inputs[2:] if graph.nodes[x].kind=="skin"),None)
            if skin is None:
                if strict:raise ValueError(f"{part_id}: motion sampled but skin deformation is not implemented for an unbound part")
                continue
            source_geom=graph.nodes[instance].inputs[0]
            if source_geom not in nodes:raise ValueError("skinned part is outside the stage")
            derived="skinpose."+digest({"skin":skin,"motion":motions[rig],"time":time})[:24]
            if derived in graph.nodes or derived in nodes:raise ValueError("derived skin identity collision")
            geom=graph.nodes[source_geom].spec()
            geom["id"]=derived
            positions=deform(graph,skin,poses[motions[rig]])
            if "streams" in geom["params"]:
                geom["params"]["streams"]=transport_streams(geom,positions,blobs)
            geom["params"]["vertices"]=positions
            nodes[derived]=geom
            nodes[instance]["inputs"][0]=derived
            deformed[part_id]={"source_geometry":source_geom,"projected_geometry":derived,
                               "skin":skin,"motion":motions[rig]}
    attachments = {}
    for key in extras:
        node=graph.nodes[key]
        if node.kind=="character":
            part_instances=[graph.nodes[p].inputs[0] for p in node.inputs
                            if graph.nodes[p].kind in {"body","garment","hair","accessory"}]
            attachments[part_instances[0]]=part_instances[1:]
    for key in sorted(extras):
        node = graph.nodes[key]
        if node.kind != "physics":
            continue
        p = node.spec()["params"]
        if p["solver"] != "contact.event-driven.sphere-plane.v1":
            raise ValueError(f"{key}: unsupported executable solver {p['solver']}")
        gravity = p["gravity"]
        if gravity[0] != 0 or gravity[2] != 0 or gravity[1] >= 0:
            raise ValueError(f"{key}: contact solver requires downward Y gravity")
        bodies = p["bodies"]
        if len(bodies) != 1:
            raise ValueError(f"{key}: contact solver supports one sphere per binding")
        body_id = next(iter(bodies))
        other = [i for i in node.inputs if i != body_id]
        if len(other) != 1:
            raise ValueError(f"{key}: contact solver needs one ground plane")
        body = graph.nodes[body_id].artifact
        floor = graph.nodes[other[0]].artifact
        sphere = graph.nodes[body.geometry_id]
        plane = graph.nodes[floor.geometry_id]
        if sphere.kind != "sphere" or plane.kind != "plane":
            raise ValueError(f"{key}: contact solver needs a sphere and plane")
        normal = plane.spec()["params"]["normal"]
        if normal[0] != 0 or normal[2] != 0 or normal[1] == 0:
            raise ValueError(f"{key}: contact solver needs a horizontal plane")
        from .physics.contact import Body, simulate_event_driven
        center = [sphere.spec()["params"]["center"][i] + body.translation[i] for i in range(3)]
        radius = sphere.spec()["params"]["radius"]
        ground = plane.spec()["params"]["point"][1] + floor.translation[1]
        initial = bodies[body_id]
        if center[1] < ground+radius-1e-12:
            raise ValueError(f"{key}: sphere starts below ground")
        if time == 0:
            continue
        # Normalize the solver interval to [0,1]. This avoids the solver's
        # absolute sample epsilon allocating excessive samples for tiny times.
        import math
        velocity = tuple(v*time for v in initial["velocity"])
        gravity_scaled = -gravity[1]*time*time
        if not all(math.isfinite(v) for v in (*velocity,gravity_scaled)) or gravity_scaled<=0:
            raise ValueError(f"{key}: time outside numerical solver range")
        trajectory = simulate_event_driven(
            [Body(tuple(center), radius, velocity, initial["restitution"])],
            duration=1., rate_hz=1., g=gravity_scaled, plane_y=ground,
            rest_speed=1e-3*time)
        end = trajectory[-1,1:4].tolist()
        delta = [end[i]-center[i] for i in range(3)]
        # This v1 binding moves attachments rigidly with the body. Cloth and
        # skin deformation are not implied; independently simulated attachments
        # require a different solver contract.
        for ident in [body_id, *attachments.get(body_id,[])]:
            origin=graph.nodes[ident].artifact.translation
            nodes[ident]["params"]["translation"] = [origin[i]+delta[i] for i in range(3)]
    settings = graph.scene_settings()
    projection = compile_graph({"version":1, "nodes":[nodes[k] for k in sorted(nodes)],
                                "outputs":[ids["stage"]], "settings":settings}, previous=graph)
    return WorldEvaluation(graph.source_hash, projection, time, poses, deformed)

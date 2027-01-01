"""Deterministic world-time projection using the existing contact solver.

The source graph owns initial conditions and time. Projections are disposable
render inputs, never a second editable source. Unsupported physics or skinning
fails closed instead of silently showing a frozen or fabricated world.
"""
from dataclasses import dataclass
from .scenegraph import compile_graph
from .semantic_domains import sample_motion


@dataclass(frozen=True)
class WorldEvaluation:
    source_hash: str
    projection: object
    time_seconds: float
    poses: dict


def _stage_nodes(graph, stage):
    todo, seen = [stage], set()
    while todo:
        key = todo.pop()
        if key not in seen:
            seen.add(key)
            todo.extend(graph.nodes[key].inputs)
    return seen


def evaluate_world(graph, *, strict=True):
    """Project the world at its canonical clock time.

    The v1 executable contact capability is one sphere and one horizontal plane
    per solver binding. Rig poses are sampled but not skinned; strict mode
    rejects motion until a verified skin-deformation backend is available.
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
    if strict and poses:
        raise ValueError("motion sampled but skin deformation is not implemented")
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
    return WorldEvaluation(graph.source_hash, projection, time, poses)

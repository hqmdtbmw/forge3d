"""Executable applicability contracts for the Blender bridge.

These are views of canonical kernel operations, not a second scene database.
"""
KIND_TO_ACTION={
    "sphere":"solid.define","box":"solid.define","cylinder":"solid.define","mesh":"solid.define","surface":"surface.define",
    "union":"solid.define","intersection":"solid.define","difference":"solid.define",
    "material":"material.define","instance":"instance.place","group":"group.define"}
EDIT_FIELDS={"sphere":{"center","radius"},"box":{"center","size"},
             "cylinder":{"center","radius","height"},"material":{"albedo"},
             "instance":{"translation"}}

CONTRACTS={
    "surface.define":{
        "applicability":"Open oriented triangle fabric surfaces; not CSG solids.",
        "preconditions":["manifold edges","stable vertex and face IDs"],
        "effects":["create a separate editable fabric surface"],
        "protected":["surface identity","boundary topology","vertex IDs"],
        "dependencies":[],"provenance":"canonical surface node",
        "failure":"reject non-manifold or degenerate topology",
        "acceptance":["sampled surface intersections match"],
    },
    "solid.define":{
        "applicability":"Bounded Y-up CRR primitives, closed identified triangle meshes and binary CSG.",
        "preconditions":["validated parameters","ordered existing solid operands"],
        "effects":["construct Blender mesh or exact Boolean modifier graph"],
        "protected":["semantic IDs","operand ordering","source hash"],
        "dependencies":["operand solid IDs"],
        "provenance":"canonical graph and plan hash",
        "failure":"reject unsupported or invalid geometry",
        "acceptance":["sampled analytic ray intersections within declared tolerance"]},
    "material.define":{
        "applicability":"Linear RGB albedo material.",
        "preconditions":["three finite components in [0,1]"],
        "effects":["create independently named Blender material"],
        "protected":["material ID","linear albedo"],
        "dependencies":[],"provenance":"canonical material node",
        "failure":"reject unsupported shader features",
        "acceptance":["material ID survives GLB extras on instance mapping"]},
    "instance.place":{
        "applicability":"Translated bounded solid with one material.",
        "preconditions":["existing solid and material","finite translation"],
        "effects":["place a separately identified object"],
        "protected":["instance ID","geometry ID","material ID"],
        "dependencies":["solid ID","material ID"],
        "provenance":"canonical instance node",
        "failure":"reject missing or conflicting binding",
        "acceptance":["instance inventory and local ray probes match"]},
    "group.define":{
        "applicability":"A group of canonical instances or nested groups.",
        "preconditions":["acyclic ordered dependencies"],
        "effects":["select visible canonical instances"],
        "protected":["group ordering","instance identities"],
        "dependencies":["group or instance IDs"],
        "provenance":"canonical group node",
        "failure":"reject unsupported output kinds",
        "acceptance":["exact visible instance set"]},
}

EDIT_OP={"sphere":"solid.set","box":"solid.set","cylinder":"solid.set",
         "material":"material.set","instance":"instance.move"}


def describe():
    return {k:{field:(list(value) if isinstance(value,list) else value)
               for field,value in contract.items()}
            for k,contract in CONTRACTS.items()}

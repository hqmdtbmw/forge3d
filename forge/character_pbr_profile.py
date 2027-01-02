"""Source-only projections for the skinned PBR interchange profile.

No output bytes are read here. The legacy projection isolates geometry/rig
checks; the static projection isolates full PBR/stream checks.
"""
from .scenegraph import compile_graph,digest
from .scenegraph_edits import graph_document


def profiles(graph,character_id,motion_id):
    char=graph.nodes[character_id];motion=graph.nodes[motion_id]
    if char.kind!="character" or motion.kind!="motion" or motion_id not in char.inputs:
        raise ValueError("select a character and its motion")
    parts=[graph.nodes[k] for k in char.inputs if graph.nodes[k].kind in ("body","garment","hair","accessory")]
    if not parts:raise ValueError("empty character")
    insts=[];geoms=set();mats=set()
    for part in parts:
        inst=graph.nodes[part.inputs[0]]
        if inst.kind!="instance":raise ValueError("character part requires an instance")
        geom,mat=inst.inputs
        if (graph.nodes[geom].kind not in ("mesh","surface") or
            "streams" not in graph.nodes[geom].spec()["params"] or graph.nodes[mat].kind!="pbr_material"):
            raise ValueError("PBR character requires identified streamed meshes and PBR materials")
        insts.append(inst.id);geoms.add(geom);mats.add(mat)
    if len(set(insts))!=len(insts):raise ValueError("character parts must be separate instances")
    doc=graph_document(graph)
    for n in doc["nodes"]:
        if n["id"] in geoms:n["params"].pop("streams")
        if n["id"] in mats:
            n["kind"]="material";n["params"]={"albedo":n["params"]["base_color"][:3]};n["inputs"]=[]
    legacy=compile_graph(doc)
    needed=set();todo=list(insts)
    while todo:
        k=todo.pop()
        if k not in needed:
            needed.add(k);todo.extend(graph.nodes[k].inputs)
    group="export.character."+digest({"character":character_id,"instances":insts})[:20]
    if group in graph.nodes:raise ValueError("character projection ID collision")
    nodes=[graph.nodes[k].spec() for k in sorted(needed)]
    nodes.append({"id":group,"kind":"group","params":{},"inputs":insts})
    static=compile_graph({"version":1,"nodes":nodes,"outputs":[group]})
    return legacy,static,parts,group

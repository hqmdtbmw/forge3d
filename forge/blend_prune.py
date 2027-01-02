"""Blender-side lossless subset writer; invoke through world_prune.py."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np


def sha(b): return hashlib.sha256(b).hexdigest()
def arr_digest(collection, prop, shape, dtype):
    a=np.empty(shape,dtype=dtype)
    collection.foreach_get(prop,a.ravel())
    return sha(a.tobytes())

def value(v):
    if isinstance(v,(float,int,str,bool)):return v
    try:return [value(x) for x in v]
    except TypeError:return str(type(v).__name__)

def material_record(m):
    if not m:return None
    out={"name":m.name,"use_nodes":bool(m.use_nodes)}
    if m.use_nodes and m.node_tree:
        nodes=[]
        for n in sorted(m.node_tree.nodes,key=lambda n:n.name):
            inp={}
            for s in n.inputs:
                if hasattr(s,"default_value") and not s.is_linked:
                    inp[s.name]=value(s.default_value)
            image=getattr(n,"image",None)
            nodes.append({"name":n.name,"type":n.bl_idname,"inputs":inp,
                          "image":image.filepath if image else None})
        links=sorted((l.from_node.name,l.from_socket.name,l.to_node.name,l.to_socket.name)
                     for l in m.node_tree.links)
        out.update(nodes=nodes,links=links)
    return out

def fingerprint(obj):
    if obj.type!="MESH":raise ValueError("only mesh objects supported: "+obj.name)
    m=obj.data
    uv={layer.name:arr_digest(layer.data,"uv",(len(layer.data),2),np.float32)
        for layer in m.uv_layers}
    return {"type":obj.type,"vertices":len(m.vertices),"polygons":len(m.polygons),
      "positions":arr_digest(m.vertices,"co",(len(m.vertices),3),np.float32),
      "edges":arr_digest(m.edges,"vertices",(len(m.edges),2),np.int32),
      "loops":arr_digest(m.loops,"vertex_index",(len(m.loops),),np.int32),
      "poly_start":arr_digest(m.polygons,"loop_start",(len(m.polygons),),np.int32),
      "poly_count":arr_digest(m.polygons,"loop_total",(len(m.polygons),),np.int32),
      "material_index":arr_digest(m.polygons,"material_index",(len(m.polygons),),np.int32),
      "smooth":arr_digest(m.polygons,"use_smooth",(len(m.polygons),),np.bool_),
      "uv":uv,"materials":[material_record(s.material) for s in obj.material_slots],
      "transform":[list(r) for r in obj.matrix_world],
      "modifiers":[m.type for m in obj.modifiers],
      "vertex_groups":[g.name for g in obj.vertex_groups]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",required=True);p.add_argument("--out")
    p.add_argument("--report",required=True);p.add_argument("--objects",nargs="+",required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    with bpy.data.libraries.load(a.source,link=False) as (src,dst):
        if set(a.objects)-set(src.objects):raise ValueError("missing requested objects")
        dst.objects=list(a.objects)
    objects=list(dst.objects)
    report={name:fingerprint(obj) for name,obj in zip(a.objects,objects)}
    if a.out:
        if Path(a.out).exists():raise FileExistsError(a.out)
        bpy.data.libraries.write(a.out,set(objects),path_remap="NONE",
                                 fake_user=True,compress=True)
    Path(a.report).write_text(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n")

if __name__=="__main__":main()

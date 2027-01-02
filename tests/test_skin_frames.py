"""Surface differential transport tests; fixtures are not anatomical proof."""
import math
import numpy as np
import pytest
pytest.importorskip("PIL.Image")
from forge import mesh_streams,skin_kernel
from forge.dissection import DissectionJournal
from forge.gltf_streams import bind
from forge.scenegraph import compile_graph
from forge.scenegraph_edits import graph_document
from forge.world_runtime import evaluate_world
from test_mesh_streams import gltf


def geometry(j):
    streams={}
    for role,a in {"NORMAL":[[0,0,1]]*3,"TANGENT":[[1,0,0,1]]*3,
                   "TEXCOORD_0":[[0,0],[1,0],[0,1]]}.items():
        streams[role]=mesh_streams.store(role,np.asarray(a,dtype="<f4"),False,j.blobs)
    return {"id":"tri","kind":"surface","inputs":[],"params":{
        "vertices":[[0,0,0],[1,0,0],[0,1,0]],"triangles":[[0,1,2]],
        "vertex_ids":["a","b","c"],"face_ids":["f"],"streams":streams}}


def test_rigid_rotation_transports_frames_and_preserves_uv(tmp_path):
    j=DissectionJournal(tmp_path);g=geometry(j)
    v=np.asarray(g["params"]["vertices"]);rot=np.array([[1,0,0],[0,0,-1],[0,1,0]])
    out=skin_kernel.transport_streams(g,(v@rot.T+[2,3,4]).tolist(),j.blobs)
    np.testing.assert_allclose(mesh_streams.read("NORMAL",out["NORMAL"],j.blobs),[[0,-1,0]]*3,atol=1e-6)
    np.testing.assert_allclose(mesh_streams.read("TANGENT",out["TANGENT"],j.blobs),[[1,0,0,1]]*3,atol=1e-6)
    assert out["TEXCOORD_0"]==g["params"]["streams"]["TEXCOORD_0"]


def test_bend_tracks_actual_surface_and_rejects_collapse(tmp_path):
    j=DissectionJournal(tmp_path);g=geometry(j)
    target=[[0,0,0],[1,0,0],[0,1,1]]
    out=skin_kernel.transport_streams(g,target,j.blobs)
    n=mesh_streams.read("NORMAL",out["NORMAL"],j.blobs)
    np.testing.assert_allclose(n,np.tile([0,-1/math.sqrt(2),1/math.sqrt(2)],(3,1)),atol=1e-6)
    t=mesh_streams.read("TANGENT",out["TANGENT"],j.blobs)
    assert np.max(abs(np.sum(n*t[:,:3],axis=1)))<1e-6
    with pytest.raises(ValueError,match="collapsed"):
        skin_kernel.transport_streams(g,[[0,0,0],[1,0,0],[2,0,0]],j.blobs)
    with pytest.raises(ValueError,match="blob store"):
        skin_kernel.transport_streams(g,target,None)
    assert skin_kernel.transport_streams(g,(np.asarray(g["params"]["vertices"])+[4,5,6]).tolist(),None)==g["params"]["streams"]


def test_world_skin_projects_pbr_frames_without_mutating_source(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"journal")
    base,_=bind(path,root,j.blobs);doc=graph_document(base)
    inst=next(n.id for n in base.nodes.values() if n.kind=="instance")
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    doc["nodes"].extend([
        n("rig","rig",{"joints":[{"id":"root","parent":None,"translation":[0,0,0],"rotation":[0,0,0,1]}]}),
        n("body","body",{},[inst,"rig"]),
        n("character","character",{},["body"]),
        n("motion","motion",{"duration":1,"tracks":[{"joint":"root","keys":[
           {"time":0,"translation":[0,0,0],"rotation":[0,0,0,1]},
           {"time":1,"translation":[0,0,0],"rotation":[math.sqrt(.5),0,0,math.sqrt(.5)]}]}]},["rig"]),
        n("camera","camera",{"position":[2,2,4],"look_at":[0,0,0],"up":[0,1,0],"fov_deg":40,"width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":1},[doc["outputs"][0],"camera","sky","character","motion"])])
    doc["outputs"]=["world"];g=compile_graph(doc)
    skin=skin_kernel.auto_bind(g,inst,"rig","skin",influences=1)
    doc["nodes"].append(skin)
    next(x for x in doc["nodes"] if x["id"]=="body")["inputs"].append("skin")
    g=compile_graph(doc);before=g.source_hash
    with pytest.raises(ValueError,match="blob store"):evaluate_world(g)
    frame=evaluate_world(g,blobs=j.blobs)
    projected=frame.projection.nodes[frame.deformed_parts["body"]["projected_geometry"]].spec()["params"]
    normals=mesh_streams.read("NORMAL",projected["streams"]["NORMAL"],j.blobs)
    np.testing.assert_allclose(normals,[[0,-1,0]]*3,atol=1e-6)
    source=g.nodes[g.nodes[inst].inputs[0]].spec()["params"]["streams"]
    assert projected["streams"]["TEXCOORD_0"]==source["TEXCOORD_0"] and g.source_hash==before
    from forge.blender_pbr import stage
    plan=stage(frame.projection,j.blobs,tmp_path/"stage",width=64,height=48,samples=2)
    assert plan["payload"]["geometries"] and plan["payload"]["camera"]["mode"]=="perspective"


def test_authored_nonorthogonal_tangent_is_not_silently_repaired(tmp_path):
    j=DissectionJournal(tmp_path);g=geometry(j)
    raw=np.asarray([[math.sqrt(.5),0,math.sqrt(.5),1]]*3,dtype="<f4")
    g["params"]["streams"]["TANGENT"]=mesh_streams.store("TANGENT",raw,False,j.blobs)
    v=np.asarray(g["params"]["vertices"]);rot=np.array([[1,0,0],[0,0,-1],[0,1,0]])
    out=skin_kernel.transport_streams(g,(v@rot.T).tolist(),j.blobs)
    t=mesh_streams.read("TANGENT",out["TANGENT"],j.blobs)
    np.testing.assert_allclose(t[:,:3],raw[:,:3]@rot.T,atol=1e-6)
    n=mesh_streams.read("NORMAL",out["NORMAL"],j.blobs)
    assert np.all(np.sum(n*t[:,:3],axis=1)>.7)

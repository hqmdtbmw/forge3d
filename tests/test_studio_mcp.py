"""Typed studio integration tests. Synthetic fixtures are not realism proof."""
import base64
import io
import json
import shutil
import pytest
Image=pytest.importorskip("PIL.Image")

from forge.studio_mcp import Studio,dispatch,serve,TOOLS,MAX_CHUNK
from forge.dissection import DissectionJournal
from forge.dissection_assets import archive_graph
from forge.gltf_streams import bind
from forge.scenegraph_edits import graph_document
from test_mesh_streams import gltf


def b64(raw):return base64.b64encode(raw).decode()


def square():
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    return {"version":1,"nodes":[
        n("cloth","surface",{"vertices":[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],
           "triangles":[[0,1,2],[0,2,3]],"vertex_ids":["a","b","c","d"],"face_ids":["f0","f1"]}),
        n("mat","material",{"albedo":[.2,.3,.4]}),
        n("inst","instance",{"translation":[0,0,0]},["cloth","mat"])],"outputs":["inst"]}


def test_dispatch_handshake_and_rejects_unsafe_arguments(tmp_path):
    s=Studio(tmp_path)
    assert dispatch({"jsonrpc":"2.0","id":1,"method":"initialize","params":{}},s)["result"]["capabilities"]["tools"]
    names={x["name"] for x in dispatch({"jsonrpc":"2.0","id":2,"method":"tools/list"},s)["result"]["tools"]}
    assert {"forge_studio_seed","forge_studio_render","forge_studio_rig_fit","forge_studio_garment"}<=names
    assert dispatch({"jsonrpc":"2.0","method":"notifications/initialized"},s) is None
    for name,args in [("forge_studio_open",{"scene":square(),"path":"/tmp/x"}),
                      ("forge_studio_read",{"project":"../x","artifact":"0"*64}),
                      ("forge_studio_render",{"project":"a"*32,"revision":"0"*64,"python":"print(1)"}),
                      ("unknown",{})]:
        r=dispatch({"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":name,"arguments":args}},s)
        assert r["result"]["isError"]
    inp=io.TextIOWrapper(io.BytesIO(b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}\n'))
    out=io.StringIO();serve(inp,out,s)
    assert json.loads(out.getvalue())["error"]["code"]==-32700


def test_revision_checked_edit_inspect_and_stale_write(tmp_path):
    s=Studio(tmp_path);r=s.call("forge_studio_open",{"scene":square()})
    target={k:r[k] for k in ("project","revision")}
    page=s.call("forge_studio_inspect",dict(target,limit=2))
    assert page["count"]==3 and len(page["nodes"])==2
    node=s.call("forge_studio_node",dict(target,node="mat"))
    assert node["spec"]["params"]["albedo"]==[.2,.3,.4]
    op={"op":"set_parameter","node":"mat","path":["albedo"],"value":[.7,.2,.1]}
    changed=s.call("forge_studio_edit",dict(target,operations=[op]))
    assert changed["revision"]!=r["revision"] and changed["source_hash"]!=r["source_hash"]
    with pytest.raises(ValueError,match="stale"):
        s.call("forge_studio_edit",dict(target,operations=[op]))
    assert s.call("forge_studio_node",dict(target,node="mat"))["spec"]["params"]["albedo"]==[.2,.3,.4]


def test_seed_is_reproducible_and_tampering_fails(tmp_path):
    im=Image.new("RGBA",(6,6),(0,0,0,0))
    for y in range(1,5):
        for x in range(1,5):im.putpixel((x,y),(150,80,30,255))
    f=io.BytesIO();im.save(f,format="PNG")
    s=Studio(tmp_path);r=s.call("forge_studio_seed",{
        "views":{"front":{"image":b64(f.getvalue())}},"depth_cells":4,"cell_m":.1})
    check=s.call("forge_studio_seed_verify",{"project":r["project"]})
    assert check["verified"] and not check["realism_pass"]
    p,j=s.project(r["project"]);ref=r["seed"]["views"]["front"]["image"]
    j.blobs.path(ref["object"]).write_bytes(b"tampered")
    with pytest.raises(ValueError,match="corrupt"):s.call("forge_studio_seed_verify",{"project":r["project"]})


def test_typed_rig_and_separate_garment_panel_are_persistent(tmp_path):
    doc=square()
    def n(id,kind,params,inputs=()):
        return {"id":id,"kind":kind,"params":params,"inputs":list(inputs)}
    doc["nodes"].extend([
        n("cloth.inst","instance",{"translation":[0,0,0]},["cloth","mat"]),
        n("stage","group",{},["inst","cloth.inst"]),
        n("camera","camera",{"position":[2,2,4],"look_at":[0,0,0],"up":[0,1,0],
                             "fov_deg":40,"width":64,"height":48}),
        n("sky","environment",{"radiance":[1,1,1]}),
        n("world","world",{"time_seconds":0},["stage","camera","sky"])])
    doc["outputs"]=["world"]
    s=Studio(tmp_path);r=s.call("forge_studio_open",{"scene":doc})
    target={k:r[k] for k in ("project","revision")}
    request=dict(target,rig_id="rig",instance="inst",skin_id="skin",
        landmarks=[{"id":"root","parent":None,"position":[0,0,0],"aim":None}])
    proposal=s.call("forge_studio_rig_fit",request)
    assert proposal["status"]=="proposal" and len(proposal["operations"])==2
    rig=s.call("forge_studio_rig_fit",dict(request,attach_operations=[
        {"op":"add_node","spec":n("body","body",{},["inst","rig","skin"])},
        {"op":"add_node","spec":n("character","character",{},["body"])},
        {"op":"set_inputs","node":"world","inputs":["stage","camera","sky","character"]}]))
    pattern={"units":"metres","tolerance_m":.001,"panels":[
        {"id":"panel","points":[{"id":"a","xy":[0,0]},{"id":"b","xy":[1,0]},
         {"id":"c","xy":[1,1]},{"id":"d","xy":[0,1]}],
         "triangles":[["a","b","c"],["a","c","d"]],
         "vertex_map":{"a":"a","b":"b","c":"c","d":"d"}}],"seams":[]}
    gar=s.call("forge_studio_garment",{"project":r["project"],"revision":rig["revision"],
        "garment_id":"shirt","pattern_id":"pattern","instance":"cloth.inst","rig":"rig",
        "pattern":pattern,"attach_operations":[
            {"op":"set_inputs","node":"character","inputs":["body","shirt"]}]})
    target={"project":r["project"],"revision":gar["revision"]}
    assert s.call("forge_studio_node",dict(target,node="shirt"))["spec"]["inputs"]==["cloth.inst","rig","pattern"]
    assert s.call("forge_studio_node",dict(target,node="pattern"))["spec"]["inputs"]==["cloth"]


def test_pbr_project_export_and_chunked_artifact(tmp_path):
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"seed-j")
    g,_=bind(path,root,j.blobs);catalog=archive_graph(g,(),j.blobs)
    assets={k:b64(j.blobs.verify(k,n).read_bytes()) for k,n in catalog["objects"].items()}
    s=Studio(tmp_path/"studio")
    r=s.call("forge_studio_open",{"scene":graph_document(g),"assets":assets})
    out=s.call("forge_studio_export",{"project":r["project"],"revision":r["revision"],"profile":"static_pbr"})
    assert out["verification"]["passed"]
    artifact=out["artifact"];parts=[];offset=0
    while offset<artifact["bytes"]:
        chunk=s.call("forge_studio_read",{"project":r["project"],"artifact":artifact["id"],
                     "offset":offset,"length":31})
        parts.append(base64.b64decode(chunk["base64"]));offset=chunk["next_offset"]
    assert b"".join(parts)[:4]==b"glTF"
    with pytest.raises(ValueError):
        s.call("forge_studio_read",{"project":r["project"],"artifact":artifact["id"],"length":MAX_CHUNK+1})


def test_real_blender_render_and_reference_gate(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    root=tmp_path/"source";path,_=gltf(root);j=DissectionJournal(tmp_path/"seed-j")
    g,_=bind(path,root,j.blobs);catalog=archive_graph(g,(),j.blobs)
    assets={k:b64(j.blobs.verify(k,n).read_bytes()) for k,n in catalog["objects"].items()}
    s=Studio(tmp_path/"studio",blender)
    r=s.call("forge_studio_open",{"scene":graph_document(g),"assets":assets})
    a={"project":r["project"],"revision":r["revision"],"config":{"width":48,"height":48,"samples":2}}
    out=s.call("forge_studio_render",a)
    chunk=s.call("forge_studio_read",{"project":r["project"],"artifact":out["artifact"]["id"]})
    checked=s.call("forge_studio_render",dict(a,reference_png_base64=chunk["base64"]))
    assert checked["comparison"]["passed"] and checked["physical_timed_instant"]=="FAIL"


def test_png_preflight_rejects_bomb_and_mismatched_reference(tmp_path):
    import struct
    from forge.studio_mcp import png_dimensions
    im=Image.new("RGBA",(6,6),(0,0,0,0));f=io.BytesIO();im.save(f,format="PNG")
    raw=bytearray(f.getvalue());raw[16:24]=struct.pack(">II",100000,100000)
    with pytest.raises(ValueError,match="dimensions"):png_dimensions(raw,1_000_000)
    s=Studio(tmp_path);r=s.call("forge_studio_open",{"scene":square()})
    with pytest.raises(ValueError,match="dimensions"):
        s.call("forge_studio_render",{"project":r["project"],"revision":r["revision"],
            "config":{"width":48,"height":48},"reference_png_base64":b64(f.getvalue())})


def test_seed_to_real_blender_render(tmp_path):
    blender=shutil.which("blender")
    if not blender:pytest.skip("real Blender not installed")
    im=Image.new("RGBA",(6,6),(0,0,0,0))
    for y in range(1,5):
        for x in range(1,5):im.putpixel((x,y),(150,80,30,255))
    f=io.BytesIO();im.save(f,format="PNG")
    s=Studio(tmp_path,blender)
    r=s.call("forge_studio_seed",{"views":{"front":{"image":b64(f.getvalue())}},"depth_cells":4})
    out=s.call("forge_studio_render",{"project":r["project"],"revision":r["revision"],
                                      "config":{"width":64,"height":64,"samples":4}})
    assert out["artifact"]["mime"]=="image/png" and out["physical_timed_instant"]=="FAIL"
    assert out["receipt"]["structural_pass"]

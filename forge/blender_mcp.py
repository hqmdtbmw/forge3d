"""Local stdio MCP-style server for typed FORGE/Blender actions.

Only fixed, validated operations are exposed. Output is confined to the
server-selected workspace; no tool accepts Python, commands or output paths.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
from pathlib import Path
import sys
import tempfile
import uuid

from . import blender_adapter as backend
from .scenegraph import compile_graph
from .scenegraph_edits import graph_document
from .reference_verifier import repair_loop, MAX_PNG_BYTES

MAX_MESSAGE=24*1024*1024
VERSIONS=("2025-06-18","2025-03-26","2024-11-05")


def _schema(properties,required):
    return {"type":"object","properties":properties,"required":required,"additionalProperties":False}


SCENE={"type":"object","description":"Complete FORGE v1 semantic scene document"}
CONFIG={"type":"object","properties":{
    "width":{"type":"integer","minimum":8,"maximum":2048},
    "height":{"type":"integer","minimum":8,"maximum":2048},
    "samples":{"type":"integer","minimum":1,"maximum":256},
    "artifacts":{"type":"array","items":{"type":"string","enum":["blend","glb","png"]}}},
    "additionalProperties":False}
TOOLS=[
    {"name":"forge_blender_capabilities","description":"List supported typed operations and explicit limitations.",
     "inputSchema":_schema({},[])},
    {"name":"forge_blender_build","description":"Lower a CRR scene to Blender and verify analytic geometry probes.",
     "inputSchema":_schema({"scene":SCENE,"config":CONFIG},["scene"])},
    {"name":"forge_blender_edit","description":"Apply typed edits to the canonical scene and return its kernel receipt.",
     "inputSchema":_schema({"scene":SCENE,"envelope":{"type":"object"},
                             "parent_receipt":{"type":"string"}},["scene","envelope"])},
    {"name":"forge_blender_verify_reference",
     "description":"Render and score an aligned PNG reference; evaluate bounded independent patch proposals.",
     "inputSchema":_schema({"scene":SCENE,"reference_png_base64":{"type":"string"},
          "candidates":{"type":"array","maxItems":8,"items":{"type":"object"}},
          "limits":{"type":"object"},"samples":{"type":"integer","minimum":1,"maximum":256}},
          ["scene","reference_png_base64"])}
]


def _args(args,allowed,required):
    if not isinstance(args,dict) or set(args)-set(allowed) or not set(required)<=set(args):
        raise ValueError("invalid tool arguments")


def call_tool(name,args,workspace,blender):
    if name=="forge_blender_capabilities":
        _args(args,[],[]);return backend.capabilities()
    if name=="forge_blender_edit":
        _args(args,["scene","envelope","parent_receipt"],["scene","envelope"])
        g=compile_graph(args["scene"])
        result=backend.apply_actions(g,args["envelope"],parent_receipt=args.get("parent_receipt"))
        return {"scene":graph_document(result.graph),"receipt":result.receipt}
    if name not in ("forge_blender_build","forge_blender_verify_reference"):
        raise ValueError("unknown tool")
    workspace=Path(workspace).resolve()
    workspace.mkdir(parents=True,exist_ok=True)
    name_id=uuid.uuid4().hex
    destination=workspace/name_id
    if name=="forge_blender_build":
        _args(args,["scene","config"],["scene"])
        cfg=args.get("config",{})
        _args(cfg,["width","height","samples","artifacts"],[])
        g=compile_graph(args["scene"])
        receipt=backend.execute(g,destination,blender=blender,**cfg)
        return {"directory":name_id,"receipt":receipt}
    _args(args,["scene","reference_png_base64","candidates","limits","samples"],
          ["scene","reference_png_base64"])
    encoded=args["reference_png_base64"]
    if not isinstance(encoded,str) or len(encoded)>min(MAX_MESSAGE,4*((MAX_PNG_BYTES+2)//3)):
        raise ValueError("reference exceeds encoded byte budget")
    try:raw=base64.b64decode(encoded,validate=True)
    except (binascii.Error,ValueError) as exc:raise ValueError("invalid base64 reference") from exc
    if len(raw)>MAX_PNG_BYTES:raise ValueError("reference exceeds byte budget")
    g=compile_graph(args["scene"])
    # The untrusted input is data only; no image path is accepted from the client.
    with tempfile.TemporaryDirectory(prefix="forge-reference-") as td:
        reference=Path(td)/"reference.png";reference.write_bytes(raw)
        result=repair_loop(g,reference,destination,candidates=args.get("candidates",[]),
                           limits=args.get("limits"),samples=args.get("samples",8),blender=blender)
    return {"directory":name_id,"result":result}


def dispatch(msg,workspace,blender):
    if (not isinstance(msg,dict) or msg.get("jsonrpc")!="2.0" or
            not isinstance(msg.get("method"),str)):
        return {"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Invalid request"}}
    method=msg["method"]
    if "id" not in msg:
        return None  # JSON-RPC notifications do not receive a response.
    ident=msg["id"];params=msg.get("params",{})
    def response(result):return {"jsonrpc":"2.0","id":ident,"result":result}
    def error(code,message):return {"jsonrpc":"2.0","id":ident,"error":{"code":code,"message":message}}
    if not isinstance(params,dict):return error(-32602,"Invalid params")
    if method=="initialize":
        version=params.get("protocolVersion")
        return response({"protocolVersion":version if version in VERSIONS else VERSIONS[0],
            "capabilities":{"tools":{"listChanged":False}},
            "serverInfo":{"name":"forge-blender","version":"0.1.0"}})
    if method=="ping":return response({})
    if method=="tools/list":return response({"tools":TOOLS})
    if method=="tools/call":
        try:
            result=call_tool(params.get("name"),params.get("arguments",{}),workspace,blender)
            return response({"content":[{"type":"text","text":json.dumps(result,allow_nan=False)}],
                             "isError":False})
        except (ValueError,KeyError,TypeError,RuntimeError,OSError,TimeoutError) as exc:
            return response({"content":[{"type":"text","text":str(exc)}],"isError":True})
    return error(-32601,"Method not found")


def serve(stdin,stdout,workspace,blender):
    while True:
        line=stdin.buffer.readline(MAX_MESSAGE+1)
        if not line:break
        if len(line)>MAX_MESSAGE:
            while line and not line.endswith(b"\n"):
                line=stdin.buffer.readline(MAX_MESSAGE+1)
            result={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Message too large"}}
        else:
            try:result=dispatch(json.loads(line),workspace,blender)
            except (ValueError,UnicodeDecodeError):
                result={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if result is not None:
            stdout.write(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n")
            stdout.flush()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace",type=Path,required=True)
    p.add_argument("--blender",default="blender")
    a=p.parse_args()
    serve(sys.stdin,sys.stdout,a.workspace,a.blender)


if __name__=="__main__":main()

"""Join disjoint animation channels from a single authored scene into one clip.

No buffer data is changed. This is not a general animation retargeter.
"""
import copy,json,struct
from pathlib import Path

JSON=0x4e4f534a
BIN=0x004e4942


def split(raw):
    if len(raw)<20:raise ValueError("short GLB")
    magic,version,size=struct.unpack_from("<4sII",raw)
    if magic!=b"glTF" or version!=2 or size!=len(raw):raise ValueError("invalid GLB")
    chunks=[];pos=12
    while pos<len(raw):
        if pos+8>len(raw):raise ValueError("short chunk")
        n,t=struct.unpack_from("<II",raw,pos);pos+=8
        if n%4 or pos+n>len(raw):raise ValueError("invalid chunk")
        chunks.append((t,raw[pos:pos+n]));pos+=n
    if [t for t,_ in chunks]!=[JSON,BIN]:raise ValueError("only core JSON/BIN GLB supported")
    return json.loads(chunks[0][1].decode().rstrip(" \x00")),chunks[1][1]


def join(raw,name="FORGE portable clip"):
    doc,binary=split(raw);animations=doc.get("animations",[])
    if not animations:raise ValueError("no animations")
    samplers=[];channels=[];targets=set()
    for anim in animations:
        if set(anim)-{"name","samplers","channels"}:raise ValueError("extended animation needs typed adapter")
        ss=anim.get("samplers",[]);cc=anim.get("channels",[])
        if not ss or not cc:raise ValueError("empty animation")
        offset=len(samplers)
        for s in ss:
            if set(s)-{"input","output","interpolation"}:raise ValueError("extended sampler")
            if any(type(s.get(k)) is not int or not 0<=s[k]<len(doc["accessors"]) for k in ("input","output")):
                raise ValueError("invalid sampler accessor")
            samplers.append(copy.deepcopy(s))
        for c in cc:
            if set(c)!={"sampler","target"}:raise ValueError("extended channel")
            t=c["target"]
            if set(t)!={"node","path"} or type(t["node"]) is not int or not 0<=t["node"]<len(doc["nodes"]):
                raise ValueError("invalid channel target")
            key=(t["node"],t["path"])
            if key in targets or t["path"] not in ("translation","rotation","scale","weights"):
                raise ValueError("duplicate or unsupported animation target")
            ix=c["sampler"]
            if type(ix) is not int or not 0<=ix<len(ss):raise ValueError("invalid sampler index")
            targets.add(key);channels.append({"sampler":offset+ix,"target":copy.deepcopy(t)})
    doc["animations"]=[{"name":name,"samplers":samplers,"channels":channels}]
    js=json.dumps(doc,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    js+=b" "*((-len(js))%4)
    total=12+8+len(js)+8+len(binary)
    return (struct.pack("<4sII",b"glTF",2,total)+struct.pack("<II",len(js),JSON)+js+
            struct.pack("<II",len(binary),BIN)+binary)


def convert(source,destination):
    a,b=Path(source),Path(destination)
    if a.resolve()==b.resolve() or b.exists() or b.is_symlink() or a.stat().st_size>512*1024*1024:
        raise ValueError("fresh output and bounded input required")
    result=join(a.read_bytes())
    with b.open("xb") as f:f.write(result)


def with_asset_metadata(raw, *, copyright, provenance):
    """Add standard attribution without changing any binary geometry or pixels."""
    if not isinstance(copyright,str) or not copyright.strip() or not isinstance(provenance,dict):
        raise ValueError("explicit copyright and provenance required")
    doc,binary=split(raw)
    asset=doc.get("asset")
    if not isinstance(asset,dict) or "copyright" in asset or "forge_provenance" in asset.get("extras",{}):
        raise ValueError("existing attribution must be reconciled explicitly")
    asset["copyright"]=copyright
    asset.setdefault("extras",{})["forge_provenance"]=copy.deepcopy(provenance)
    js=json.dumps(doc,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
    js+=b" "*((-len(js))%4)
    total=12+8+len(js)+8+len(binary)
    return (struct.pack("<4sII",b"glTF",2,total)+struct.pack("<II",len(js),JSON)+js+
            struct.pack("<II",len(binary),BIN)+binary)

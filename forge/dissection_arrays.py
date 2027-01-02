"""Typed migration and instance wire operations for persistent paged arrays."""
from __future__ import annotations

import json
import math
import numpy as np

from . import merkle_arrays as pages
from .height_tiles import TileArray
from .scenegraph import canonical


def _payload(graph,node,field):
    n=graph.nodes[node].spec()
    if n["kind"]!="layer" or field not in n["params"]["payload"]:
        raise ValueError("expected a layer payload")
    kind=n["params"]["type"]
    if not ((field=="height" and kind=="heightfield") or
            (kind in ("vegetation-instances","rock-instances") and field in
             ("trees","grass","ferns","young","broadleaf","rocks"))):
        raise ValueError("unsupported paged payload")
    return n["params"]["payload"][field]


def source_array(desc,blobs):
    storage=desc.get("storage")
    if storage=="height-tiles/1":
        return TileArray(desc,blobs).materialize()
    if storage=="instance-scale-overlay/1":
        raw=blobs.verify(desc["object"],desc["bytes"]).read_bytes()
        obj=json.loads(raw)
        # Legacy overlay is validated by the full closure during migration.
        if (not isinstance(obj,dict) or set(obj)!={"protocol","base","changes"}
                or obj["protocol"]!=storage or canonical(obj)!=raw):
            raise ValueError("invalid instance overlay")
        base=obj["base"]
        if base.get("dtype")!=desc["dtype"] or base.get("shape")!=desc["shape"]:
            raise ValueError("invalid instance overlay base")
        a=np.array(source_array(base,blobs),copy=True)
        if a.ndim!=2 or a.shape[1]!=7 or not isinstance(obj["changes"],list):
            raise ValueError("invalid instance overlay")
        last=-1
        for row,encoded in obj["changes"]:
            if (type(row) is not int or not last<row<len(a) or not isinstance(encoded,str)
                    or len(encoded)!=a.dtype.itemsize*2):
                raise ValueError("invalid instance overlay row")
            try:
                value=np.frombuffer(bytes.fromhex(encoded),dtype=a.dtype,count=1)[0]
            except (ValueError,IndexError) as exc:
                raise ValueError("invalid instance scale") from exc
            if not np.isfinite(value) or value<=0:
                raise ValueError("invalid instance scale")
            a[row,4]=value
            last=row
        return a
    if storage is not None:
        raise ValueError("unsupported array migration source")
    a=np.load(blobs.verify(desc["object"],desc["bytes"]),mmap_mode="r",allow_pickle=False)
    if (not isinstance(a,np.ndarray) or a.dtype.str!=desc["dtype"] or list(a.shape)!=desc["shape"]
            or not a.flags.c_contiguous):
        raise ValueError("invalid source array")
    return a


def migrate(graph,node,field,page_shape,blobs,*,persist=False):
    desc=_payload(graph,node,field)
    storage=pages.HEIGHT if field=="height" else pages.INSTANCE
    if desc.get("storage") in (pages.HEIGHT,pages.INSTANCE):
        raise ValueError("array is already paged")
    a=source_array(desc,blobs)
    return pages.create(a,desc,storage,page_shape,blobs,persist=persist)


def instance_wire(graph,revision,node,field,window,blobs):
    desc=_payload(graph,node,field)
    if desc.get("storage")!=pages.INSTANCE:
        raise ValueError("instance wire requires a paged instance layer")
    a=pages.ArrayPages(desc,blobs)
    if (not isinstance(window,list) or len(window)!=2 or any(type(x) is not int for x in window)
            or window[0]<0 or not 1<=window[1]<=4096 or sum(window)>a.shape[0]):
        raise ValueError("instance window outside bounds or budget")
    start,count=window
    origin=a.obj["origin"]["object"]
    return {"t":"instance-wire/1","revision":revision,"node":node,"field":field,
            "window":window,"descriptor":desc,"rows":[
                {"row":i,"id":f"{node}/instance/{origin}/{i}","scale":float(a[i,4])}
                for i in range(start,start+count)]}


def instance_edit(graph,node,field,window,changes,blobs,*,persist=False):
    # This also checks the window against the canonical array.
    view=instance_wire(graph,"",node,field,window,blobs)
    if not isinstance(changes,list) or not 1<=len(changes)<=window[1]:
        raise ValueError("nonempty bounded instance changes required")
    selected={}
    start,count=window
    for c in changes:
        if not isinstance(c,dict) or set(c)!={"row","scale"}:
            raise ValueError("invalid instance change")
        row,scale=c["row"],c["scale"]
        if (type(row) is not int or not start<=row<start+count or (row,4) in selected
                or type(scale) not in (int,float)):
            raise ValueError("invalid or duplicate instance row")
        try:
            value=np.asarray(scale,dtype=view["descriptor"]["dtype"])[()]
        except (ValueError,OverflowError) as exc:
            raise ValueError("invalid instance scale") from exc
        if not np.isfinite(value) or value<=0:
            raise ValueError("invalid instance scale")
        selected[row,4]=value
    a=pages.ArrayPages(view["descriptor"],blobs)
    selected={k:v for k,v in selected.items() if a[k]!=v}
    if not selected:
        raise ValueError("instance edit has no representable effect")
    return pages.edit(view["descriptor"],selected,blobs,persist=persist)

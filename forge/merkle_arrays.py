"""Persistent, exact, paged array manifests for heightfields and instances.

Every page and index node is immutable and content addressed. A bounded fanout
path is copied on edit. Origin is retained as a provenance dependency. This
module does not implement rendering or promise physical timing.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import io
import json
from pathlib import Path
import tempfile

import numpy as np

from .scenegraph import canonical
from .height_tiles import (DTYPES, MAX_TILE_SAMPLES, _bounds, _layout,
                           manifest as flat_manifest, read_tile)

HEIGHT = "height-tiles/2"
INSTANCE = "instance-pages/1"
FANOUT = 32
MAX_PAGES = 1_000_000_000
MAX_JSON = 256 * 1024


def ref(obj):
    if not isinstance(obj, dict) or set(obj) != {"object","bytes"}:
        raise ValueError("invalid object reference")
    h, n = obj["object"], obj["bytes"]
    if (not isinstance(h,str) or len(h)!=64 or any(c not in "0123456789abcdef" for c in h)
            or type(n) is not int or n <= 0):
        raise ValueError("invalid object reference")
    return obj


def descriptor(obj):
    if not isinstance(obj, dict) or set(obj) != {"storage","object","bytes","dtype","shape"}:
        raise ValueError("invalid paged array descriptor")
    ref({"object":obj["object"],"bytes":obj["bytes"]})
    shape = obj["shape"]
    if (obj["storage"] not in (HEIGHT, INSTANCE) or obj["dtype"] not in DTYPES
            or not isinstance(shape,list) or len(shape)!=2
            or any(type(x) is not int or x < 1 for x in shape)
            or (obj["storage"]==HEIGHT and min(shape)<2)
            or (obj["storage"]==INSTANCE and shape[1]!=7)):
        raise ValueError("invalid paged array type")
    return obj


def put_bytes(raw, blobs, persist):
    sha = hashlib.sha256(raw).hexdigest()
    if persist:
        with tempfile.TemporaryDirectory(prefix="forge-cas-") as td:
            path = Path(td)/"object"
            path.write_bytes(raw)
            blobs.put_file(path, sha, len(raw))
    return {"object":sha,"bytes":len(raw)}


class JsonStore:
    """Dry-run writes stay in memory; reads always verify content hashes."""
    def __init__(self, blobs, persist=False):
        self.blobs, self.persist = blobs, persist
        self.memory = {}
        self.reads = 0

    def put(self, value):
        raw = canonical(value)
        if len(raw)>MAX_JSON:
            raise ValueError("Merkle node exceeds byte budget")
        r = put_bytes(raw,self.blobs,self.persist)
        if not self.persist:
            self.memory[r["object"]] = raw
        return r

    def get(self, r):
        ref(r)
        if r["bytes"]>MAX_JSON:
            raise ValueError("Merkle node exceeds byte budget")
        self.reads += 1
        raw = self.memory.get(r["object"])
        if raw is None:
            raw = self.blobs.verify(r["object"],r["bytes"]).read_bytes()
        if len(raw)!=r["bytes"] or hashlib.sha256(raw).hexdigest()!=r["object"]:
            raise ValueError("Merkle node hash mismatch")
        obj = json.loads(raw)
        if canonical(obj)!=raw:
            raise ValueError("noncanonical Merkle node")
        return obj


def _level(count):
    if type(count) is not int or not 1 <= count <= MAX_PAGES:
        raise ValueError("invalid page count")
    level, capacity = 0, FANOUT
    while count>capacity:
        level += 1
        capacity *= FANOUT
    return level


class Vector:
    """Fixed-shape canonical Merkle vector of object references."""
    def __init__(self, store, count):
        self.store, self.count, self.level = store, count, _level(count)

    def _node(self, r, level, start, count):
        n = self.store.get(r)
        span = FANOUT**level
        length = (count+span-1)//span
        if (not isinstance(n,dict) or set(n)!={"t","level","start","count","entries"}
                or n["t"]!="merkle-vector/1"
                or any(type(n[k]) is not int for k in ("level","start","count"))
                or n["level"]!=level
                or n["start"]!=start or n["count"]!=count
                or not isinstance(n["entries"],list) or len(n["entries"])!=length):
            raise ValueError("invalid Merkle vector node")
        for e in n["entries"]:
            ref(e)
        return n

    def build(self, entries):
        it = iter(entries)
        def rec(level, start, count):
            if level==0:
                try:
                    children = [ref(next(it)) for _ in range(count)]
                except StopIteration as exc:
                    raise ValueError("too few vector entries") from exc
            else:
                span = FANOUT**level
                children = [rec(level-1, start+i, min(span,count-i))
                            for i in range(0,count,span)]
            return self.store.put({"t":"merkle-vector/1","level":level,
                                   "start":start,"count":count,"entries":children})
        root = rec(self.level,0,self.count)
        try:
            next(it)
        except StopIteration:
            return root
        raise ValueError("too many vector entries")

    def get(self, root, i):
        if type(i) is not int or not 0<=i<self.count:
            raise ValueError("page outside vector")
        level,start,count = self.level,0,self.count
        while True:
            node = self._node(root,level,start,count)
            if level==0:
                return node["entries"][i-start]
            span=FANOUT**level
            pos=(i-start)//span
            root=node["entries"][pos]
            start += pos*span
            count = min(span,count-pos*span)
            level -= 1

    def replace(self, root, changes):
        if (not isinstance(changes,dict) or not changes or any(
                type(i) is not int or not 0<=i<self.count for i in changes)):
            raise ValueError("invalid vector changes")
        for value in changes.values():
            ref(value)
        def rec(r,level,start,count,updates):
            node=self._node(r,level,start,count)
            entries=list(node["entries"])
            if level==0:
                for i,v in updates.items():
                    entries[i-start]=v
            else:
                span=FANOUT**level
                groups={}
                for i,v in updates.items():
                    groups.setdefault((i-start)//span,{})[i]=v
                for pos,group in groups.items():
                    entries[pos]=rec(entries[pos],level-1,start+pos*span,
                                     min(span,count-pos*span),group)
            return self.store.put(dict(node,entries=entries))
        return rec(root,self.level,0,self.count,changes)

    def diff(self, old, new):
        """Yield (index, old, new); equal subtree hashes need no traversal."""
        def rec(a,b,level,start,count):
            if a==b:
                return
            na,nb=self._node(a,level,start,count),self._node(b,level,start,count)
            if level==0:
                for i,(x,y) in enumerate(zip(na["entries"],nb["entries"])):
                    if x!=y:
                        yield start+i,x,y
            else:
                span=FANOUT**level
                for pos,(x,y) in enumerate(zip(na["entries"],nb["entries"])):
                    yield from rec(x,y,level-1,start+pos*span,min(span,count-pos*span))
        yield from rec(old,new,self.level,0,self.count)

    def nodes(self, root):
        """Full audit traversal: yields (ref, is_leaf_page_reference)."""
        def rec(r,level,start,count):
            n=self._node(r,level,start,count)
            yield r,False
            if level==0:
                for p in n["entries"]:
                    yield p,True
            else:
                span=FANOUT**level
                for pos,ch in enumerate(n["entries"]):
                    yield from rec(ch,level-1,start+pos*span,min(span,count-pos*span))
        yield from rec(root,self.level,0,self.count)

    def changed_nodes(self, old, new):
        """Yield new index nodes on differing paths; unchanged hashes are skipped."""
        def rec(a,b,level,start,count):
            if a==b:
                return
            na,nb=self._node(a,level,start,count),self._node(b,level,start,count)
            yield b
            if level:
                span=FANOUT**level
                for pos,(x,y) in enumerate(zip(na["entries"],nb["entries"])):
                    yield from rec(x,y,level-1,start+pos*span,min(span,count-pos*span))
        yield from rec(old,new,self.level,0,self.count)


def _layout(shape, page_shape, storage):
    if (not isinstance(shape,list) or len(shape)!=2 or any(type(n) is not int or n<1 for n in shape)
            or not isinstance(page_shape,list) or len(page_shape)!=2
            or any(type(n) is not int or n<1 for n in page_shape)
            or page_shape[0]*page_shape[1]>MAX_TILE_SAMPLES):
        raise ValueError("invalid paged array layout")
    if storage==HEIGHT:
        if min(shape)<2:
            raise ValueError("invalid height shape")
    elif storage==INSTANCE:
        if shape[1]!=7 or page_shape[1]!=7:
            raise ValueError("invalid instance page shape")
    else:
        raise ValueError("unsupported paged array")
    nr,nc=(shape[0]+page_shape[0]-1)//page_shape[0],(shape[1]+page_shape[1]-1)//page_shape[1]
    _level(nr*nc)
    return nr,nc


def load_manifest(desc, store):
    descriptor(desc)
    obj=store.get({"object":desc["object"],"bytes":desc["bytes"]})
    if (not isinstance(obj,dict) or set(obj)!={"protocol","shape","dtype","page_shape","origin","root"}
            or obj["protocol"]!=desc["storage"] or obj["shape"]!=desc["shape"]
            or obj["dtype"]!=desc["dtype"]):
        raise ValueError("invalid paged array manifest")
    origin=obj["origin"]
    if (not isinstance(origin,dict) or set(origin) not in (
            {"object","bytes","dtype","shape"},{"object","bytes","dtype","shape","storage"})
            or origin.get("storage") not in ((None,"height-tiles/1") if desc["storage"]==HEIGHT
                                               else (None,"instance-scale-overlay/1"))
            or origin["shape"]!=desc["shape"] or origin["dtype"]!=desc["dtype"]):
        raise ValueError("invalid paged array origin")
    ref({"object":origin["object"],"bytes":origin["bytes"]})
    ref(obj["root"])
    _layout(obj["shape"],obj["page_shape"],obj["protocol"])
    return obj


def _page_bytes(a, blobs, persist):
    buf=io.BytesIO()
    np.save(buf,np.ascontiguousarray(a),allow_pickle=False)
    return put_bytes(buf.getvalue(),blobs,persist)


def _page_shape(obj, i):
    _,nc=_layout(obj["shape"],obj["page_shape"],obj["protocol"])
    r,c=divmod(i,nc)
    y,yy,x,xx=_bounds(obj["shape"],obj["page_shape"],r,c)
    return yy-y,xx-x


def read_page(obj, i, page, blobs):
    ref(page)
    if page["bytes"]>MAX_TILE_SAMPLES*8+4096:
        raise ValueError("array page exceeds byte budget")
    a=np.load(blobs.verify(page["object"],page["bytes"]),mmap_mode="r",allow_pickle=False)
    if (not isinstance(a,np.ndarray) or a.shape!=_page_shape(obj,i) or a.dtype.str!=obj["dtype"]
            or not a.flags.c_contiguous or not np.isfinite(a).all()
            or (obj["protocol"]==INSTANCE and (a[:,4]<=0).any())):
        raise ValueError("invalid array page")
    return a


class ArrayPages:
    def __init__(self, desc, blobs, *, store=None):
        self.desc,self.blobs=descriptor(desc),blobs
        self.store=store or JsonStore(blobs)
        self.obj=load_manifest(desc,self.store)
        self.shape=tuple(desc["shape"])
        self.dtype=np.dtype(desc["dtype"])
        self.nr,self.nc=_layout(desc["shape"],self.obj["page_shape"],desc["storage"])
        self.vector=Vector(self.store,self.nr*self.nc)
        self.cache=OrderedDict()

    def page(self,r,c):
        if type(r) is not int or type(c) is not int or not (0<=r<self.nr and 0<=c<self.nc):
            raise ValueError("array page outside bounds")
        key=(r,c)
        if key not in self.cache:
            i=r*self.nc+c
            p=self.vector.get(self.obj["root"],i)
            self.cache[key]=read_page(self.obj,i,p,self.blobs)
            if len(self.cache)>32:
                self.cache.popitem(last=False)
        self.cache.move_to_end(key)
        return self.cache[key]

    def __getitem__(self,key):
        y,x=key
        if (type(y) is not int or type(x) is not int or not 0<=y<self.shape[0]
                or not 0<=x<self.shape[1]):
            raise ValueError("array sample outside bounds")
        h,w=self.obj["page_shape"]
        return self.page(y//h,x//w)[y%h,x%w]

    def materialize(self):
        out=np.empty(self.shape,dtype=self.dtype)
        for r in range(self.nr):
            for c in range(self.nc):
                y,yy,x,xx=_bounds(list(self.shape),self.obj["page_shape"],r,c)
                out[y:yy,x:xx]=self.page(r,c)
        return out


def create(array, origin, storage, page_shape, blobs, *, persist=False):
    """Build once from verified source values; callers verify the source identity."""
    if (not isinstance(array,np.ndarray) or array.ndim!=2 or array.dtype.str not in DTYPES
            or not isinstance(origin,dict) or origin.get("shape")!=list(array.shape)
            or origin.get("dtype")!=array.dtype.str
            or origin.get("storage") not in ((None,"height-tiles/1") if storage==HEIGHT
                                               else (None,"instance-scale-overlay/1"))):
        raise ValueError("invalid array migration source")
    ref({"object":origin["object"],"bytes":origin["bytes"]})
    shape=list(array.shape)
    nr,nc=_layout(shape,page_shape,storage)
    store=JsonStore(blobs,persist)
    def pages():
        for r in range(nr):
            for c in range(nc):
                y,yy,x,xx=_bounds(shape,page_shape,r,c)
                a=array[y:yy,x:xx]
                if not np.isfinite(a).all() or (storage==INSTANCE and (a[:,4]<=0).any()):
                    raise ValueError("invalid source page values")
                yield _page_bytes(a,blobs,persist)
    root=Vector(store,nr*nc).build(pages())
    m={"protocol":storage,"shape":shape,"dtype":array.dtype.str,"page_shape":page_shape,
       "origin":origin,"root":root}
    r=store.put(m)
    return dict(r,storage=storage,dtype=array.dtype.str,shape=shape)


def edit(desc, changes, blobs, *, persist=False):
    """Copy only touched pages and their ancestor paths; caller validates intent."""
    store=JsonStore(blobs,persist)
    a=ArrayPages(desc,blobs,store=store)
    h,w=a.obj["page_shape"]
    pages={}
    for (y,x),value in changes.items():
        if (type(y) is not int or type(x) is not int or not 0<=y<a.shape[0] or not 0<=x<a.shape[1]):
            raise ValueError("array sample outside bounds")
        if desc["storage"]==INSTANCE and x!=4:
            raise ValueError("only instance scale is editable")
        key=(y//h,x//w)
        if key not in pages:
            pages[key]=np.array(a.page(*key),copy=True)
        pages[key][y%h,x%w]=value
    updates={}
    for (r,c),page in sorted(pages.items()):
        if not np.isfinite(page).all() or (desc["storage"]==INSTANCE and (page[:,4]<=0).any()):
            raise ValueError("invalid edited page")
        i=r*a.nc+c
        new=_page_bytes(page,blobs,persist)
        if new!=a.vector.get(a.obj["root"],i):
            updates[i]=new
    if not updates:
        raise ValueError("page edit has no representable effect")
    root=a.vector.replace(a.obj["root"],updates)
    m=store.put(dict(a.obj,root=root))
    return dict(m,storage=desc["storage"],dtype=desc["dtype"],shape=desc["shape"])


def delta(old_desc,new_desc,blobs):
    """Verify changed index paths and new page bytes; return all new refs.

    Unchanged subtrees are authenticated by the prior verified root, not
    re-read. The caller must also independently replay the semantic edit.
    """
    store=JsonStore(blobs)
    old,new=load_manifest(old_desc,store),load_manifest(new_desc,store)
    if (old_desc["storage"]!=new_desc["storage"] or
            any(old[k]!=new[k] for k in ("protocol","shape","dtype","page_shape","origin"))):
        raise ValueError("paged array layout or origin changed")
    nr,nc=_layout(new["shape"],new["page_shape"],new["protocol"])
    v=Vector(store,nr*nc)
    refs={new_desc["object"]:new_desc["bytes"]}
    changed=[]
    for r in v.changed_nodes(old["root"],new["root"]):
        refs[r["object"]]=r["bytes"]
    for i,before,after in v.diff(old["root"],new["root"]):
        read_page(new,i,after,blobs)
        refs[after["object"]]=after["bytes"]
        changed.append(i)
    if not changed:
        raise ValueError("paged array delta is empty")
    return refs,changed


def visit(desc, store, blobs):
    """Full closure walk; used at import and explicit audit only."""
    obj=load_manifest(desc,store)
    nr,nc=_layout(obj["shape"],obj["page_shape"],obj["protocol"])
    v=Vector(store,nr*nc)
    page_index=0
    for r,is_page in v.nodes(obj["root"]):
        if is_page:
            read_page(obj,page_index,r,blobs)
            page_index+=1
        yield r,is_page

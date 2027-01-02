"""Content-addressed archival of graph-referenced binary assets.

No URLs are fetched. Missing external source assets are either rejected or
recorded explicitly, according to the journal's immutable closure policy.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile

import numpy as np

SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_MANIFEST = 64 * 1024 * 1024


def _sha(h):
    if not isinstance(h, str) or not SHA.fullmatch(h):
        raise ValueError("invalid asset hash")
    return h


def _size(n):
    if type(n) is not int or n < 0:
        raise ValueError("invalid asset size")
    return n


def _relative(name):
    if (not isinstance(name, str) or not name or "\\" in name or ":" in name
            or any(p in ("", ".", "..") for p in name.split("/"))
            or PurePosixPath(name).is_absolute()):
        raise ValueError("unsafe asset name")
    return name


def file_digest(path):
    h, size = hashlib.sha256(), 0
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
            size += len(block)
    return h.hexdigest(), size


class Blobs:
    def __init__(self, root, sync_dir):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.sync_dir = sync_dir

    def path(self, sha):
        sha = _sha(sha)
        path = self.root / sha[:2] / sha[2:]
        if not path.resolve().is_relative_to(self.root):
            raise ValueError("blob path escapes store")
        return path

    def verify(self, sha, size):
        path = self.path(sha)
        if not path.is_file() or path.stat().st_size != _size(size) or file_digest(path) != (sha, size):
            raise ValueError("missing or corrupt archived asset: " + sha)
        return path

    def put_file(self, source, sha, size):
        sha, size = _sha(sha), _size(size)
        dest = self.path(sha)
        if dest.exists():
            return self.verify(sha, size)
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.sync_dir(self.root)
        fd, name = tempfile.mkstemp(prefix=".blob-", dir=dest.parent)
        temp = Path(name)
        try:
            h, n = hashlib.sha256(), 0
            with os.fdopen(fd, "wb") as out, Path(source).open("rb") as src:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    n += len(block)
                    if n > size:
                        raise ValueError("asset larger than declared: " + sha)
                    h.update(block)
                    out.write(block)
                out.flush()
                os.fsync(out.fileno())
            if (h.hexdigest(), n) != (sha, size):
                raise ValueError("asset hash or size mismatch: " + sha)
            try:
                os.link(temp, dest)
            except FileExistsError:
                self.verify(sha, size)
            self.sync_dir(dest.parent)
        finally:
            temp.unlink(missing_ok=True)
        return self.verify(sha, size)


def _locate(roots, relative):
    relative = _relative(relative)
    for root in roots:
        path = root / relative
        if path.exists() or path.is_symlink():
            path = path.resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError("asset escapes supplied root: " + relative)
            return path
    return None


def archive_graph(graph, roots, blobs, *, require_external=True, external_snapshot=None):
    """Archive all referenced arrays/manifests; optionally require every external asset."""
    roots = tuple(Path(r).resolve(strict=True) for r in roots)
    objects, manifests, external, missing = {}, {}, [], []
    snapshot = None
    if external_snapshot is not None:
        snapshot={(r["manifest"],r["path"]):r for r in external_snapshot}
        if len(snapshot)!=len(external_snapshot):
            raise ValueError("duplicate external snapshot entry")
    seen_external=set()

    def add(sha, size, relative, kind, required=True):
        sha, size = _sha(sha), _size(size)
        dest = blobs.path(sha)
        if dest.exists():
            path = blobs.verify(sha, size)
        else:
            src = _locate(roots, relative)
            if src is None:
                if required:
                    raise ValueError("missing required asset: " + relative)
                return None
            path = blobs.put_file(src, sha, size)
        if sha in objects and objects[sha] != size:
            raise ValueError("conflicting asset sizes")
        objects[sha] = size
        return path

    def array(desc):
        if not isinstance(desc, dict):
            raise ValueError("invalid array descriptor")
        sha, size = _sha(desc.get("object")), _size(desc.get("bytes"))
        storage = desc.get("storage")
        if storage is None:
            path = add(sha, size, "objects/" + sha + ".npy", "npy")
            a = np.load(path, mmap_mode="r", allow_pickle=False)
            if (a.dtype.str != desc.get("dtype") or list(a.shape) != desc.get("shape")
                    or not a.flags.c_contiguous or a.dtype.kind not in "fiub"):
                raise ValueError("archived array type mismatch")
            if a.dtype.kind == "f":
                flat = a.reshape(-1)
                for start in range(0, flat.size, 1_000_000):
                    if not np.isfinite(flat[start:start+1_000_000]).all():
                        raise ValueError("non-finite archived array")
        elif storage == "instance-scale-overlay/1":
            if size > MAX_MANIFEST:
                raise ValueError("overlay exceeds archive budget")
            path = add(sha, size, "objects/" + sha + ".json", "overlay")
            raw = path.read_bytes()
            overlay = json.loads(raw)
            canonical = json.dumps(overlay, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=True, allow_nan=False).encode()
            if (not isinstance(overlay, dict) or set(overlay) != {"protocol", "base", "changes"}
                    or overlay.get("protocol") != storage or canonical != raw
                    or not isinstance(overlay["changes"], list) or len(overlay["changes"]) > 1_000_000):
                raise ValueError("invalid archived overlay")
            base = overlay.get("base")
            if not isinstance(base, dict) or set(base) != {"object", "bytes", "dtype", "shape"}:
                raise ValueError("invalid overlay base")
            if base.get("dtype") != desc.get("dtype") or base.get("shape") != desc.get("shape"):
                raise ValueError("overlay base type mismatch")
            array(base)
            original = np.load(blobs.verify(base["object"], base["bytes"]), mmap_mode="r", allow_pickle=False)
            if original.ndim != 2 or original.shape[1] != 7 or original.dtype.kind != "f":
                raise ValueError("invalid overlay base array")
            last = -1
            for row in overlay["changes"]:
                if (not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int
                        or not last < row[0] < len(original) or not isinstance(row[1], str)
                        or len(row[1]) != original.dtype.itemsize * 2
                        or any(c not in "0123456789abcdef" for c in row[1])):
                    raise ValueError("invalid archived overlay row")
                value = np.frombuffer(bytes.fromhex(row[1]), dtype=original.dtype, count=1)[0]
                if not np.isfinite(value) or value <= 0 or value == original[row[0], 4]:
                    raise ValueError("invalid archived overlay scale")
                last = row[0]
        elif storage in ("height-tiles/2", "instance-pages/1"):
            from .merkle_arrays import JsonStore, load_manifest, visit
            class ArchiveBlobs:
                def verify(self, h, n):
                    h, n = _sha(h), _size(n)
                    if blobs.path(h).exists():
                        return add(h,n,"objects/"+h+".json","paged")
                    for ext in (".json",".npy"):
                        rel="objects/"+h+ext
                        if _locate(roots,rel) is not None:
                            return add(h,n,rel,"paged")
                    raise ValueError("missing required paged object: "+h)
            proxy=ArchiveBlobs()
            proxy.verify(sha,size)
            obj=load_manifest(desc,JsonStore(proxy))
            array(obj["origin"])
            for r,_ in visit(desc,JsonStore(proxy),proxy):
                proxy.verify(r["object"],r["bytes"])
        elif storage == "height-tiles/1":
            from .height_tiles import manifest as tile_manifest, read_tile
            if size > MAX_MANIFEST:
                raise ValueError("height tile manifest exceeds archive budget")
            path = add(sha, size, "objects/" + sha + ".json", "height-tiles")
            obj = tile_manifest(desc, path)
            for tile in obj["tiles"]:
                tile_path = add(tile["object"], tile["bytes"],
                                "objects/" + tile["object"] + ".npy", "height-tile")
                read_tile(obj, tile, tile_path)
        else:
            raise ValueError("unsupported archived array storage")

    for node in graph.nodes.values():
        if node.kind in ("mesh","surface"):
            prov=node.spec()["params"].get("provenance",{})
            if prov.get("protocol")=="forge.rgbd-fusion-provenance/1":
                from .rgbd_assets import read_manifest,references
                h,n=prov["bundle_hash"],prov["bytes"]
                add(h,n,"objects/"+h+".json","rgbd-manifest")
                manifest=read_manifest(prov,blobs)
                for sha,size in references(manifest).items():
                    add(sha,size,"objects/"+sha+".png","rgbd-source")
        if node.kind in ("mesh","surface") and "streams" in node.spec()["params"]:
            from .mesh_streams import read_path
            for role,d in node.spec()["params"]["streams"].items():
                path=add(d["object"],d["bytes"],"objects/"+d["object"]+".npy","vertex-stream")
                read_path(role,d,path,decoded=False)
            continue
        if node.kind=="texture":
            from .pbr_kernel import MIMES,validate_bytes
            p=node.spec()["params"]
            path=add(p["object"],p["bytes"],"objects/"+p["object"]+MIMES[p["mime"]],"texture")
            validate_bytes(path,p)
            continue
        if node.kind == "paged_mesh":
            from .mesh_pages import visit
            class Resolver:
                def verify(self,sha,size):
                    return add(sha,size,"objects/"+sha+".json","mesh-pages")
            for r in visit(node.spec()["params"]["descriptor"],Resolver()):
                add(r["object"],r["bytes"],"objects/"+r["object"]+".json","mesh-pages")
            continue
        if node.kind != "layer":
            continue
        params = node.spec()["params"]
        for desc in params["payload"].values():
            array(desc)
        attrs = params["attributes"]
        if params["type"] != "source-closure" or "manifest_sha256" not in attrs:
            continue
        sha = _sha(attrs["manifest_sha256"])
        candidate = blobs.path(sha)
        if candidate.exists():
            size = candidate.stat().st_size
        else:
            src = _locate(roots, "assets.json")
            if src is None:
                raise ValueError("source asset manifest required: " + sha)
            size = src.stat().st_size
        if size > MAX_MANIFEST:
            raise ValueError("source asset manifest exceeds archive budget")
        path = add(sha, size, "assets.json", "manifest")
        manifest = json.loads(path.read_bytes())
        if (not isinstance(manifest, dict) or manifest.get("protocol") != "forge.world-assets/1"
                or not isinstance(manifest.get("assets"), dict)):
            raise ValueError("unsupported source asset manifest")
        if sha in manifests:
            continue
        manifests[sha] = size
        for name, entry in sorted(manifest["assets"].items()):
            name = _relative(name)
            if not isinstance(entry, dict):
                raise ValueError("invalid external asset entry")
            pin, n = _sha(entry.get("sha256")), _size(entry.get("bytes"))
            item = {"manifest": sha, "path": name, "sha256": pin, "bytes": n}
            key=(sha,name)
            seen_external.add(key)
            if snapshot is not None:
                row=snapshot.get(key)
                if (not isinstance(row,dict) or set(row)!=(set(item)|{"present"})
                        or any(row[k]!=v for k,v in item.items())
                        or type(row["present"]) is not bool
                        or (require_external and not row["present"])):
                    raise ValueError("external snapshot mismatch")
                present=row["present"]
                if present:
                    add(pin,n,name,"external",required=True)
            else:
                present = add(pin, n, name, "external", required=require_external) is not None
            external.append(dict(item, present=present))
            if not present:
                missing.append(item)

    if snapshot is not None and seen_external!=set(snapshot):
        raise ValueError("external snapshot inventory mismatch")
    return {"t": "asset-closure/1", "policy": "require" if require_external else "record-missing",
            "objects": dict(sorted(objects.items())), "manifests": dict(sorted(manifests.items())),
            "external": sorted(external, key=lambda x: (x["manifest"], x["path"])),
            "missing": sorted(missing, key=lambda x: (x["manifest"], x["path"]))}


def verify_catalog(graph, catalog, blobs, verified=None):
    """Check catalog bindings and raw bytes, without fetching external resources."""
    if not isinstance(catalog, dict) or set(catalog) != {
            "t", "policy", "objects", "manifests", "external", "missing"} \
            or catalog["t"] != "asset-closure/1" \
            or catalog["policy"] not in ("require", "record-missing"):
        raise ValueError("invalid asset catalog")
    # Re-derive declared references from the graph and archived manifests.
    # A blob added later may satisfy an older missing entry; preserve that
    # revision's original presence record rather than rewriting history.
    derived = archive_graph(graph, (), blobs, require_external=False)
    if catalog["manifests"] != derived["manifests"]:
        raise ValueError("asset manifest catalog mismatch")
    def without_presence(rows):
        return [{k:v for k,v in row.items() if k != "present"} for row in rows]
    if without_presence(catalog["external"]) != without_presence(derived["external"]):
        raise ValueError("external asset catalog mismatch")
    expected_missing = [{k:v for k,v in row.items() if k != "present"}
                        for row in catalog["external"] if row.get("present") is False]
    if catalog["missing"] != expected_missing or (catalog["policy"] == "require" and expected_missing):
        raise ValueError("invalid missing asset record")
    expected = dict(derived["manifests"])
    for node in graph.nodes.values():
        if node.kind in ("mesh","surface"):
            prov=node.spec()["params"].get("provenance",{})
            if prov.get("protocol")=="forge.rgbd-fusion-provenance/1":
                from .rgbd_assets import read_manifest,references
                expected[prov["bundle_hash"]]=prov["bytes"]
                expected.update(references(read_manifest(prov,blobs)))
        if node.kind in ("mesh","surface") and "streams" in node.spec()["params"]:
            for d in node.spec()["params"]["streams"].values():expected[d["object"]]=d["bytes"]
            continue
        if node.kind=="texture":
            p=node.spec()["params"];expected[p["object"]]=p["bytes"]
            continue
        if node.kind=="paged_mesh":
            from .mesh_pages import visit
            for r in visit(node.spec()["params"]["descriptor"],blobs):
                expected[r["object"]]=r["bytes"]
            continue
        if node.kind != "layer":
            continue
        for desc in node.spec()["params"]["payload"].values():
            expected[desc["object"]] = desc["bytes"]
            if desc.get("storage") == "instance-scale-overlay/1":
                path = blobs.verify(desc["object"], desc["bytes"])
                base = json.loads(path.read_bytes())["base"]
                expected[base["object"]] = base["bytes"]
            elif desc.get("storage") in ("height-tiles/2","instance-pages/1"):
                from .merkle_arrays import JsonStore, load_manifest, visit
                obj=load_manifest(desc,JsonStore(blobs))
                origin=obj["origin"]
                expected[origin["object"]]=origin["bytes"]
                if origin.get("storage")=="height-tiles/1":
                    from .height_tiles import manifest as flat_manifest
                    fm=flat_manifest(origin,blobs.verify(origin["object"],origin["bytes"]))
                    for tile in fm["tiles"]: expected[tile["object"]]=tile["bytes"]
                elif origin.get("storage")=="instance-scale-overlay/1":
                    base=json.loads(blobs.verify(origin["object"],origin["bytes"]).read_bytes())["base"]
                    expected[base["object"]]=base["bytes"]
                for r,_ in visit(desc,JsonStore(blobs),blobs):
                    expected[r["object"]]=r["bytes"]
            elif desc.get("storage") == "height-tiles/1":
                from .height_tiles import manifest as tile_manifest
                obj = tile_manifest(desc, blobs.verify(desc["object"], desc["bytes"]))
                for tile in obj["tiles"]:
                    expected[tile["object"]] = tile["bytes"]
    for row in catalog["external"]:
        if type(row.get("present")) is not bool:
            raise ValueError("invalid external asset presence")
        if row["present"]:
            expected[row["sha256"]] = row["bytes"]
    if catalog["objects"] != dict(sorted(expected.items())):
        raise ValueError("asset object inventory mismatch")
    verified = verified if verified is not None else set()
    for sha, size in catalog["objects"].items():
        if (sha, size) not in verified:
            blobs.verify(sha, size)
            verified.add((sha, size))
    return verified



def restore_files(graph, catalog, blobs, destination, *, require_complete=True):
    """Restore a verified source-layout asset closure into a new directory."""
    import shutil
    verify_catalog(graph, catalog, blobs)
    if require_complete and catalog["missing"]:
        raise ValueError("cannot restore a complete closure: external assets are missing")
    dest = Path(destination).absolute()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        raise FileExistsError(dest)
    files = {}
    def include(name, sha, size):
        name, sha, size = _relative(name), _sha(sha), _size(size)
        if name in files and files[name] != (sha, size):
            raise ValueError("conflicting restored asset path: " + name)
        files[name] = (sha, size)
    def array(desc):
        sha, size = desc["object"], desc["bytes"]
        storage = desc.get("storage")
        ext = ".json" if storage in ("instance-scale-overlay/1", "height-tiles/1",
                                      "height-tiles/2","instance-pages/1") else ".npy"
        include("objects/" + sha + ext, sha, size)
        if storage == "instance-scale-overlay/1":
            base = json.loads(blobs.verify(sha, size).read_bytes())["base"]
            array(base)
        elif storage in ("height-tiles/2","instance-pages/1"):
            from .merkle_arrays import JsonStore, load_manifest, visit
            obj=load_manifest(desc,JsonStore(blobs))
            array(obj["origin"])
            for r,is_page in visit(desc,JsonStore(blobs),blobs):
                include("objects/"+r["object"]+(".npy" if is_page else ".json"),r["object"],r["bytes"])
        elif storage == "height-tiles/1":
            from .height_tiles import manifest as tile_manifest
            obj = tile_manifest(desc, blobs.verify(sha, size))
            for tile in obj["tiles"]:
                include("objects/" + tile["object"] + ".npy", tile["object"], tile["bytes"])
    for node in graph.nodes.values():
        if node.kind in ("mesh","surface"):
            prov=node.spec()["params"].get("provenance",{})
            if prov.get("protocol")=="forge.rgbd-fusion-provenance/1":
                from .rgbd_assets import read_manifest,references
                include("objects/"+prov["bundle_hash"]+".json",prov["bundle_hash"],prov["bytes"])
                for h,n in references(read_manifest(prov,blobs)).items():include("objects/"+h+".png",h,n)
        if node.kind in ("mesh","surface") and "streams" in node.spec()["params"]:
            for d in node.spec()["params"]["streams"].values():
                include("objects/"+d["object"]+".npy",d["object"],d["bytes"])
            continue
        if node.kind=="texture":
            from .pbr_kernel import MIMES
            p=node.spec()["params"]
            include("objects/"+p["object"]+MIMES[p["mime"]],p["object"],p["bytes"])
            continue
        if node.kind=="paged_mesh":
            from .mesh_pages import visit
            for r in visit(node.spec()["params"]["descriptor"],blobs):
                include("objects/"+r["object"]+".json",r["object"],r["bytes"])
            continue
        if node.kind == "layer":
            for desc in node.spec()["params"]["payload"].values():
                array(desc)
    for sha, size in catalog["manifests"].items():
        name = "assets.json" if len(catalog["manifests"]) == 1 else "manifests/" + sha + ".json"
        include(name, sha, size)
    for item in catalog["external"]:
        if item["present"]:
            include(item["path"], item["sha256"], item["bytes"])
    temp = Path(tempfile.mkdtemp(prefix=".dissection-restore-", dir=dest.parent))
    try:
        for name, (sha, size) in sorted(files.items()):
            src = blobs.verify(sha, size)
            out = temp / name
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, out)  # Never hardlink writable output to immutable blobs.
            if file_digest(out) != (sha, size):
                raise ValueError("restored asset verification failed")
        if dest.exists():
            raise FileExistsError(dest)
        temp.rename(dest)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return dest

"""Confined asset dependency reads and unambiguous source-closure fingerprints.

Callers select the allowed root. Relative references may traverse to a sibling
inside that root, but never escape it or follow symlinks. No network I/O occurs.
"""
from __future__ import annotations

import hashlib
import errno
import json
import ntpath
import os
import stat
from pathlib import Path, PureWindowsPath

LINE_LIMIT = 1024 * 1024
DEPENDENCY_LIMIT = 32 * 1024 * 1024


class AssetPathError(ValueError):
    pass


def _parts(name: str, base: str = "") -> str:
    if not isinstance(name, str) or not name or any(ord(c) < 32 for c in name):
        raise AssetPathError("invalid asset reference")
    if ntpath.splitdrive(name)[0] or name.startswith(("/", "\\")):
        raise AssetPathError("absolute asset reference")
    stack = []
    for part in (base + "/" + name).replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not stack:
                raise AssetPathError("asset reference escapes the selected root")
            stack.pop()
            continue
        if ":" in part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved():
            raise AssetPathError("invalid asset path component")
        stack.append(part)
    if not stack:
        raise AssetPathError("asset reference is not a file")
    return "/".join(stack)


def _nofollow(name, flags, **kwargs):
    try:
        return os.open(name, flags, **kwargs)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise AssetPathError("symlinks and non-directory path components are not allowed") from exc
        raise


class AssetRoot:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise AssetPathError("asset root must be a directory")

    def source_name(self, path) -> str:
        # Do not resolve the source through a symlink before applying the
        # no-follow policy. An explicitly selected root is the trust boundary.
        path = Path(os.path.abspath(path))
        try:
            name = path.relative_to(self.root).as_posix()
        except ValueError as exc:
            raise AssetPathError("source is outside the selected asset root") from exc
        return _parts(name)

    def reference(self, name, base="") -> str:
        return _parts(name, base)

    def open(self, name):
        parts = _parts(name).split("/")
        if os.name == "posix" and hasattr(os, "O_NOFOLLOW") and os.open in os.supports_dir_fd:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            fd = _nofollow(self.root, flags)
            try:
                for part in parts[:-1]:
                    new_fd = _nofollow(part, flags, dir_fd=fd)
                    os.close(fd)
                    fd = new_fd
                leaf = _nofollow(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            finally:
                os.close(fd)
            if not stat.S_ISREG(os.fstat(leaf).st_mode):
                os.close(leaf)
                raise AssetPathError("asset reference is not a regular file")
            return os.fdopen(leaf, "rb")
        path = self.root
        for part in parts:
            path = path / part
            if path.is_symlink():
                raise AssetPathError("symlinks are not allowed in asset paths")
        path = path.resolve(strict=True)
        if not path.is_relative_to(self.root) or not path.is_file():
            raise AssetPathError("asset reference escapes root or is not a file")
        f = path.open("rb")
        if not os.path.samestat(os.fstat(f.fileno()), path.stat()):
            f.close()
            raise AssetPathError("asset changed while opening")
        return f

    def lines(self, name):
        """Stream source lines with a bounded line size and change detection."""
        with self.open(name) as f:
            before = os.fstat(f.fileno())
            while True:
                raw = f.readline(LINE_LIMIT + 1)
                if not raw:
                    break
                if len(raw) > LINE_LIMIT:
                    raise AssetPathError("asset line exceeds the configured limit")
                yield raw
            after = os.fstat(f.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise AssetPathError("source changed during read")

    def read_dependency(self, name, base=""):
        relative = self.reference(name, base)
        with self.open(relative) as f:
            before = os.fstat(f.fileno())
            if before.st_size > DEPENDENCY_LIMIT:
                raise AssetPathError("dependency exceeds the configured size limit")
            data = f.read(DEPENDENCY_LIMIT + 1)
            after = os.fstat(f.fileno())
            if (len(data) > DEPENDENCY_LIMIT or (before.st_size, before.st_mtime_ns, before.st_ino)
                    != (after.st_size, after.st_mtime_ns, after.st_ino)):
                raise AssetPathError("dependency changed or exceeds the size limit")
        return data, {"path": relative, "sha256": hashlib.sha256(data).hexdigest(),
                      "bytes": len(data), "status": "present"}


def closure_digest(source_sha256, source_bytes, dependencies):
    """Hash a length-delimited canonical manifest, not concatenated file bytes."""
    manifest = {"protocol": "forge.asset-closure/1", "source_sha256": source_sha256,
                "source_bytes": source_bytes, "dependencies": dependencies}
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                     allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

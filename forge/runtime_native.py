"""Native (C) runtime for the movie and game targets, built on first use.

The kernel in runtime_native.c does what forge.runtime.FastRuntime does, one pixel
at a time, across every core (OpenMP). It compiles with the system C compiler
into a per-user cache the first time it's needed. If there's no compiler, or
the build fails, callers get None and fall back to the Python runtime, which
stays the reference the native output is tested against. Set FORGE_NATIVE=0 to
turn it off.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

_SRC = Path(__file__).with_name("runtime_native.c")
_LIB = None
_TRIED = False


def _cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return Path(base) / "forge" / "runtime_native"


def load():
    """Return the compiled kernel, or None if no C compiler could build it."""
    global _LIB, _TRIED
    if _LIB is not None or _TRIED:
        return _LIB
    _TRIED = True
    if os.environ.get("FORGE_NATIVE", "1") == "0":   # opt out: always use the Python runtime
        return None
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        return None
    src = _SRC.read_bytes()
    tag = hashlib.sha256(src + cc.encode()).hexdigest()[:16]
    out = _cache_dir() / f"forge_runtime_{tag}.so"
    if not out.exists():
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
        except OSError:        # unwritable cache: build in a temporary folder for this process
            out = Path(tempfile.mkdtemp(prefix="forge_native_")) / out.name
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d) / out.name
            # tuned for this machine with OpenMP if possible, then plain OpenMP, then single thread
            for flags in (["-fopenmp", "-march=native"], ["-fopenmp"], []):
                try:
                    r = subprocess.run([cc, "-O3", "-fPIC", "-shared", "-ffp-contract=fast", "-ffast-math", *flags, str(_SRC), "-o", str(tmp), "-lm"],
                                       capture_output=True, timeout=120)
                except (OSError, subprocess.TimeoutExpired):
                    return None
                if r.returncode == 0:
                    try:
                        shutil.move(str(tmp), out)
                    except OSError:
                        return None
                    break
            else:
                return None
    try:
        lib = ctypes.CDLL(str(out))
    except OSError:
        return None
    f = lib.forge_render
    P = ctypes.c_void_p
    f.argtypes = [ctypes.c_int, ctypes.c_int, P, P, P, P, ctypes.c_float, ctypes.c_float,
                  ctypes.c_int, P, P, P, P, P, P, P,
                  ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int,
                  P, P, P, P, P, P, P, P, ctypes.c_int]
    f.restype = None
    g = lib.forge_render_live
    g.argtypes = [ctypes.c_int, ctypes.c_int, P, P, P, P, ctypes.c_float, ctypes.c_float,
                  ctypes.c_int, P, P, P, ctypes.c_int, ctypes.c_float, P, P, ctypes.c_float, ctypes.c_float,
                  P, P, ctypes.c_int]
    g.restype = None
    y = lib.forge_rgb_to_yuv420
    y.argtypes = [ctypes.c_int, ctypes.c_int, P, P, ctypes.c_int]
    y.restype = None
    _LIB = lib
    return lib


class NativeRuntime:
    """Drop-in for FastRuntime.render_srgb8, backed by the C kernel."""

    def __init__(self, fast, threads: int | None = None):
        lib = load()
        if lib is None:
            raise RuntimeError("no C compiler available for the native runtime")
        self.fast, self.f = fast, lib.forge_render
        self.threads = int(threads or os.cpu_count() or 1)
        sc = fast.scene
        f32 = lambda a: np.ascontiguousarray(a, dtype=np.float32)
        self.centers = f32([s.center for s in sc.spheres] or np.zeros((0, 3)))
        self.radii = f32([s.radius for s in sc.spheres] or np.zeros(0))
        self.salb = f32([fast.albedo[sc.object_material[k]] for k in range(len(sc.spheres))] or np.zeros((0, 3)))
        self.grids = f32(np.concatenate([g.reshape(-1) for g in fast.grids]) if fast.grids else np.zeros(1))
        self.nt = np.ascontiguousarray([g.shape[0] for g in fast.grids] or [0], dtype=np.int32)
        self.nphi = np.ascontiguousarray([g.shape[1] for g in fast.grids] or [0], dtype=np.int32)
        offs = np.cumsum([0] + [g.size for g in fast.grids])[:-1] if fast.grids else [0]
        self.goff = np.ascontiguousarray(offs, dtype=np.int64)
        g = fast.ground
        self.has_ground = int(g is not None and bool(sc.planes))
        if self.has_ground:
            self.gy, self.gcx, self.gcz, self.ghalf = float(g["y"]), float(g["centre"][0]), float(g["centre"][1]), float(g["half"])
            self.gn = int(g["grid"].shape[0])
            self.ggrid = f32(g["grid"])
            self.galb = f32(fast.albedo[sc.object_material[len(sc.spheres)]])
        else:
            self.gy = self.gcx = self.gcz = 0.0
            self.ghalf, self.gn = 1.0, 1
            self.ggrid, self.galb = f32(np.zeros(3)), f32(np.zeros(3))
        views = getattr(fast, "views", None) or [None] * len(sc.spheres)
        self.vdims = np.ascontiguousarray([list(v.shape[:4]) if v is not None else [0, 0, 0, 0] for v in views]
                                          or [[0, 0, 0, 0]], dtype=np.int32)
        vs = [v.reshape(-1) for v in views if v is not None]
        self.views = f32(np.concatenate(vs) if vs else np.zeros(1))
        sizes = [0 if v is None else v.size for v in views]
        self.voff = np.ascontiguousarray(np.cumsum([0] + sizes)[:-1] if views else [0], dtype=np.int64)
        self.sky = f32(fast.sky)
        if fast._lut is None:
            fast.render_srgb8()   # builds the LUT
        self.lut = np.ascontiguousarray(fast._lut, dtype=np.uint8)

    def render_srgb8(self, camera=None) -> np.ndarray:
        cam = camera or self.fast.scene.camera
        w, h = cam.width, cam.height
        eye = np.asarray(cam.position, dtype=np.float64)
        fwd = np.asarray(cam.look_at, dtype=np.float64) - eye
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, np.asarray(cam.up, dtype=np.float64)); right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        half = float(np.tan(np.radians(cam.fov_deg) / 2))
        out = np.empty((h, w, 3), dtype=np.uint8)
        v = lambda a: np.ascontiguousarray(a, dtype=np.float32).ctypes.data
        keep = [np.ascontiguousarray(x, dtype=np.float32) for x in (eye, fwd, right, up)]
        self.f(w, h, *[k.ctypes.data for k in keep], half, w / h,
               len(self.radii), self.centers.ctypes.data, self.radii.ctypes.data, self.salb.ctypes.data,
               self.grids.ctypes.data, self.nt.ctypes.data, self.nphi.ctypes.data, self.goff.ctypes.data,
               self.has_ground, self.gy, self.gcx, self.gcz, self.ghalf, self.gn,
               self.ggrid.ctypes.data, self.galb.ctypes.data, self.sky.ctypes.data,
               self.vdims.ctypes.data, self.views.ctypes.data, self.voff.ctypes.data,
               self.lut.ctypes.data, out.ctypes.data, self.threads)
        return out

    def render_yuv420(self, camera=None) -> np.ndarray:
        """One frame as 8-bit YUV 4:2:0 (BT.709, limited range), ready for the encoder."""
        rgb = self.render_srgb8(camera)
        return rgb_to_yuv420(rgb, self.threads)


def rgb_to_yuv420(rgb: np.ndarray, threads: int = 1) -> np.ndarray:
    """sRGB 8-bit (h, w, 3) to planar YUV 4:2:0 bytes, BT.709 limited range, in C."""
    lib = load()
    if lib is None:
        raise RuntimeError("no C compiler available for the native runtime")
    h, w = rgb.shape[:2]
    if w % 2 or h % 2:
        raise ValueError("YUV 4:2:0 needs an even width and height")
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    out = np.empty(w * h * 3 // 2, dtype=np.uint8)
    lib.forge_rgb_to_yuv420(w, h, rgb.ctypes.data, out.ctypes.data, int(threads))
    return out

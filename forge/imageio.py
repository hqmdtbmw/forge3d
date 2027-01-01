"""Dependency-free PNG output for linear-radiance images."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np

from .score.image import linear_to_srgb


def write_png(path: str | Path, linear: np.ndarray) -> None:
    """Write an (H, W, 3) linear-radiance image as an 8-bit sRGB PNG."""
    img = np.asarray(linear, dtype=np.float64)
    if img.ndim != 3 or img.shape[2] != 3:
        raise ValueError(f"expected (H, W, 3), got {img.shape}")
    px = np.round(linear_to_srgb(img) * 255).astype(np.uint8)
    h, w, _ = px.shape
    raw = b"".join(b"\x00" + px[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    Path(path).write_bytes(png)

"""Generate the PWA icons for orateloop using only the Python standard library."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
SIZES = (192, 512)

BACKGROUND = (15, 118, 110)  # Teal accent.
FOREGROUND = (255, 253, 248)  # Warm white.


def _blend(background: tuple[int, int, int], foreground: tuple[int, int, int], alpha: float) -> bytes:
    return bytes(
        round(bg + (fg - bg) * alpha)
        for bg, fg in zip(background, foreground, strict=False)
    )


def _render(size: int) -> bytes:
    """Draw a bold centered O ring on the accent colour, with smooth edges."""
    pixels = bytearray()
    center = (size - 1) / 2.0
    outer_radius = size * 0.265
    inner_radius = size * 0.155
    edge = 1.1

    for y in range(size):
        for x in range(size):
            distance = math.hypot(x - center, y - center)
            outer = max(0.0, min(1.0, outer_radius - distance + edge))
            inner_hole = max(0.0, min(1.0, distance - inner_radius + edge))
            alpha = outer * inner_hole
            pixels.extend(_blend(BACKGROUND, FOREGROUND, alpha))
    return bytes(pixels)


def _chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def _png(size: int, pixels: bytes) -> bytes:
    rows = bytearray()
    stride = size * 3
    for y in range(size):
        rows.append(0)  # Filter type: None.
        rows.extend(pixels[y * stride : (y + 1) * stride])

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _chunk(b"IEND", b"")
    )


def main() -> None:
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        path = STATIC_DIR / f"icon-{size}.png"
        path.write_bytes(_png(size, _render(size)))
        print(f"wrote {path.relative_to(ROOT)} ({size}x{size})")


if __name__ == "__main__":
    main()

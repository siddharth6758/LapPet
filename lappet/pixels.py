"""A tiny pixel-art canvas and a dependency-free PNG writer.

Art is authored on a small integer grid (32x32 for the pet, 16x16 for props)
and upscaled with nearest-neighbour at draw time, which is what gives the
chunky retro look. Keeping this module Qt-free means the artwork can be
generated and tested without a display.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

RGBA = tuple[int, int, int, int]
CLEAR: RGBA = (0, 0, 0, 0)


class Canvas:
    """A small grid of RGBA pixels with just enough drawing primitives."""

    def __init__(self, w: int = 32, h: int = 32) -> None:
        self.w = w
        self.h = h
        self.px: list[list[RGBA]] = [[CLEAR] * w for _ in range(h)]

    # ------------------------------------------------------------ drawing --
    def set(self, x: int, y: int, color: RGBA) -> None:
        """Plot one pixel. Out-of-range and fully transparent writes are no-ops."""
        if color[3] and 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = color

    def get(self, x: int, y: int) -> RGBA:
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y][x]
        return CLEAR

    def rect(self, x0: int, y0: int, x1: int, y1: int, color: RGBA) -> None:
        """Filled rectangle, inclusive of both corners."""
        for y in range(min(y0, y1), max(y0, y1) + 1):
            for x in range(min(x0, x1), max(x0, x1) + 1):
                self.set(x, y, color)

    def ellipse(self, cx: int, cy: int, rx: float, ry: float, color: RGBA) -> None:
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
                dx = (x - cx) / max(rx, 0.5)
                dy = (y - cy) / max(ry, 0.5)
                if dx * dx + dy * dy <= 1.08:
                    self.set(x, y, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: RGBA) -> None:
        """Bresenham, for tails and other thin bits."""
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, color)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    # ----------------------------------------------------------- finishing --
    def outline(self, color: RGBA) -> None:
        """Grow a one-pixel border around the silhouette.

        Runs last, over a flat-coloured drawing, which is what makes the
        shapes read as a single character rather than a pile of blobs.
        """
        edges = [
            (x, y)
            for y in range(self.h)
            for x in range(self.w)
            if not self.px[y][x][3]
            and any(self.get(x + dx, y + dy)[3] for dx, dy in
                    ((1, 0), (-1, 0), (0, 1), (0, -1)))
        ]
        for x, y in edges:
            self.px[y][x] = color

    def flip_h(self) -> "Canvas":
        out = Canvas(self.w, self.h)
        out.px = [list(reversed(row)) for row in self.px]
        return out

    def is_empty(self) -> bool:
        return not any(p[3] for row in self.px for p in row)

    def colors(self) -> set[RGBA]:
        return {p for row in self.px for p in row if p[3]}


# ------------------------------------------------------------- png output ---
def _chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def encode_png(canvas: Canvas) -> bytes:
    """8-bit RGBA PNG. No filtering: these images are tiny."""
    raw = bytearray()
    for row in canvas.px:
        raw.append(0)  # filter type 0 (None) for this scanline
        for r, g, b, a in row:
            raw += bytes((r, g, b, a))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )


def write_png(path: Path, canvas: Canvas) -> Path:
    path.write_bytes(encode_png(canvas))
    return path

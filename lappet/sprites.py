"""Sprite loading and drawing.

Artwork is authored small and upscaled by a whole number with
nearest-neighbour filtering, so it stays crisply pixelated. Each
(name, size, dpr) combination is rasterised once and cached, so the 60 fps
paint loop only ever blits.

The effects drawn in code here — shadow, emote bubbles — are drawn on the same
pixel grid as the sprites so they do not look out of place beside them.
"""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import assets


def pixel_scale(art_size: int, target: float, dpr: float = 1.0) -> int:
    """Whole-number upscale factor from source art to on-screen size."""
    return max(1, round(target * dpr / max(1, art_size)))


class SpriteCache:
    """Rasterised artwork, looked up in ``dir`` and then in ``fallback``.

    A pet pack only ships the animal's own frames; the ball, bone and bowl are
    shared, so the fallback is where those are found.
    """

    def __init__(self, directory: Path, fallback: Path | None = None) -> None:
        self.dir = directory
        self.fallback = fallback
        self._pixmaps: dict[tuple[str, int, float], QPixmap | None] = {}
        self._scales: dict[tuple[str, int, float], int] = {}
        self._art_sizes: dict[str, int] = {}

    def set_dir(self, directory: Path) -> None:
        """Point at different artwork, dropping anything cached from the old."""
        if directory != self.dir:
            self.dir = directory
            self.clear()

    def resolve(self, name: str) -> Path | None:
        path = assets.resolve(self.dir, name)
        if path is None and self.fallback is not None:
            path = assets.resolve(self.fallback, name)
        return path

    def pixmap(self, name: str, size: int, dpr: float = 1.0) -> QPixmap | None:
        key = (name, size, round(dpr, 2))
        if key in self._pixmaps:
            return self._pixmaps[key]
        pm, scale = self._build(name, size, dpr)
        self._pixmaps[key] = pm
        self._scales[key] = scale
        return pm

    def _build(self, name: str, size: int, dpr: float) -> tuple[QPixmap | None, int]:
        path = self.resolve(name)
        if path is None:
            return None, 1

        if path.suffix.lower() == ".svg":
            # Vector art a user dropped in: render it smoothly at full size.
            renderer = QSvgRenderer(str(path))
            if not renderer.isValid():
                return None, 1
            px = max(1, int(size * dpr))
            pm = QPixmap(px, px)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            renderer.render(p, QRectF(0, 0, px, px))
            p.end()
            pm.setDevicePixelRatio(dpr)
            return pm, 1

        img = QImage(str(path))
        if img.isNull():
            return None, 1
        art = max(img.width(), img.height())
        scale = pixel_scale(art, size, dpr)
        out = art * scale
        # FastTransformation is nearest-neighbour: no blending between pixels,
        # which is the whole point of pixel art.
        scaled = img.scaled(out, out, Qt.KeepAspectRatio, Qt.FastTransformation)
        pm = QPixmap.fromImage(scaled)
        pm.setDevicePixelRatio(out / max(1.0, float(size)))
        return pm, scale

    def art_size(self, name: str) -> int:
        """Native pixel size of the artwork on disk, or 0 if there is none.

        Lets the caller size the sprite from whatever art is installed rather
        than assuming the built-in dimensions.
        """
        if name in self._art_sizes:
            return self._art_sizes[name]
        path = self.resolve(name)
        size = 0
        if path is not None and path.suffix.lower() != ".svg":
            img = QImage(str(path))
            if not img.isNull():
                size = max(img.width(), img.height())
        self._art_sizes[name] = size
        return size

    def scale_for(self, name: str, size: int, dpr: float = 1.0) -> int:
        """The upscale factor used for ``name``, for snapping to the grid.

        Reads from the same cache the pixmaps use, so it is safe to call every
        frame.
        """
        key = (name, size, round(dpr, 2))
        if key not in self._scales:
            self.pixmap(name, size, dpr)
        return self._scales.get(key, 1)

    def clear(self) -> None:
        self._pixmaps.clear()
        self._scales.clear()
        self._art_sizes.clear()


def snap(value: float, grid: int) -> float:
    """Round to the pixel grid so upscaled art never lands half a pixel off."""
    grid = max(1, int(grid))
    return round(value / grid) * grid


def draw_centered(
    painter: QPainter, pm: QPixmap | None, cx: float, cy: float, size: float
) -> None:
    if pm is None:
        return
    painter.drawPixmap(QRectF(cx - size / 2, cy - size / 2, size, size).toRect(), pm)


def draw_shadow(
    painter: QPainter, cx: float, cy: float, width: float, lift: float, grid: int = 3
) -> None:
    """Blocky ground shadow; shrinks as the pet leaves the ground."""
    t = max(0.0, min(1.0, 1.0 - lift / 50.0))
    w = width * (0.42 + 0.34 * t)
    alpha = int(70 * (0.3 + 0.7 * t))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(0, 0, 0, alpha))
    x = snap(cx, grid)
    y = snap(cy, grid)
    for row, frac in enumerate((0.72, 1.0, 0.72)):
        rw = snap(w * frac, grid)
        painter.drawRect(
            QRectF(x - rw / 2, y + (row - 1) * grid, rw, grid).toRect()
        )


# --------------------------------------------------------------- glyphs -----
# Tiny bitmaps so the status bubbles match the pixel art instead of using
# antialiased text and curves.
GLYPHS: dict[str, list[str]] = {
    "z": [
        "####",
        "...#",
        "..#.",
        ".#..",
        "####",
    ],
    "!": [
        "#",
        "#",
        "#",
        ".",
        "#",
    ],
    "heart": [
        ".##.##.",
        "#######",
        "#######",
        ".#####.",
        "..###..",
        "...#...",
    ],
    "dots": [
        "#.#.#",
    ],
}


def draw_glyph(
    painter: QPainter, glyph: str, x: float, y: float, grid: int, color: QColor
) -> None:
    """Blit a glyph bitmap with ``grid``-sized square pixels, centred on x, y."""
    rows = GLYPHS[glyph]
    w = len(rows[0]) * grid
    h = len(rows) * grid
    ox = snap(x - w / 2, grid)
    oy = snap(y - h / 2, grid)
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    for ry, row in enumerate(rows):
        run_start = None
        for rx in range(len(row) + 1):
            on = rx < len(row) and row[rx] == "#"
            if on and run_start is None:
                run_start = rx
            elif not on and run_start is not None:
                painter.drawRect(
                    QRectF(ox + run_start * grid, oy + ry * grid,
                           (rx - run_start) * grid, grid).toRect()
                )
                run_start = None


def draw_emote(
    painter: QPainter, emote: str, cx: float, cy: float, phase: float, grid: int = 3
) -> None:
    """Little status bubble floating above the pet.

    Every branch must leave the painter's opacity back at 1.0 - the pet is
    drawn after these and would otherwise fade with them.
    """
    x = cx
    y = cy + snap(math.sin(phase * 3.0) * grid, grid)

    if emote == "zzz":
        for i in range(3):
            off = (phase * 10 + i * 9) % 27
            painter.setOpacity(max(0.0, 1.0 - off / 27.0))
            draw_glyph(
                painter, "z",
                x + 4 + off * 0.5, y - off,
                max(1, grid - 1 + (i > 1)),
                QColor(150, 180, 225),
            )
        painter.setOpacity(1.0)
        return

    if emote == "heart":
        draw_glyph(painter, "heart", x, y, grid, QColor(233, 88, 120))
        return

    if emote == "hungry":
        w, h = 9 * grid, 7 * grid
        bx, by = snap(x - w / 2, grid), snap(y - h / 2, grid)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(252, 250, 245, 225))
        painter.drawRect(QRectF(bx, by, w, h).toRect())
        painter.setBrush(QColor(90, 90, 110))
        painter.drawRect(QRectF(bx + grid, by + h, grid, grid).toRect())
        draw_glyph(painter, "dots", x, y, grid, QColor(90, 90, 110))
        return

    if emote == "bump":
        draw_glyph(painter, "!", x, y, grid, QColor(255, 205, 80))
        return

    if emote == "sniff":
        painter.setPen(Qt.NoPen)
        for i in range(3):
            t = (phase * 1.6 + i * 0.33) % 1.0
            painter.setOpacity(max(0.0, 1.0 - t))
            painter.setBrush(QColor(205, 205, 215))
            s = grid * (1 + int(t * 2))
            painter.drawRect(
                QRectF(snap(x + 6 + t * 14, grid), snap(y + 6 - t * 16, grid), s, s).toRect()
            )
        painter.setOpacity(1.0)

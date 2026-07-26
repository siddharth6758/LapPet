"""Recover true pixel art from a big rendered image.

Image generators do not draw pixel art, they draw a picture *of* pixel art:
a 2048x2048 render in which every "pixel" is a 50-pixel block, on a flat
background because they cannot do transparency. Feeding that to LapPet would
upscale an already-upscaled image and lose the whole point.

This puts it back on its own grid:

    python tools/pixelate.py render.png -o sprite.png

1. The backdrop is keyed out. Not by exact colour - generators emit gradients
   and compression noise - but by sampling the corners and allowing a
   tolerance around them.
2. The drawing is cropped to what is left.
3. Its native resolution is measured, by asking which size reproduces the
   original most closely when scaled back up. Fine grids always fit better, so
   the answer is the *smallest* size that is within a whisker of the best.
4. It is downscaled to that size and each pixel snapped back to a colour the
   original actually used, which removes the soft halo the downscale leaves.
5. The result is padded to a square with its feet on the ground line, which is
   the shape LapPet draws.

``animate_sprite.py`` runs all of this for you when it is handed something too
big to be a sprite; this is here for when you want to see or tune the result.
"""

from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lappet.pixels import Canvas  # noqa: E402

# Anything at least this wide is a render of a sprite, not a sprite.
BIG_ENOUGH_TO_BE_A_RENDER = 256

# How much worse than the best fit a resolution may be and still be preferred
# for being coarser. Set by hand against the four sample renders: the true grid
# lands within a few percent of the finest grid's error, and half-size grids
# (which look right but drop every other pixel) do not.
GRID_TOLERANCE = 1.10


def _colour(image, x: int, y: int) -> tuple[int, int, int, int]:
    """One pixel as (r, g, b, a).

    Via pixel() rather than pixelColor(): this runs millions of times over a
    full-size render, and building a QColor for each one dominates everything
    else the tool does.
    """
    p = image.pixel(x, y)          # 0xAARRGGBB
    return (p >> 16) & 255, (p >> 8) & 255, p & 255, (p >> 24) & 255


def background_refs(image) -> list[tuple[int, int, int, int]]:
    """The backdrop colour, sampled at the four corners.

    Four rather than one because these backgrounds are often a gradient, so no
    single colour describes the whole thing.
    """
    w, h = image.width(), image.height()
    return [_colour(image, x, y)
            for x, y in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2))]


def is_background(px: tuple[int, int, int, int],
                  refs: list[tuple[int, int, int, int]],
                  tolerance: int = 70) -> bool:
    """Near one of the corner colours, or unmistakably the magenta key."""
    if px[3] == 0:
        return True
    for r in refs:
        if abs(px[0] - r[0]) + abs(px[1] - r[1]) + abs(px[2] - r[2]) <= tolerance:
            return True
    # Belt and braces for the colour everyone is told to use as a key: red and
    # blue high, green low. No animal is that colour.
    return px[0] > 150 and px[2] > 130 and px[1] < 90


def key_background(image, tolerance: int = 70):
    """Make the backdrop transparent, and crop to what is left.

    Done at full resolution and before any downscaling: shrink first and the
    backdrop blends into the animal's outline, leaving a pink fringe that no
    later keying can tell from the drawing.
    """
    from PySide6.QtGui import QColor, QImage

    refs = background_refs(image)
    out = QImage(image)
    clear = QColor(0, 0, 0, 0)
    verdict: dict[tuple[int, int, int, int], bool] = {}

    left = top = 1 << 30
    right = bottom = -1
    for y in range(image.height()):
        for x in range(image.width()):
            px = _colour(image, x, y)
            drop = verdict.get(px)
            if drop is None:
                drop = verdict[px] = is_background(px, refs, tolerance)
            if drop:
                out.setPixelColor(x, y, clear)
            else:
                left = min(left, x)
                right = max(right, x)
                top = min(top, y)
                bottom = max(bottom, y)
    if right < 0:
        raise SystemExit(
            "everything in that image looked like background - try a lower "
            "--tolerance, or check the subject is not the same colour as the backdrop"
        )
    return out.copy(left, top, right - left + 1, bottom - top + 1)


# How wide the two images are compared at. Every candidate is still squeezed
# out of the *full* crop - shrinking first hands the search a copy whose blocks
# are already irregular, and then nothing fits. Only the comparison is done
# small, because Qt's rescaling is cheap and reading pixels from Python is not.
COMPARE_WIDTH = 240


def _difference(a, b, stride: int = 2) -> float:
    total = count = 0
    for y in range(0, a.height(), stride):
        for x in range(0, a.width(), stride):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if pa != pb:
                total += (
                    abs(((pa >> 16) & 255) - ((pb >> 16) & 255))
                    + abs(((pa >> 8) & 255) - ((pb >> 8) & 255))
                    + abs((pa & 255) - (pb & 255))
                    + abs(((pa >> 24) & 255) - ((pb >> 24) & 255))
                )
            count += 1
    return total / max(1, count)


def native_size(crop, low: int = 20, high: int = 64) -> tuple[int, int]:
    """The grid the artwork was really drawn on.

    Each candidate size is squeezed out of the crop and blown back up; the one
    that comes back closest to the original is the grid it was drawn on. A
    finer grid can always reproduce the original more exactly, so the lowest
    error alone would just return ``high`` every time - the answer is the
    coarsest grid that still fits almost as well.
    """
    from PySide6.QtCore import Qt

    cw, ch = crop.width(), crop.height()
    scale = min(1.0, COMPARE_WIDTH / cw)
    rw, rh = max(1, round(cw * scale)), max(1, round(ch * scale))
    reference = crop.scaled(rw, rh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    errors = {}
    for n in range(low, high + 1):
        m = max(1, round(n * ch / cw))
        back = (
            crop.scaled(n, m, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                .scaled(rw, rh, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        )
        errors[n] = _difference(reference, back)

    best = min(errors.values())
    n = min(k for k, v in errors.items() if v <= best * GRID_TOLERANCE)
    return n, max(1, round(n * ch / cw))


def dominant_palette(crop, count: int = 16) -> list[tuple[int, int, int]]:
    """The colours the drawing is actually made of."""
    seen: collections.Counter = collections.Counter()
    sx, sy = max(1, crop.width() // 120), max(1, crop.height() // 120)
    for y in range(0, crop.height(), sy):
        for x in range(0, crop.width(), sx):
            r, g, b, a = _colour(crop, x, y)
            if a > 200:
                seen[(r // 8 * 8, g // 8 * 8, b // 8 * 8)] += 1
    return [c for c, _ in seen.most_common(count)] or [(0, 0, 0)]


def snap_to_palette(image, palette: list[tuple[int, int, int]]) -> Canvas:
    """Quantise, and make the half-transparent edge pixels one or the other.

    Averaging pixels down leaves a soft rim of in-between colours, which is
    exactly what pixel art does not have.
    """
    out = Canvas(image.width(), image.height())
    for y in range(image.height()):
        for x in range(image.width()):
            r, g, b, a = _colour(image, x, y)
            if a < 128:
                continue
            best = min(
                palette,
                key=lambda c: (c[0] - r) ** 2 + (c[1] - g) ** 2 + (c[2] - b) ** 2,
            )
            out.px[y][x] = (*best, 255)
    return out


def remove_specks(canvas: Canvas, keep_fraction: float = 0.05) -> Canvas:
    """Drop anything not joined to the animal.

    Generators like to add a sparkle or a stray dot. One below the feet is
    worse than untidy: the leg finder reads the bottom row of the drawing, and
    a speck down there means it reads the speck instead and finds no legs.
    """
    seen = [[False] * canvas.w for _ in range(canvas.h)]
    blobs: list[list[tuple[int, int]]] = []
    for sy in range(canvas.h):
        for sx in range(canvas.w):
            if seen[sy][sx] or not canvas.px[sy][sx][3]:
                continue
            stack, blob = [(sx, sy)], []
            seen[sy][sx] = True
            while stack:
                x, y = stack.pop()
                blob.append((x, y))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if (0 <= nx < canvas.w and 0 <= ny < canvas.h
                            and not seen[ny][nx] and canvas.px[ny][nx][3]):
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            blobs.append(blob)

    if not blobs:
        return canvas
    biggest = max(len(b) for b in blobs)
    out = Canvas(canvas.w, canvas.h)
    for blob in blobs:
        if len(blob) >= biggest * keep_fraction:
            for x, y in blob:
                out.px[y][x] = canvas.px[y][x]
    return out


def square_up(canvas: Canvas, footing: float = 0.92) -> Canvas:
    """Centre the drawing on a square canvas with its feet on the ground line.

    LapPet draws square frames and puts the ground shadow near the bottom, so
    the art has to sit where the shadow expects it.
    """
    rows = [y for y in range(canvas.h) if any(p[3] for p in canvas.px[y])]
    cols = [x for x in range(canvas.w) if any(canvas.px[y][x][3] for y in range(canvas.h))]
    if not rows:
        return canvas
    art_w, art_h = cols[-1] - cols[0] + 1, rows[-1] - rows[0] + 1

    # Big enough that the feet land on the ground line without the head being
    # pushed off the top.
    size = max(art_w, art_h, -(-art_h * 1000 // int(footing * 1000)))
    out = Canvas(size, size)
    ox = (size - art_w) // 2
    oy = round(size * footing) - art_h
    for y in range(art_h):
        for x in range(art_w):
            px = canvas.px[rows[0] + y][cols[0] + x]
            if px[3]:
                out.set(ox + x, oy + y, px)
    return out


def to_sprite(image, tolerance: int = 70, size: int | None = None,
              colours: int = 16, verbose: bool = True) -> Canvas:
    """The whole pipeline: a big render in, a square pixel sprite out."""
    from PySide6.QtCore import Qt

    crop = key_background(image, tolerance)
    if size:
        n, m = size, max(1, round(size * crop.height() / crop.width()))
    else:
        n, m = native_size(crop)
    if verbose:
        print(f"  subject {crop.width()}x{crop.height()} -> native grid {n}x{m}")
    small = crop.scaled(n, m, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    cleaned = remove_specks(snap_to_palette(small, dominant_palette(crop, colours)))
    sprite = square_up(cleaned)
    if verbose:
        print(f"  squared up to {sprite.w}x{sprite.h}")
    return sprite


def looks_like_a_render(image) -> bool:
    return max(image.width(), image.height()) >= BIG_ENOUGH_TO_BE_A_RENDER


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtGui import QImage
    from lappet.pixels import write_png

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("render", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--tolerance", type=int, default=70,
                    help="how far from the corner colour still counts as backdrop")
    ap.add_argument("--size", type=int, help="force the native width instead of measuring it")
    ap.add_argument("--colours", type=int, default=16, help="palette size (default 16)")
    args = ap.parse_args(argv)

    image = QImage(str(args.render))
    if image.isNull():
        raise SystemExit(f"could not read {args.render}")
    image = image.convertToFormat(QImage.Format_RGBA8888)

    print(f"pixelating {args.render.name}")
    sprite = to_sprite(image, args.tolerance, args.size, args.colours)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_png(args.out, sprite)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

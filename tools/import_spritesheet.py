"""Turn an external sprite sheet into a LapPet frame set.

LapPet needs twelve animations; a typical downloaded animal sheet supplies four
or five. The rest are derived here with operations that are *lossless on pixel
art* — horizontal/vertical mirroring and palette recolouring — rather than
rotation or rescaling, which would blur or distort the pixels.

Usage::

    python tools/import_spritesheet.py --all             # install every pack
    python tools/import_spritesheet.py cat               # just the one
    python tools/import_spritesheet.py --list            # show known packs
    python tools/import_spritesheet.py --restore         # back to built-in art

Each pack lands in ``assets/packs/<key>/`` as ``pet_<pose>_<n>.png``, which is
exactly what the app loads, so nothing else has to know a pack was used. The
props (ball, bone, bowl) stay in ``assets/`` and are shared by every pet.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lappet.animation import ANIMS, frame_count, sprite_name  # noqa: E402
from lappet.petpacks import pack_dir  # noqa: E402
from lappet.pixels import Canvas, write_png  # noqa: E402

ASSETS = ROOT / "assets"
SOURCES = ASSETS / "source"

BLANK = (0, 0, 0, 0)


# ------------------------------------------------------------------ frames ---
@dataclass(frozen=True)
class Cell:
    """One source cell, plus any transform to apply to it."""

    row: int
    col: int
    flip_h: bool = False
    flip_v: bool = False
    recolor: str | None = None  # name of a palette transform
    # Number of leg rows to fold away so the body rests on the ground. The
    # count is given per pack rather than guessed, because "where do the legs
    # start" is not reliably detectable across frames.
    tuck: int = 0
    close_eyes: bool = False


@dataclass
class Pack:
    name: str
    label: str
    url: str
    sheet: str
    author: str
    license: str
    cell_w: int
    cell_h: int
    # LapPet draws its pet facing right and mirrors it in code to go left. Set
    # this when the source sheet is drawn facing the other way, and every cell
    # is mirrored on import - otherwise the pet runs backwards.
    faces_left: bool = False
    # Colour of the eye in this sheet, so it can be closed for sleeping.
    eye: tuple[int, int, int, int] | None = None
    # Sheets that were saved without an alpha channel paint the background in
    # a flat colour instead; name it here and it is dropped on import.
    matte: tuple[int, int, int, int] | None = None
    # Member to pull out when the download is a zip rather than a bare image.
    member: str | None = None
    # Not every sheet is a tidy grid. When set, each row's cells are found by
    # looking for runs of content, and each is aligned to the same edge of its
    # box rather than assuming a fixed column pitch.
    ragged: bool = False
    # Where the source's own animations live, for the credits note.
    rows: dict[str, str] = field(default_factory=dict)
    poses: dict[str, list[Cell]] = field(default_factory=dict)


def _sad(c: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Drain the warmth out of a pixel: desaturate, then tint cold blue."""
    r, g, b, a = c
    if not a:
        return c
    grey = (r * 30 + g * 59 + b * 11) // 100
    return (
        max(0, min(255, int(grey * 0.62 + 24))),
        max(0, min(255, int(grey * 0.70 + 34))),
        max(0, min(255, int(grey * 0.82 + 62))),
        a,
    )


RECOLORS = {"sad": _sad}


# In this sheet the standing dog's body ends at cell row 31 and its four legs
# occupy rows 32-37 (they show up as four separate horizontal runs).
LEG_ROWS = 6

# The husky sheet lays out, top to bottom:
#   0 bark(4)  1 walk(6)  2 run(5)  3 sit-transition(3)  4 idle-sit(4)
#   5 idle-stand(4)
HUSKY = Pack(
    name="dog",
    label="Dog",
    url="https://opengameart.org/content/dog-3",
    sheet="dog_medium.png",
    author="rmazanek",
    license="CC0 1.0 (public domain)",
    cell_w=60,
    cell_h=38,
    faces_left=True,  # this husky is drawn nose-left; mirrored on import
    eye=(27, 21, 254, 255),
    rows={
        "0": "bark", "1": "walk", "2": "run",
        "3": "sit transition", "4": "idle sit", "5": "idle stand",
    },
    poses={
        # Straight from the sheet.
        "bark": [Cell(0, c) for c in range(4)],
        "walk": [Cell(1, c) for c in range(6)],
        "run": [Cell(2, c) for c in range(5)],
        "idle": [Cell(5, c) for c in range(4)],
        "sit": [Cell(4, c) for c in range(4)],
        # The sit-transition row lowers and raises the dog, which reads as a
        # good sniff once the sniff puff is drawn beside it.
        "sniff": [Cell(3, 0), Cell(3, 1), Cell(3, 2), Cell(3, 1)],
        # Eating happens sitting down; the chomp comes from the bob the
        # behaviour layer applies.
        "eat": [Cell(4, c) for c in range(4)],
        # The sheet has no lying-down frames, so the standing dog has its six
        # leg rows folded away and settles onto the floor, eyes shut.
        "sleep": [
            Cell(5, c, tuck=LEG_ROWS, close_eyes=True) for c in (0, 1, 2, 3)
        ],
        # Two hours unfed: same posture, colour drained out of it.
        "sad": [Cell(4, 0, recolor="sad"), Cell(4, 1, recolor="sad")],
        # Derived tricks. A vertical mirror of a side-on dog is exactly a dog
        # on its back, so the rollover costs no new artwork.
        "roll": [
            Cell(5, 0), Cell(5, 1),
            Cell(5, 1, flip_v=True), Cell(5, 0, flip_v=True),
            Cell(5, 2), Cell(5, 3),
        ],
        # The jump reuses the gallop; the arc itself is the behaviour's bob.
        "jump": [Cell(2, c) for c in range(5)],
        # Turning on the spot, shown by facing alternately left and right.
        "spin": [
            Cell(5, 0), Cell(5, 1, flip_h=True),
            Cell(5, 2), Cell(5, 3, flip_h=True),
        ],
    },
)


# The cat's four legs occupy the bottom four rows of its 15-pixel-tall body.
CAT_LEG_ROWS = 4

# Shepardskin's cat is packed by hand rather than on a grid: the rows are 17
# apart but the frames within a row are simply butted up against each other at
# whatever width each needs, so `ragged` is on and the columns are measured.
#   0 poses(5)  1 walk(6)  2 run(6)
CAT = Pack(
    name="cat",
    label="Cat",
    url="https://opengameart.org/content/cat-sprites",
    sheet="cat_sprite.zip",
    member="cat sprite/catspritesoriginal.gif",
    author="Shepardskin",
    license="CC0 1.0 (public domain)",
    cell_w=20,   # the widest frame on the sheet
    cell_h=17,   # row pitch; the bottom row is clipped one pixel short
    faces_left=True,
    eye=(95, 160, 48, 255),      # green
    matte=(164, 117, 160, 255),  # flat mauve backdrop, no alpha channel
    ragged=True,
    rows={"0": "standing / sitting poses", "1": "walk", "2": "run"},
    poses={
        # Row 0 is five held poses rather than a cycle: three standing (one of
        # them head-on), one sitting, one with the head down.
        "idle": [Cell(0, 0), Cell(0, 1), Cell(0, 2), Cell(0, 1)],
        "walk": [Cell(1, c) for c in range(6)],
        "run": [Cell(2, c) for c in range(5)],
        "jump": [Cell(2, c) for c in range(5)],
        "sit": [Cell(0, 3) for _ in range(4)],
        # Head down, head down, head up: a chomp, with the behaviour's bob on
        # top of it.
        "eat": [Cell(0, 4), Cell(0, 4), Cell(0, 0), Cell(0, 0)],
        "sniff": [Cell(0, 4), Cell(0, 4), Cell(0, 4), Cell(0, 0)],
        "sleep": [
            Cell(0, c, tuck=CAT_LEG_ROWS, close_eyes=True) for c in (0, 2, 0, 2)
        ],
        "sad": [Cell(0, 3, recolor="sad"), Cell(0, 3, recolor="sad")],
        # A cat does not bark, but the pose slot is the same: it looks up and
        # yowls, which the head-on frame sells.
        "bark": [Cell(0, 0), Cell(0, 1), Cell(0, 0), Cell(0, 1)],
        "roll": [
            Cell(0, 0), Cell(0, 2),
            Cell(0, 2, flip_v=True), Cell(0, 0, flip_v=True),
            Cell(0, 1), Cell(0, 0),
        ],
        "spin": [
            Cell(0, 0), Cell(0, 1, flip_h=True),
            Cell(0, 2), Cell(0, 1, flip_h=True),
        ],
    },
)


# A tidy 11x8 grid, and the only sheet of the three already drawn facing right.
#   0 death(8)  1 idle hop(9)  2 idle stand(8)  3 peck(8)
#   4 hop(6)    5 take off(11) 6 fly(9)         7 land(7)
PARROT = Pack(
    name="parrot",
    label="Parrot",
    url="https://opengameart.org/content/bird-2",
    sheet="bird_v001_blue_and_yellow.png",
    author="rmazanek",
    license="CC0 1.0 (public domain)",
    cell_w=48,
    cell_h=32,
    eye=(255, 255, 255, 255),  # the white of the eye; the pupil sits inside it
    rows={
        "0": "death", "1": "idle hop", "2": "idle stand", "3": "peck",
        "4": "hop", "5": "take off", "6": "fly", "7": "land",
    },
    poses={
        "idle": [Cell(2, c) for c in range(4)],
        # A bird on the ground hops rather than walks, and takes to the air
        # when it is in a hurry - so `run` is the flap cycle.
        "walk": [Cell(4, c) for c in range(6)],
        "run": [Cell(6, c) for c in range(5)],
        "jump": [Cell(5, c) for c in range(5)],
        "sniff": [Cell(3, c) for c in range(4)],
        "eat": [Cell(3, c) for c in range(4, 8)],
        # The back half of the idle-stand row has the bird settling down.
        "sit": [Cell(2, c) for c in range(4, 8)],
        # The idle-stand row bobs: on every second frame the bird is down on
        # its belly with its legs out of sight, which is already most of a nap.
        # Sleep takes only those frames, so it rests instead of bobbing.
        "sleep": [Cell(2, c, close_eyes=True) for c in (2, 3, 6, 7)],
        "sad": [Cell(2, 4, recolor="sad"), Cell(2, 5, recolor="sad")],
        # Squawking: the lively head-up half of the idle-hop row.
        "bark": [Cell(1, c) for c in range(4, 8)],
        "roll": [
            Cell(2, 0), Cell(2, 1),
            Cell(2, 1, flip_v=True), Cell(2, 0, flip_v=True),
            Cell(2, 2), Cell(2, 3),
        ],
        "spin": [
            Cell(2, 0), Cell(2, 1, flip_h=True),
            Cell(2, 2), Cell(2, 3, flip_h=True),
        ],
    },
)

PACKS = {p.name: p for p in (HUSKY, CAT, PARROT)}


# ------------------------------------------------------------------ slicing --
def load_sheet(path: Path, member: str | None = None) -> Canvas:
    """Read an image into a Canvas. Qt is only needed here, at import time.

    ``member`` names a file inside ``path`` when the download is a zip, which
    saves unpacking archives into the source folder by hand.
    """
    from PySide6.QtGui import QImage

    img = QImage()
    if member:
        import zipfile

        with zipfile.ZipFile(path) as archive:
            ok = img.loadFromData(archive.read(member))
        if not ok:
            raise SystemExit(f"could not read {member} out of {path}")
    elif not img.load(str(path)):
        raise SystemExit(f"could not read {path}")

    img = img.convertToFormat(QImage.Format_RGBA8888)
    c = Canvas(img.width(), img.height())
    for y in range(img.height()):
        for x in range(img.width()):
            col = img.pixelColor(x, y)
            if col.alpha():
                c.px[y][x] = (col.red(), col.green(), col.blue(), col.alpha())
    return c


def drop_matte(c: Canvas, matte: tuple[int, int, int, int] | None) -> Canvas:
    """Make a flat background colour transparent."""
    if matte is None:
        return c
    out = Canvas(c.w, c.h)
    for y in range(c.h):
        out.px[y] = [BLANK if px == matte else px for px in c.px[y]]
    return out


def content_bounds(c: Canvas) -> tuple[int, int, int, int]:
    xs = [x for y in range(c.h) for x in range(c.w) if c.px[y][x][3]]
    ys = [y for y in range(c.h) for x in range(c.w) if c.px[y][x][3]]
    if not xs:
        return 0, 0, c.w - 1, c.h - 1
    return min(xs), min(ys), max(xs), max(ys)


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """Start/end index of each unbroken stretch of True."""
    out: list[tuple[int, int]] = []
    start: int | None = None
    for i, on in enumerate(flags + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            out.append((start, i - 1))
            start = None
    return out


def find_columns(sheet: Canvas, pack: Pack) -> dict[int, list[tuple[int, int]]]:
    """Where each row's cells begin and end, as inclusive x ranges.

    A tidy sheet is a fixed grid. A hand-packed one is not, so its frames are
    found by looking for gaps: every unbroken run of occupied columns within a
    row is one frame. The run's own edges are kept rather than rounded out to a
    cell width, so a narrow frame cannot read pixels off its neighbour.
    """
    if not pack.ragged:
        columns = [
            (c * pack.cell_w, c * pack.cell_w + pack.cell_w - 1)
            for c in range(sheet.w // pack.cell_w)
        ]
        return {r: columns for r in range(sheet.h // pack.cell_h)}

    out: dict[int, list[tuple[int, int]]] = {}
    for row in range(-(-sheet.h // pack.cell_h)):  # round up: last row is short
        y0 = row * pack.cell_h
        y1 = min(sheet.h, y0 + pack.cell_h)
        occupied = [
            any(sheet.px[y][x][3] for y in range(y0, y1)) for x in range(sheet.w)
        ]
        out[row] = _runs(occupied)
    return out


@dataclass
class Sheet:
    """A loaded sheet plus the cell layout worked out for it."""

    canvas: Canvas
    pack: Pack
    columns: dict[int, list[tuple[int, int]]]

    def pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        """Read a pixel, treating anything off the edge as transparent.

        The bottom row of a sheet is sometimes a pixel or two short of a full
        cell; reading past it should be empty space, not an IndexError.
        """
        if 0 <= y < self.canvas.h and 0 <= x < self.canvas.w:
            return self.canvas.px[y][x]
        return BLANK


def open_sheet(path: Path, pack: Pack, member: str | None = None) -> Sheet:
    canvas = drop_matte(load_sheet(path, member or pack.member), pack.matte)
    return Sheet(canvas, pack, find_columns(canvas, pack))


def extract(sheet: Sheet, cell: Cell) -> Canvas:
    """One raw cell, with any mirroring applied.

    Frames are aligned on the side the animal's head is on - the left of the
    source box for a left-facing sheet - because that is the part that has to
    hold still while the tail and legs move.
    """
    pack = sheet.pack
    x0, x1 = sheet.columns[cell.row][cell.col]
    y0 = cell.row * pack.cell_h
    out = Canvas(pack.cell_w, pack.cell_h)
    # A left-facing sheet is mirrored wholesale; a per-cell flip is relative to
    # that, so the two combine rather than one cancelling the other.
    mirror = cell.flip_h != pack.faces_left
    for y in range(pack.cell_h):
        for x in range(pack.cell_w):
            sx = x0 + (pack.cell_w - 1 - x if mirror else x)
            sy = y0 + (pack.cell_h - 1 - y if cell.flip_v else y)
            out.px[y][x] = sheet.pixel(sx, sy) if sx <= x1 else BLANK
    return out


def tuck_legs(cell: Canvas, rows: int) -> Canvas:
    """Fold the bottom ``rows`` away and rest what is left on the ground.

    A standing animal minus its legs, dropped to the floor, is an animal lying
    down: in side view the folded legs are hidden under the body anyway.
    Deleting whole pixel rows keeps the art lossless, unlike squashing it.

    The rows come off the bottom of the *drawing* rather than the bottom of the
    cell, and what is left settles back onto the same ground line. Measuring
    from the cell instead would sink a sprite that does not fill its box.
    """
    if rows <= 0:
        return cell
    ground = max(
        (y for y in range(cell.h) for x in range(cell.w) if cell.px[y][x][3]),
        default=cell.h - 1,
    )
    out = Canvas(cell.w, cell.h)
    for y in range(max(0, ground - rows + 1)):
        out.px[y + rows] = list(cell.px[y])
    return out


def close_eyes(cell: Canvas, eye: tuple[int, int, int, int]) -> Canvas:
    """Paint the eye shut: fill it with the surrounding fur, then draw a lid.

    The whole bounding box of the eye colour is painted over rather than only
    the matching pixels, because an eye is usually drawn in two colours - a
    pupil sitting inside a ring - and leaving the pupil behind would just look
    like a smaller open eye.
    """
    spots = [
        (x, y)
        for y in range(cell.h)
        for x in range(cell.w)
        if cell.px[y][x] == eye
    ]
    if not spots:
        return cell

    out = Canvas(cell.w, cell.h)
    out.px = [list(row) for row in cell.px]
    x0 = min(s[0] for s in spots)
    x1 = max(s[0] for s in spots)
    y0 = min(s[1] for s in spots)
    y1 = max(s[1] for s in spots)

    # Borrow the colour from just above the eye, so this works whatever the
    # face is coloured. Where there is nothing above to borrow, the pixel is
    # left empty - inventing a colour there would show up as a bright patch.
    for x in range(x0, x1 + 1):
        above = cell.px[y0 - 1][x] if y0 > 0 else BLANK
        for y in range(y0, y1 + 1):
            if out.px[y][x][3]:
                out.px[y][x] = above

    lid_y = (y0 + y1) // 2
    for x in range(x0, x1 + 1):
        out.px[lid_y][x] = (30, 30, 30, 255)
    return out


def cut(sheet: Sheet, cell: Cell, size: int, dy: int) -> Canvas:
    """Pull one cell out of the sheet into a square, transparent canvas."""
    pack = sheet.pack
    art = extract(sheet, cell)
    if cell.close_eyes and pack.eye:
        art = close_eyes(art, pack.eye)
    art = tuck_legs(art, cell.tuck)

    recolor = RECOLORS[cell.recolor] if cell.recolor else None
    out = Canvas(size, size)
    ox = (size - pack.cell_w) // 2
    for y in range(pack.cell_h):
        for x in range(pack.cell_w):
            px = art.px[y][x]
            if px[3]:
                out.set(ox + x, dy + y, recolor(px) if recolor else px)
    return out


def install(pack: Pack, sheet_path: Path, dest: Path, verbose: bool = True) -> int:
    sheet = open_sheet(sheet_path, pack)
    canvas = sheet.canvas
    # Check the layout against what the poses actually ask for. A sheet is
    # sometimes a pixel or two short of a whole last row, which is harmless,
    # but a cell that is not there at all means the pack is describing a
    # different file and every frame after it would be quietly wrong.
    for pose, cells in pack.poses.items():
        for cell in cells:
            available = len(sheet.columns.get(cell.row, ()))
            if cell.col >= available:
                raise SystemExit(
                    f"{pose}: row {cell.row} of {sheet_path.name} has "
                    f"{available} frames, so there is no column {cell.col}"
                )

    # Square the frames off, and sit the animal's feet where the built-in art
    # puts them (about 92% down the box) so the ground shadow still lines up.
    # The offset is measured once across the whole sheet, so frames stay
    # aligned with each other instead of jittering to their own bounding boxes.
    size = max(pack.cell_w, pack.cell_h)
    _, _, _, bottom = content_bounds(canvas)
    feet_in_cell = bottom % pack.cell_h
    dy = max(0, min(size - pack.cell_h, round(size * 0.92) - feet_in_cell))

    missing = [p for p in ANIMS if p not in pack.poses]
    if missing:
        raise SystemExit(f"pack {pack.name} has no frames for: {', '.join(missing)}")

    dest.mkdir(parents=True, exist_ok=True)
    written = 0
    for pose, cells in pack.poses.items():
        want = frame_count(pose)
        if len(cells) != want:
            raise SystemExit(
                f"pose {pose!r}: pack supplies {len(cells)} frames, "
                f"the app expects {want}"
            )
        for index, cell in enumerate(cells):
            canvas = cut(sheet, cell, size, dy)
            if canvas.is_empty():
                raise SystemExit(f"{pose}[{index}] came out blank - check the layout")
            write_png(dest / f"{sprite_name(pose, index)}.png", canvas)
            written += 1
        if verbose:
            print(f"  {pose:<6} {want} frames")
    return written


def _credit(pack: Pack) -> str:
    rows = "\n".join(f"| {i} | {name} |" for i, name in pack.rows.items())
    return f"""## {pack.label} — `assets/packs/{pack.name}/`

- **Source:** <{pack.url}>
- **File:** `{pack.sheet}` ({pack.cell_w}x{pack.cell_h} cells)
- **Author:** {pack.author}
- **Licence:** {pack.license}

Rows in the original sheet:

| Row | Animation |
| --- | --- |
{rows}
"""


def write_credits(packs: list[Pack], dest: Path) -> None:
    body = "\n".join(_credit(p) for p in packs)
    (dest / "CREDITS.md").write_text(
        f"""# Sprite packs

The pet artwork in `assets/packs/` was derived from third-party sprite sheets.
This file is generated by `tools/import_spritesheet.py` - edit that, not this.

{body}
CC0 places these works in the public domain, so no attribution is required —
this note is here because crediting the artists is the decent thing to do.
Being public domain, these packs cannot be made exclusive to anyone: the sheets
they come from are a free download for everybody. See `NOTICE.md` for how that
sits alongside the MIT-licensed code and any separately distributed packs.

LapPet needs twelve animations and none of these sheets provides that many, so
the rest are derived by mirroring, folding away leg rows, closing eyes and
recolouring. See `tools/import_spritesheet.py`.

To go back to the built-in artwork:

    python tools/import_spritesheet.py --restore
""",
        encoding="utf-8",
    )


def restore(dest: Path) -> int:
    """Delete imported pet frames; the app regenerates its own on next launch."""
    removed = 0
    # Derive every path from dest rather than the module-level default, or
    # restoring a temporary directory would reach into the real project.
    directories = [dest] + [pack_dir(dest, name) for name in PACKS]
    for directory in directories:
        for pose in ANIMS:
            for i in range(frame_count(pose)):
                path = directory / f"{sprite_name(pose, i)}.png"
                if path.exists():
                    path.unlink()
                    removed += 1
        if directory != dest and directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    credits = dest / "source" / "CREDITS.md"
    if credits.exists():
        credits.unlink()
    return removed


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pack", nargs="?", help="pack to install (default: all of them)")
    ap.add_argument("--sheet", type=Path, help="override the sheet file location")
    ap.add_argument("--assets", type=Path, default=ASSETS)
    ap.add_argument("--all", action="store_true", help="install every known pack")
    ap.add_argument("--list", action="store_true", help="list known packs")
    ap.add_argument("--restore", action="store_true", help="restore built-in art")
    args = ap.parse_args(argv)

    if args.list:
        for name, pack in PACKS.items():
            print(f"{name:<8} {pack.author:<12} {pack.license}  {pack.url}")
        return 0

    if args.restore:
        n = restore(args.assets)
        print(f"removed {n} imported frames; built-in art returns on next launch")
        return 0

    if args.pack:
        chosen = [PACKS.get(args.pack)]
        if chosen[0] is None:
            raise SystemExit(f"unknown pack {args.pack!r}; try --list")
    else:
        chosen = list(PACKS.values())

    if args.sheet and len(chosen) != 1:
        raise SystemExit("--sheet only makes sense with a single pack")

    total = 0
    for pack in chosen:
        sheet_path = args.sheet or (SOURCES / pack.sheet)
        if not sheet_path.exists():
            raise SystemExit(
                f"sheet not found: {sheet_path}\n"
                f"download it from {pack.url} and save it there"
            )
        dest = pack_dir(args.assets, pack.name)
        print(f"installing {pack.name} from {sheet_path.name} -> {dest}")
        total += install(pack, sheet_path, dest)

    source_dir = args.assets / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    write_credits(chosen, source_dir)
    print(f"wrote {total} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Turn a single standing sprite into a full LapPet animation set.

Drawing 52 frames by hand is the part most people stop at, so this does it from
one picture: give it a side-on animal facing right and it writes a whole pack.

    python tools/animate_sprite.py my_dog.png --name shiba

A big generated render works too: anything larger than a sprite is put back on
its own pixel grid first, by tools/pixelate.py.

The frames are built by moving pixels the sprite already has, never by
redrawing or rescaling, so the result keeps whatever palette and pixel grid the
original had. The legs are found rather than guessed: scanning up from the
bottom, the rows where the silhouette breaks into separate vertical runs are
legs, and everything above the first unbroken row is the body. Those leg
columns can then be walked back and forth under a body that bobs, which is what
a walk cycle is.

It will not match an animator. It will give you a pet that walks, sits, sleeps,
rolls over and spins, from one drawing.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_spritesheet import (  # noqa: E402
    RECOLORS,
    close_eyes,
    drop_matte,
    eye_marks,
    load_sheet,
    luminance,
    tuck_legs,
)

import pixelate  # noqa: E402

from lappet.animation import ANIMS, frame_count, sprite_name  # noqa: E402
from lappet.petpacks import pack_dir  # noqa: E402
from lappet.pixels import Canvas, write_png  # noqa: E402

BLANK = (0, 0, 0, 0)


# ------------------------------------------------------------- inspection ---
def runs_in_row(canvas: Canvas, y: int) -> list[tuple[int, int]]:
    """Inclusive x ranges of the opaque stretches in one row."""
    out: list[tuple[int, int]] = []
    start: int | None = None
    for x in range(canvas.w + 1):
        on = x < canvas.w and canvas.px[y][x][3] > 0
        if on and start is None:
            start = x
        elif not on and start is not None:
            out.append((start, x - 1))
            start = None
    return out


def content_rows(canvas: Canvas) -> list[int]:
    return [y for y in range(canvas.h) if any(p[3] for p in canvas.px[y])]


def leg_top(canvas: Canvas) -> int:
    """The first row that is legs rather than body.

    Legs show up as two or more separate runs in a row; the body is one. Read
    from the bottom up and stop at the first unbroken row - anything above that
    is the torso, even if the tail happens to split a row higher up.

    The very bottom of a drawing is often a single run even so, because one
    foot reaches a pixel lower than the rest, so the search starts at the
    lowest row that *is* split rather than at the lowest row there is.
    """
    rows = content_rows(canvas)
    if not rows:
        return canvas.h
    split = [y for y in range(rows[0], rows[-1] + 1)
             if len(runs_in_row(canvas, y)) >= 2]
    if not split:
        return canvas.h

    top = split[-1]
    for y in range(split[-1], rows[0] - 1, -1):
        if len(runs_in_row(canvas, y)) < 2:
            break
        top = y
    # Legs are the bottom of an animal, not half of it. A tail held clear of
    # the body splits rows well up the torso, and without this the "legs"
    # would swallow the middle of the drawing.
    floor = rows[0] + int((rows[-1] - rows[0] + 1) * 0.55)
    return max(top, floor) if top < floor else top


def leg_columns(canvas: Canvas, top: int) -> list[list[int]]:
    """Column indices of each leg, left to right.

    Taken from the row where the legs are most separated, not from the bottom
    row: the bottom row is often one foot on its own, which would report a
    four-legged animal as having one leg.
    """
    rows = content_rows(canvas)
    if not rows or top > rows[-1]:
        return []
    widest = max(range(top, rows[-1] + 1),
                 key=lambda y: len(runs_in_row(canvas, y)))
    return [list(range(a, b + 1)) for a, b in runs_in_row(canvas, widest)]


def _head_box(canvas: Canvas) -> tuple[range, range, int]:
    """The front upper quarter of a right-facing animal, where a face is."""
    rows = content_rows(canvas)
    head_bottom = rows[0] + max(2, (rows[-1] - rows[0]) // 2)
    # Ear tips and horns are enclosed marks in the head too. What separates
    # them is height: they crown the silhouette, where an eye sits down on the
    # face. Anything entirely above this line is not an eye.
    crown = rows[0] + max(1, (rows[-1] - rows[0]) // 7)
    return (range(rows[0], head_bottom + 1),
            range(canvas.w // 2, canvas.w), crown)


def guess_eye(canvas: Canvas) -> tuple[int, int, int, int] | None:
    """The eye colour, found by shape rather than by rarity.

    The clearest small dark mark drawn inside the head is the eye. See
    :func:`import_spritesheet.eye_marks` for what counts as one.

    Rarity was the old test: an eye is a couple of pixels of something that
    appears nowhere else. That only holds when the artist gave the eye its own
    colour. The husky's is one pixel of a grey that also shades its flank, so
    rarity picked a stray highlight instead and the dog slept with its eyes
    wide open - which is the bug this replaces.

    A guess, not a certainty. The tool prints what it chose so it can be
    overridden with --eye.
    """
    if not content_rows(canvas):
        return None
    down, across, crown = _head_box(canvas)
    seeds = [(x, y) for y in down for x in across
             if y > crown and canvas.px[y][x][3]]
    marks = eye_marks(canvas, seeds)
    if not marks:
        return None
    return min((canvas.px[y][x] for x, y in marks[0][1]), key=luminance)


def eye_is_plausible(canvas: Canvas, eye: tuple[int, int, int, int]) -> bool:
    """Is there anything here that closing this colour would actually shut?

    close_eyes only touches a mark that is small, inside the drawing and darker
    than everything round it, so this asks whether the colour has one. A colour
    used solely for the outline, or only for a marking the size of a saddle,
    has none, and the pet is better off sleeping with its eyes open than
    painted over.
    """
    return any(any(canvas.px[y][x] == eye for x, y in blob)
               for _score, blob in eye_marks(canvas))


# -------------------------------------------------------------- transforms --
def blank_like(canvas: Canvas) -> Canvas:
    return Canvas(canvas.w, canvas.h)


def shift(canvas: Canvas, dx: int, dy: int, rows: range | None = None) -> Canvas:
    """Move part of the sprite. Rows outside ``rows`` are copied untouched."""
    out = blank_like(canvas)
    for y in range(canvas.h):
        if rows is not None and y not in rows:
            out.px[y] = list(canvas.px[y])
    for y in range(canvas.h):
        if rows is not None and y not in rows:
            continue
        ty = y + dy
        if not 0 <= ty < canvas.h:
            continue
        for x in range(canvas.w):
            tx = x + dx
            if 0 <= tx < canvas.w and canvas.px[y][x][3]:
                out.px[ty][tx] = canvas.px[y][x]
    return out


def lift_body(canvas: Canvas, top: int, dx: int, dy: int) -> Canvas:
    """Move the torso while the legs stay planted, keeping the two joined.

    Shifting rows above the hip on their own leaves the row they came off
    empty, and the animal visibly comes apart at the waist - which is what the
    idle, bark and spin frames all did. The legs are stretched up into that gap
    instead, by repeating their topmost row: an animal standing a little taller
    straightens its legs, it does not detach from them.

    Only a lift can open a gap; moving the body down overlaps the legs.
    """
    out = shift(canvas, dx, dy, rows=range(0, top))
    if dy >= 0 or top >= canvas.h:
        return out
    for y in range(max(0, top + dy), top):
        for x in range(canvas.w):
            px = canvas.px[top][x]
            if px[3] and not out.px[y][x][3]:
                out.px[y][x] = px
    return out


def move_legs(canvas: Canvas, top: int, groups: list[list[int]],
              offsets: list[tuple[int, int]]) -> Canvas:
    """Swing each leg group, pivoting at the hip.

    The displacement is scaled by how far down the leg a row is: nothing at the
    top, the full offset at the foot. Translating the whole leg instead would
    slide it out from under the body and leave it visibly detached.
    """
    out = blank_like(canvas)
    for y in range(canvas.h):
        if y < top:
            out.px[y] = list(canvas.px[y])
    span = max(1, canvas.h - top - 1)
    for group, (dx, dy) in zip(groups, offsets):
        for y in range(top, canvas.h):
            reach = (y - top) / span          # 0 at the hip, 1 at the foot
            ty = y + round(dy * reach)
            if not 0 <= ty < canvas.h:
                continue
            for x in group:
                tx = x + round(dx * reach)
                if 0 <= x < canvas.w and 0 <= tx < canvas.w and canvas.px[y][x][3]:
                    out.px[ty][tx] = canvas.px[y][x]
    return out


def recolor(canvas: Canvas, name: str) -> Canvas:
    fn = RECOLORS[name]
    out = blank_like(canvas)
    for y in range(canvas.h):
        out.px[y] = [fn(px) if px[3] else px for px in canvas.px[y]]
    return out


def flip_v(canvas: Canvas) -> Canvas:
    out = blank_like(canvas)
    out.px = [list(row) for row in reversed(canvas.px)]
    return out


def settle(canvas: Canvas, ground: int) -> Canvas:
    """Drop the drawing so its lowest pixel sits on ``ground``.

    Every frame has to rest on the same line or the ground shadow drifts out
    from under the pet as it animates.
    """
    rows = content_rows(canvas)
    if not rows:
        return canvas
    return shift(canvas, 0, ground - rows[-1])


# ------------------------------------------------------------------ gaits ---
def gait(base: Canvas, frames: int, stride: int, lift: int, bounce: int) -> list[Canvas]:
    """A walk or run cycle: legs swing out of phase under a bobbing body.

    Alternate legs are put on opposite phases, which for a four-legged animal
    pairs them diagonally the way a real gait does.
    """
    top = leg_top(base)
    groups = leg_columns(base, top)
    ground = content_rows(base)[-1]
    if not groups:
        # No legs to find - a bob on its own still reads as movement.
        return [settle(shift(base, 0, -(i % 2) * bounce), ground)
                for i in range(frames)]

    out = []
    for i in range(frames):
        phase = 2 * math.pi * i / frames
        offsets = []
        for index in range(len(groups)):
            swing = math.sin(phase + math.pi * (index % 2))
            offsets.append((
                round(stride * swing),
                -lift if swing > 0.5 else 0,
            ))
        frame = move_legs(base, top, groups, offsets)
        # The body is lowest when the legs are furthest apart.
        drop = bounce if abs(math.sin(phase)) > 0.7 else 0
        frame = lift_body(frame, top, 0, drop)
        out.append(settle(frame, ground))
    return out


def breathe(base: Canvas, frames: int) -> list[Canvas]:
    """Idle: the body rises and falls a pixel over the cycle."""
    top = leg_top(base)
    ground = content_rows(base)[-1]
    out = []
    for i in range(frames):
        up = 1 if i in (1, 2) else 0
        out.append(settle(lift_body(base, top, 0, -up), ground))
    return out


def content_columns(canvas: Canvas) -> list[int]:
    return [
        x for x in range(canvas.w)
        if any(canvas.px[y][x][3] for y in range(canvas.h))
    ]


def lean(base: Canvas, depth: int, towards: str) -> Canvas:
    """Tip the body forwards or backwards, pivoting about its middle.

    Dropping the whole body straight down reads as lying flat, which makes
    sitting, sniffing and eating look like the same pose. An animal sits by
    lowering its back end and sniffs by lowering its head, so each end is
    sheared down on its own with the far end left where it was.
    """
    top = leg_top(base)
    ground = content_rows(base)[-1]
    cols = content_columns(base)
    if not cols or depth <= 0:
        return base
    left, right = cols[0], cols[-1]
    pivot = (left + right) / 2

    out = blank_like(base)
    for y in range(top, base.h):
        out.px[y] = list(base.px[y])          # the legs stay put
    for y in range(top):
        for x in range(base.w):
            px = base.px[y][x]
            if not px[3]:
                continue
            if towards == "front":            # nose down, tail up
                reach = max(0.0, (x - pivot) / max(1, right - pivot))
            else:                             # haunches down, head up
                reach = max(0.0, (pivot - x) / max(1, pivot - left))
            ty = y + round(depth * reach)
            if 0 <= ty < base.h:
                out.px[ty][x] = px
    return settle(out, ground)


def build_pack(base: Canvas, eye: tuple[int, int, int, int] | None) -> dict[str, list[Canvas]]:
    """Every pose LapPet needs, from one drawing."""
    ground = content_rows(base)[-1]
    top = leg_top(base)
    # Measured against the drawing, not the canvas. A sprite that does not
    # reach the bottom of its frame would otherwise have the empty rows counted
    # as leg, and tucking them for sleep would eat into the body.
    legs = max(1, ground - top + 1)

    idle = breathe(base, frame_count("idle"))
    walk = gait(base, frame_count("walk"), stride=2, lift=1, bounce=1)
    run = gait(base, frame_count("run"), stride=3, lift=2, bounce=1)
    reach = max(2, legs)
    head_down = lean(base, depth=reach, towards="front")
    sitting = lean(base, depth=reach, towards="back")

    sleeping = tuck_legs(base, legs)
    if eye and eye_is_plausible(base, eye):
        sleeping = close_eyes(sleeping, eye)
    sleeping = settle(sleeping, ground)
    # Barely-there breathing, so a sleeping pet is not a frozen picture.
    sleep = [
        sleeping if i % 2 else settle(shift(sleeping, 0, -1), ground)
        for i in range(frame_count("sleep"))
    ]

    return {
        "idle": idle,
        "walk": walk,
        "run": run,
        "jump": gait(base, frame_count("jump"), stride=3, lift=2, bounce=0),
        "sniff": [head_down, head_down, head_down, idle[0]],
        "eat": [head_down, head_down, idle[0], idle[0]],
        "sit": [sitting] * frame_count("sit"),
        "sleep": sleep,
        "sad": [recolor(sitting, "sad")] * frame_count("sad"),
        # A yap is a recoil: the body rocks back and up, then returns.
        "bark": [
            idle[0],
            settle(lift_body(base, top, -1, -1), ground),
            settle(lift_body(base, top, -1, 0), ground),
            idle[0],
        ],
        # A side-on animal mirrored vertically is exactly one on its back.
        "roll": [
            idle[0], idle[1],
            settle(flip_v(idle[1]), ground), settle(flip_v(idle[0]), ground),
            idle[2], idle[3],
        ],
        # Turning on the spot, shown by facing alternately left and right.
        "spin": [
            idle[0], idle[1].flip_h(), idle[2], idle[3].flip_h(),
        ],
    }


# ------------------------------------------------------------------ output --
def install(base: Canvas, dest: Path, eye, verbose: bool = True) -> int:
    poses = build_pack(base, eye)
    missing = [p for p in ANIMS if p not in poses]
    if missing:
        raise SystemExit(f"no frames built for: {', '.join(missing)}")

    dest.mkdir(parents=True, exist_ok=True)
    written = 0
    for pose, frames in poses.items():
        want = frame_count(pose)
        if len(frames) != want:
            raise SystemExit(
                f"pose {pose!r}: built {len(frames)} frames, the app expects {want}"
            )
        for index, frame in enumerate(frames):
            if frame.is_empty():
                raise SystemExit(f"{pose}[{index}] came out blank")
            write_png(dest / f"{sprite_name(pose, index)}.png", frame)
            written += 1
        if verbose:
            print(f"  {pose:<6} {want} frames")
    return written


def parse_colour(text: str) -> tuple[int, int, int, int]:
    value = text.lstrip("#")
    if len(value) not in (6, 8):
        raise SystemExit(f"colour must be #RRGGBB or #RRGGBBAA, got {text!r}")
    parts = [int(value[i:i + 2], 16) for i in range(0, len(value), 2)]
    return tuple(parts) if len(parts) == 4 else (*parts, 255)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sprite", type=Path, help="one square PNG, facing right")
    ap.add_argument("--name", help="pack folder name (default: the file's name)")
    ap.add_argument("--assets", type=Path, default=ROOT / "assets")
    ap.add_argument(
        "--eye", help="eye colour to paint shut for sleeping, e.g. '#1b15fe'"
    )
    ap.add_argument(
        "--matte", help="a flat background colour to drop, e.g. '#ff00ff'"
    )
    ap.add_argument("--no-eye", action="store_true", help="never close the eyes")
    ap.add_argument("--no-pixelate", action="store_true",
                    help="treat a large image as the sprite rather than a render of one")
    ap.add_argument("--tolerance", type=int, default=70,
                    help="how far from the corner colour still counts as backdrop")
    ap.add_argument("--size", type=int,
                    help="force the recovered grid width instead of measuring it")
    ap.add_argument("--colours", type=int, default=16,
                    help="palette size when recovering a render (default 16)")
    args = ap.parse_args(argv)

    if not args.sprite.exists():
        raise SystemExit(f"no such file: {args.sprite}")

    from PySide6.QtGui import QImage

    image = QImage(str(args.sprite))
    if image.isNull():
        raise SystemExit(f"could not read {args.sprite}")
    image = image.convertToFormat(QImage.Format_RGBA8888)

    if pixelate.looks_like_a_render(image) and not args.no_pixelate:
        # A generated picture *of* pixel art: every pixel is a 50-pixel block,
        # on a flat backdrop because generators cannot do transparency. Put it
        # back on its own grid before animating anything.
        print(f"{args.sprite.name} is {image.width()}x{image.height()} - "
              f"recovering the pixel grid first")
        base = pixelate.to_sprite(image, args.tolerance, args.size, args.colours)
    else:
        base = load_sheet(args.sprite)
        if args.matte:
            base = drop_matte(base, parse_colour(args.matte))

    if base.w != base.h:
        raise SystemExit(
            f"{args.sprite.name} is {base.w}x{base.h}; frames must be square, so "
            f"pad it out rather than cropping tight"
        )
    if not content_rows(base):
        raise SystemExit(
            "that image is entirely transparent - if it has a flat background "
            "colour instead of an alpha channel, pass --matte '#ff00ff'"
        )

    eye = None
    if not args.no_eye:
        eye = parse_colour(args.eye) if args.eye else guess_eye(base)

    name = args.name or args.sprite.stem.lower().replace(" ", "_")
    dest = pack_dir(args.assets, name)
    top = leg_top(base)
    print(f"animating {args.sprite.name} -> {dest}")
    print(f"  legs found at row {top} of {base.h}, "
          f"{len(leg_columns(base, top))} of them")
    print(f"  eye colour {eye if eye else 'not found - the pet sleeps with its eyes open'}")
    written = install(base, dest, eye)
    print(f"wrote {written} frames; pick '{name}' from the panel's dropdown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Pixel-art definitions for the pet and the props.

Rather than hand-authoring dozens of character grids, the dog is drawn from a
handful of body parts whose positions come from a per-frame :class:`Pose`.
Animating something is then just a short list of poses, and every frame stays
consistent with the others.

All pet frames are 32x32; props are 16x16. Everything is drawn facing right
and mirrored at draw time.
"""

from __future__ import annotations

from dataclasses import dataclass

from .pixels import Canvas

# ---------------------------------------------------------------- palette ---
FUR = (232, 165, 92, 255)
FUR_DARK = (196, 129, 60, 255)
BELLY = (255, 217, 160, 255)
INK = (46, 32, 24, 255)
WHITE = (255, 255, 255, 255)
TONGUE = (206, 90, 104, 255)
MOUTH = (92, 42, 44, 255)

SAD_FUR = (147, 166, 190, 255)
SAD_DARK = (110, 130, 156, 255)
SAD_BELLY = (203, 216, 231, 255)

Palette = tuple  # (fur, dark, belly)
NORMAL: Palette = (FUR, FUR_DARK, BELLY)
BLUE: Palette = (SAD_FUR, SAD_DARK, SAD_BELLY)


@dataclass(frozen=True)
class Pose:
    """One animation frame, described as offsets from the resting stance."""

    body_dy: int = 0
    head_dx: int = 0
    head_dy: int = 0
    back_leg: int = 0     # horizontal swing of the hind legs
    front_leg: int = 0    # horizontal swing of the fore legs
    leg_lift: int = 0     # shortens the legs (airborne / gallop frames)
    tail_up: int = 0
    ear_dy: int = 0
    mouth: bool = False
    eyes: str = "open"    # "open" | "closed" | "sad"
    stance: str = "stand"  # "stand" | "sit" | "lie" | "belly-up" | "back" | "front"
    ear_down: bool = False
    sad: bool = False
    flip: bool = False


# ------------------------------------------------------------- body parts ---
def _eyes(c: Canvas, x: int, y: int, kind: str) -> None:
    if kind == "closed":
        c.rect(x, y + 1, x + 2, y + 1, INK)
    elif kind == "sad":
        c.rect(x, y + 1, x + 2, y + 1, INK)
        c.set(x, y, INK)
        c.set(x + 2, y + 2, INK)
    else:
        c.rect(x, y, x + 1, y + 1, INK)
        c.set(x + 1, y, WHITE)


def _muzzle(c: Canvas, x: int, y: int, pal: Palette, mouth: bool) -> None:
    """Snout + nose, with x,y the top-left of the snout block."""
    _fur, _dark, belly = pal
    c.rect(x, y, x + 4, y + 3, belly)
    c.rect(x + 3, y, x + 4, y + 1, INK)  # nose
    if mouth:
        # Deliberately chunky: at 32x32 a one-pixel gap does not read as an
        # open mouth once the sprite is on screen.
        c.rect(x - 1, y + 3, x + 3, y + 5, MOUTH)
        c.rect(x, y + 5, x + 2, y + 6, TONGUE)


def _ear(c: Canvas, hx: int, hy: int, pal: Palette, down: bool, dy: int) -> None:
    """Floppy ear, positioned from the head's centre.

    Drawn *after* the head so it reads as sitting on the near side of it -
    behind the head it would simply be painted over.
    """
    _fur, dark, _belly = pal
    if down:
        c.rect(hx - 5, hy - 3 + dy, hx - 3, hy + 4 + dy, dark)
    else:
        c.rect(hx - 4, hy - 7 + dy, hx - 2, hy - 4 + dy, dark)
        c.rect(hx - 5, hy - 4 + dy, hx - 2, hy - 1 + dy, dark)


def _leg(c: Canvas, x: int, top: int, bottom: int, color) -> None:
    if bottom > top:
        c.rect(x, top, x + 2, bottom, color)


# ------------------------------------------------------------- full poses ---
def _stand(c: Canvas, p: Pose, pal: Palette) -> None:
    fur, dark, belly = pal
    bd = p.body_dy
    foot = 29 - p.leg_lift

    # Tail, drawn first so the body overlaps its root.
    c.line(5, 17 + bd, 2, 13 + bd - p.tail_up, dark)
    c.line(5, 18 + bd, 2, 14 + bd - p.tail_up, dark)

    # Far pair of legs sits behind the body and is shaded darker.
    _leg(c, 6 + p.back_leg, 22 + bd, foot, dark)
    _leg(c, 15 + p.front_leg, 22 + bd, foot, dark)

    c.ellipse(12, 19 + bd, 8, 5, fur)
    c.ellipse(12, 22 + bd, 6, 2, belly)

    _leg(c, 10 - p.back_leg, 22 + bd, foot, fur)
    _leg(c, 18 - p.front_leg, 22 + bd, foot, fur)

    hx, hy = 23 + p.head_dx, 12 + p.head_dy + bd
    c.ellipse(hx, hy, 5, 5, fur)
    _muzzle(c, hx + 3, hy + 1, pal, p.mouth)
    _eyes(c, hx + 1, hy - 2, p.eyes)
    _ear(c, hx, hy, pal, p.ear_down, p.ear_dy)


def _sit(c: Canvas, p: Pose, pal: Palette) -> None:
    fur, dark, belly = pal
    bd = p.body_dy

    c.line(6, 26, 2, 24 - p.tail_up, dark)
    c.line(6, 27, 2, 25 - p.tail_up, dark)

    c.ellipse(9, 23 + bd, 6, 5, dark)          # haunch on the ground
    c.ellipse(15, 19 + bd, 6, 6, fur)          # upright chest
    c.ellipse(16, 22 + bd, 4, 3, belly)

    _leg(c, 16, 22 + bd, 29, dark)
    _leg(c, 19, 22 + bd, 29, fur)

    hx, hy = 23 + p.head_dx, 11 + p.head_dy + bd
    c.ellipse(hx, hy, 5, 5, fur)
    _muzzle(c, hx + 3, hy + 1, pal, p.mouth)
    _eyes(c, hx + 1, hy - 2, p.eyes)
    _ear(c, hx, hy, pal, p.ear_down, p.ear_dy)


def _lie(c: Canvas, p: Pose, pal: Palette) -> None:
    fur, dark, belly = pal
    bd = p.body_dy

    c.line(4, 25, 1, 22, dark)
    c.ellipse(13, 24 + bd, 10, 4, fur)
    c.ellipse(13, 26 + bd, 7, 2, belly)
    c.rect(8, 27 + bd, 10, 28 + bd, dark)      # tucked paws
    c.rect(15, 27 + bd, 17, 28 + bd, dark)

    hx, hy = 24 + p.head_dx, 21 + p.head_dy + bd
    c.ellipse(hx, hy, 5, 4, fur)
    _muzzle(c, hx + 3, hy, pal, p.mouth)
    _eyes(c, hx + 1, hy - 2, p.eyes)
    _ear(c, hx, hy, pal, p.ear_down, p.ear_dy)


def _belly_up(c: Canvas, p: Pose, pal: Palette) -> None:
    """Mid-rollover: on its back with all four paws in the air."""
    fur, dark, belly = pal
    c.ellipse(13, 24, 10, 4, fur)
    c.ellipse(13, 22, 7, 2, belly)
    for x in (6, 10, 15, 19):
        c.rect(x, 17, x + 2, 20, dark)
    c.line(2, 26, 5, 24, dark)

    c.ellipse(24, 24, 5, 4, fur)
    c.rect(27, 25, 30, 27, belly)
    c.rect(29, 26, 30, 27, INK)
    c.rect(23, 26, 25, 26, INK)                # upside-down closed eye


def _back(c: Canvas, p: Pose, pal: Palette) -> None:
    """Rear view, used mid-spin."""
    fur, dark, belly = pal
    c.rect(13, 14, 15, 20, dark)               # tail straight up the middle
    c.ellipse(14, 21, 6, 7, fur)
    c.ellipse(14, 21, 3, 5, dark)
    _leg(c, 8, 25, 29, dark)
    _leg(c, 18, 25, 29, dark)
    c.rect(9, 6, 11, 10, dark)                 # both ears
    c.rect(17, 6, 19, 10, dark)
    c.ellipse(14, 12, 6, 5, fur)


def _front(c: Canvas, p: Pose, pal: Palette) -> None:
    """Head-on view, used mid-spin."""
    fur, dark, belly = pal
    c.ellipse(14, 21, 6, 7, fur)
    c.ellipse(14, 23, 4, 4, belly)
    _leg(c, 8, 25, 29, fur)
    _leg(c, 18, 25, 29, fur)
    c.rect(8, 6, 10, 11, dark)
    c.rect(18, 6, 20, 11, dark)
    c.ellipse(14, 12, 6, 5, fur)
    _eyes(c, 10, 10, p.eyes)
    _eyes(c, 16, 10, p.eyes)
    c.ellipse(14, 15, 3, 2, belly)
    c.rect(13, 14, 15, 15, INK)
    if p.mouth:
        c.rect(13, 17, 15, 18, MOUTH)


_STANCES = {
    "stand": _stand,
    "sit": _sit,
    "lie": _lie,
    "belly-up": _belly_up,
    "back": _back,
    "front": _front,
}


def draw_pet(pose: Pose) -> Canvas:
    c = Canvas(32, 32)
    pal = BLUE if pose.sad else NORMAL
    _STANCES[pose.stance](c, pose, pal)
    c.outline(INK)
    return c.flip_h() if pose.flip else c


# ------------------------------------------------------------- animations ---
def _walk(back: int, front: int, dy: int) -> Pose:
    return Pose(back_leg=back, front_leg=front, body_dy=dy)


ANIMATION_POSES: dict[str, list[Pose]] = {
    # Breathing, with a blink on the last frame.
    "idle": [
        Pose(),
        Pose(body_dy=-1, tail_up=1),
        Pose(),
        Pose(body_dy=-1, eyes="closed", tail_up=1),
    ],
    # Six-beat walk: legs swing opposite each other, through mid positions.
    "walk": [
        _walk(0, 0, 0),
        _walk(1, -1, 0),
        _walk(2, -2, -1),
        _walk(0, 0, 0),
        _walk(-1, 1, 0),
        _walk(-2, 2, -1),
    ],
    # Gallop: legs gather then extend, body lifts off the ground.
    "run": [
        Pose(back_leg=3, front_leg=-3, body_dy=-1, leg_lift=1),
        Pose(back_leg=2, front_leg=-1, body_dy=-2, leg_lift=2, tail_up=1),
        Pose(back_leg=1, front_leg=1, body_dy=-2, leg_lift=3, tail_up=1),
        Pose(back_leg=-3, front_leg=3, body_dy=-1, leg_lift=1),
        Pose(back_leg=0, front_leg=0, body_dy=0, tail_up=1),
    ],
    "sniff": [
        Pose(head_dy=4, head_dx=-1, tail_up=2),
        Pose(head_dy=5, head_dx=-1, tail_up=2, eyes="closed"),
        Pose(head_dy=4, head_dx=-1, tail_up=3),
        Pose(head_dy=3, head_dx=-1, tail_up=2, eyes="closed"),
    ],
    "sit": [
        Pose(stance="sit"),
        Pose(stance="sit", tail_up=2, body_dy=-1),
        Pose(stance="sit", tail_up=1),
        Pose(stance="sit", tail_up=3, body_dy=-1),
    ],
    "eat": [
        Pose(stance="sit", head_dy=5, mouth=True),
        Pose(stance="sit", head_dy=7, mouth=True, eyes="closed"),
        Pose(stance="sit", head_dy=5),
        Pose(stance="sit", head_dy=6, mouth=True, eyes="closed"),
    ],
    "sad": [
        Pose(stance="sit", sad=True, eyes="sad", ear_down=True, head_dy=2),
        Pose(stance="sit", sad=True, eyes="sad", ear_down=True, head_dy=3),
    ],
    "sleep": [
        Pose(stance="lie", eyes="closed"),
        Pose(stance="lie", eyes="closed", body_dy=-1),
        Pose(stance="lie", eyes="closed"),
        Pose(stance="lie", eyes="closed", body_dy=-1, ear_dy=1),
    ],
    # Tricks. These play once over the trick's duration.
    "bark": [
        Pose(head_dy=-1),
        Pose(head_dy=-2, mouth=True, tail_up=1),
        Pose(head_dy=-1),
        Pose(head_dy=-2, mouth=True, tail_up=2),
    ],
    "roll": [
        Pose(),
        Pose(body_dy=2, leg_lift=2, eyes="closed"),
        Pose(stance="lie", eyes="closed"),
        Pose(stance="belly-up"),
        Pose(stance="lie", eyes="closed", flip=True),
        Pose(body_dy=1, leg_lift=1, tail_up=2),
    ],
    "jump": [
        Pose(body_dy=2, leg_lift=3, eyes="closed"),
        Pose(body_dy=-1, back_leg=-2, front_leg=-2, tail_up=1),
        Pose(body_dy=-1, leg_lift=4, tail_up=3, mouth=True),
        Pose(body_dy=0, back_leg=2, front_leg=2, tail_up=1),
        Pose(body_dy=2, leg_lift=2),
    ],
    "spin": [
        Pose(tail_up=1),
        Pose(stance="back"),
        Pose(tail_up=1, flip=True),
        Pose(stance="front", mouth=True),
    ],
}


# ------------------------------------------------------------------ props ---
def draw_ball() -> Canvas:
    c = Canvas(16, 16)
    c.ellipse(8, 8, 6, 6, (224, 92, 92, 255))
    c.ellipse(8, 8, 6, 2, (255, 241, 224, 255))
    c.rect(5, 4, 6, 5, (255, 255, 255, 255))
    c.outline((122, 42, 42, 255))
    return c


def draw_bone() -> Canvas:
    c = Canvas(16, 16)
    bone = (247, 242, 231, 255)
    c.rect(4, 7, 11, 9, bone)
    for x in (2, 11):
        c.rect(x, 4, x + 2, 6, bone)
        c.rect(x, 10, x + 2, 12, bone)
        c.rect(x, 7, x + 2, 9, bone)
    c.outline((150, 138, 112, 255))
    return c


def draw_food() -> Canvas:
    c = Canvas(16, 16)
    kibble = (150, 97, 47, 255)
    c.ellipse(8, 7, 5, 2, kibble)
    c.rect(4, 5, 5, 6, (176, 120, 66, 255))
    c.rect(9, 5, 10, 6, (176, 120, 66, 255))
    bowl = (95, 168, 211, 255)
    c.rect(1, 8, 14, 9, bowl)
    c.rect(2, 10, 13, 11, bowl)
    c.rect(4, 12, 11, 12, (74, 135, 172, 255))
    c.outline((48, 96, 128, 255))
    return c


PROPS = {"ball": draw_ball, "bone": draw_bone, "food": draw_food}

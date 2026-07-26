"""Placeholder artwork on disk.

Every animation frame is written to ``assets/`` as a small PNG the first time
the app runs, and never overwritten afterwards — so editing or replacing a
file sticks. An ``.svg`` is accepted in place of a ``.png`` if you would
rather supply vector art.

The pet frames are 32x32 and the props 16x16. They are upscaled 3x with
nearest-neighbour at draw time, which is what keeps them looking pixelated
rather than blurry.
"""

from __future__ import annotations

from pathlib import Path

from . import petart
from .animation import ANIMS, frame_count, sprite_name
from .pixels import Canvas, write_png

PET_ART_SIZE = 32
PROP_ART_SIZE = 16


def build_canvas(name: str) -> Canvas | None:
    """Render one asset by basename, e.g. ``pet_walk_2`` or ``ball``."""
    if name in petart.PROPS:
        return petart.PROPS[name]()
    if not name.startswith("pet_"):
        return None
    pose, _, frame_text = name[4:].rpartition("_")
    if pose not in ANIMS or not frame_text.isdigit():
        return None
    frame = int(frame_text)
    if frame >= frame_count(pose):
        return None
    return petart.draw_pet(petart.ANIMATION_POSES[pose][frame])


def asset_names() -> list[str]:
    """Every basename the app expects to find artwork for."""
    names = [
        sprite_name(pose, frame)
        for pose in ANIMS
        for frame in range(frame_count(pose))
    ]
    return names + list(petart.PROPS)


def ensure_assets(directory: Path) -> Path:
    """Write any missing placeholder frame. Existing files are left alone."""
    directory.mkdir(parents=True, exist_ok=True)
    for name in asset_names():
        if resolve(directory, name) is not None:
            continue
        canvas = build_canvas(name)
        if canvas is not None:
            write_png(directory / f"{name}.png", canvas)
    return directory


def resolve(directory: Path, name: str) -> Path | None:
    """Find the artwork for ``name``, preferring a PNG over an SVG."""
    for ext in (".png", ".svg"):
        candidate = directory / f"{name}{ext}"
        if candidate.exists():
            return candidate
    return None

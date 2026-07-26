"""Frame timing for the pet's animations.

Kept separate from both the artwork and the brain so the frame a pose is on is
a pure function of time (for looping animations) or of progress through a
trick (for one-shot ones). Qt-free, like the rest of the simulation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .petart import ANIMATION_POSES


@dataclass(frozen=True)
class Anim:
    """How a pose's frames are sequenced.

    ``fps`` drives looping poses. One-shot poses ignore it and instead spread
    ``cycles`` passes over whatever duration the trick lasts, so the animation
    always finishes exactly when the trick does.
    """

    frames: int
    fps: float = 6.0
    one_shot: bool = False
    cycles: int = 1
    hold_last: bool = False


ANIMS: dict[str, Anim] = {
    "idle": Anim(4, fps=3.0),
    "walk": Anim(6, fps=10.0),
    "run": Anim(5, fps=14.0),
    "sniff": Anim(4, fps=5.0),
    "sit": Anim(4, fps=3.0),
    "eat": Anim(4, fps=7.0),
    "sad": Anim(2, fps=1.0),
    "sleep": Anim(4, fps=1.2),
    # Tricks
    "bark": Anim(4, one_shot=True, cycles=3),
    "roll": Anim(6, one_shot=True, hold_last=True),
    "jump": Anim(5, one_shot=True, hold_last=True),
    "spin": Anim(4, one_shot=True, cycles=2),
}

# Which pose each of the five click tricks plays.
TRICK_POSES = {
    "bark": "bark",
    "rollover": "roll",
    "sit": "sit",
    "jump": "jump",
    "spin": "spin",
}

POSES = tuple(ANIMS)


def frame_count(pose: str) -> int:
    return ANIMS[pose].frames


def loop_frame(pose: str, t: float) -> int:
    """Frame for a continuously looping pose at time ``t`` seconds."""
    anim = ANIMS[pose]
    return int(t * anim.fps) % anim.frames


def shot_frame(pose: str, progress: float) -> int:
    """Frame for a one-shot pose, ``progress`` running 0.0 -> 1.0."""
    anim = ANIMS[pose]
    p = min(1.0, max(0.0, progress))
    index = int(p * anim.frames * anim.cycles)
    if anim.hold_last:
        return min(index, anim.frames - 1)
    return min(index, anim.frames * anim.cycles - 1) % anim.frames


def frame_for(pose: str, t: float, progress: float | None = None) -> int:
    """Pick the frame for ``pose``, using progress when the pose is one-shot."""
    anim = ANIMS[pose]
    if anim.one_shot and progress is not None:
        return shot_frame(pose, progress)
    return loop_frame(pose, t)


def sprite_name(pose: str, frame: int) -> str:
    """Artwork basename for a pose frame, e.g. ``pet_walk_2``."""
    return f"pet_{pose}_{frame % frame_count(pose)}"


def all_sprite_names() -> list[str]:
    return [
        sprite_name(pose, frame)
        for pose in ANIMS
        for frame in range(frame_count(pose))
    ]


def _check_frame_counts() -> None:
    """The timing table and the artwork table must agree."""
    for pose, anim in ANIMS.items():
        poses = ANIMATION_POSES.get(pose)
        if poses is None:
            raise ValueError(f"no artwork defined for pose {pose!r}")
        if len(poses) != anim.frames:
            raise ValueError(
                f"pose {pose!r}: {anim.frames} frames declared, "
                f"{len(poses)} drawn"
            )


_check_frame_counts()

"""Behaviour brain: decides where the pet goes and which pose it strikes.

Like :mod:`lappet.state` this is Qt-free. It works on plain numbers so the
whole decision tree can be driven from tests without opening a window.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum

from . import animation
from . import config as C
from .state import Activity, PetState


class Mode(str, Enum):
    ROAM = "roam"
    SNIFF = "sniff"
    CHASE_CURSOR = "chase_cursor"
    PLAY_TOY = "play_toy"
    GO_SLEEP = "go_sleep"
    SLEEP = "sleep"
    GO_SAD = "go_sad"
    SAD = "sad"
    TRICK = "trick"
    GO_EAT = "go_eat"
    EAT = "eat"


@dataclass
class Toy:
    kind: str          # "ball" | "bone"
    x: float
    y: float


@dataclass
class World:
    """Everything the brain needs to know about the outside world."""

    bounds: tuple[float, float, float, float]  # x, y, w, h of the usable area
    cursor: tuple[float, float] = (0.0, 0.0)
    idle_seconds: float = 0.0
    toys: list[Toy] = field(default_factory=list)
    food: Toy | None = None


@dataclass
class Visual:
    """What the renderer should draw this frame.

    Pixel art is never rotated or non-uniformly scaled - that would blur the
    pixels - so movement and squash come from the artwork's own frames. Only
    ``bob`` displaces the sprite, and only where the pet genuinely leaves the
    ground.
    """

    pose: str = "idle"
    frame: int = 0
    facing: int = 1          # 1 = right, -1 = left
    bob: float = 0.0         # vertical offset in px (negative = up)
    emote: str | None = None  # "sniff" | "bump" | "zzz" | "heart" | "hungry"


class Behavior:
    """Drives the pet's position and pose from the world + its vitals."""

    def __init__(
        self,
        state: PetState,
        bounds: tuple[float, float, float, float],
        rng: random.Random | None = None,
    ) -> None:
        self.state = state
        self.bounds = bounds
        self.rng = rng or random.Random()
        # How much room the pet takes up. The overlay overrides this to match
        # whatever sprite pack is installed.
        self.pet_size = float(C.PET_SIZE)

        bx, by, bw, bh = bounds
        self.x = bx + bw * 0.5
        self.y = by + bh * 0.5
        self.facing = 1
        self.mode = Mode.ROAM
        self.speed = 0.0

        self._target: tuple[float, float] | None = None
        self._pause = 0.0
        self._trick: str | None = None
        self._trick_t = 0.0
        self._trick_len = 0.0
        self._orbit = 0.0
        self._eat_t = 0.0
        self._emote: str | None = None
        self._emote_t = 0.0
        self._anim = 0.0
        self._vx = 0.0  # smoothed horizontal velocity, drives `facing`

    # ------------------------------------------------------------ helpers --
    @property
    def pos(self) -> tuple[float, float]:
        return self.x, self.y

    def set_bounds(self, bounds: tuple[float, float, float, float]) -> None:
        self.bounds = bounds
        self.x, self.y = self._clamp(self.x, self.y)
        self._target = None

    def _clamp(self, x: float, y: float) -> tuple[float, float]:
        bx, by, bw, bh = self.bounds
        half = self.pet_size * 0.5
        m = C.EDGE_MARGIN
        return (
            min(max(x, bx + half + m), bx + bw - half - m),
            min(max(y, by + half + m), by + bh - half - m),
        )

    def _sleep_spot(self) -> tuple[float, float]:
        """Middle of the left edge."""
        bx, by, bw, bh = self.bounds
        return self._clamp(bx + self.pet_size * 0.5, by + bh * 0.5)

    def _sad_spot(self) -> tuple[float, float]:
        """Bottom-right corner of the work area (just above the taskbar)."""
        bx, by, bw, bh = self.bounds
        return self._clamp(bx + bw - self.pet_size * 0.5, by + bh - self.pet_size * 0.5)

    def _random_point(self, boundary: bool | None = None) -> tuple[float, float]:
        bx, by, bw, bh = self.bounds
        half = self.pet_size * 0.5 + C.EDGE_MARGIN
        if boundary is None:
            boundary = self.rng.random() < C.BOUNDARY_BIAS
        if boundary:
            # Walk the perimeter of the inset rectangle.
            per_w = max(1.0, bw - 2 * half)
            per_h = max(1.0, bh - 2 * half)
            t = self.rng.random() * (2 * per_w + 2 * per_h)
            if t < per_w:
                return bx + half + t, by + half
            t -= per_w
            if t < per_h:
                return bx + bw - half, by + half + t
            t -= per_h
            if t < per_w:
                return bx + bw - half - t, by + bh - half
            t -= per_w
            return bx + half, by + bh - half - t
        return (
            self.rng.uniform(bx + half, bx + bw - half),
            self.rng.uniform(by + half, by + bh - half),
        )

    def _emit(self, emote: str, seconds: float = 1.6) -> None:
        self._emote = emote
        self._emote_t = seconds

    # ---------------------------------------------------------- user input --
    def do_trick(self, name: str | None = None) -> str:
        """Play one of the five cute actions. Returns the chosen trick."""
        trick = name if name in C.TRICK_DURATION else self.rng.choice(C.TRICKS)
        self._trick = trick
        self._trick_len = C.TRICK_DURATION[trick]
        self._trick_t = 0.0
        self._emit("heart", self._trick_len)
        return trick

    def teleport_away(self) -> tuple[float, float]:
        """Jump to a random *different* region of the screen."""
        bx, by, bw, bh = self.bounds
        # Split the work area into a 3x3 grid and pick a cell we are not in.
        col = min(2, int((self.x - bx) / max(1.0, bw / 3)))
        row = min(2, int((self.y - by) / max(1.0, bh / 3)))
        cells = [(c, r) for c in range(3) for r in range(3) if (c, r) != (col, row)]
        c, r = self.rng.choice(cells)
        half = self.pet_size * 0.5 + C.EDGE_MARGIN
        nx = self.rng.uniform(bx + c * bw / 3 + half, bx + (c + 1) * bw / 3 - half)
        ny = self.rng.uniform(by + r * bh / 3 + half, by + (r + 1) * bh / 3 - half)
        self.x, self.y = self._clamp(nx, ny)
        self._target = None
        self._trick = None
        self._pause = 0.25
        self._emit("bump", 0.8)
        self._reset_facing()  # a teleport is not travel; do not turn to face it
        return self.x, self.y

    def nudge_to(self, x: float, y: float) -> None:
        self.x, self.y = self._clamp(x, y)
        self._target = None
        self._reset_facing()

    # -------------------------------------------------------------- update --
    def update(self, dt: float, world: World) -> Activity:
        """Advance the brain; returns how strenuous this frame was."""
        self.bounds = world.bounds
        self._anim += dt
        if self._emote_t > 0:
            self._emote_t -= dt
            if self._emote_t <= 0:
                self._emote = None

        mode = self._choose_mode(world)
        if mode is not self.mode:
            self._on_mode_change(self.mode, mode)
            self.mode = mode

        handler = {
            Mode.GO_EAT: self._do_go_eat,
            Mode.EAT: self._do_eat,
            Mode.GO_SLEEP: self._do_go_sleep,
            Mode.SLEEP: self._do_sleep,
            Mode.GO_SAD: self._do_go_sad,
            Mode.SAD: self._do_sad,
            Mode.TRICK: self._do_trick,
            Mode.PLAY_TOY: self._do_play_toy,
            Mode.CHASE_CURSOR: self._do_chase_cursor,
            Mode.SNIFF: self._do_sniff,
            Mode.ROAM: self._do_roam,
        }[self.mode]
        prev_x = self.x
        handler(dt, world)

        self.x, self.y = self._clamp(self.x, self.y)
        self._update_facing(self.x - prev_x, dt)
        return self._activity()

    def _update_facing(self, dx: float, dt: float) -> None:
        """Point the sprite the way the pet is actually travelling.

        Decided here, once, from real movement - the individual steering
        routines must not set `facing` themselves, or each one grows its own
        subtly different rule.
        """
        if dt <= 0:
            return
        self._vx = dx / dt
        if C.FACING_TURN_SPEED <= abs(self._vx) <= C.FACING_MAX_SPEED:
            self.facing = 1 if self._vx > 0 else -1

    def _reset_facing(self) -> None:
        """Forget the last velocity after a jump that is not travel."""
        self._vx = 0.0

    def _choose_mode(self, world: World) -> Mode:
        st = self.state
        if world.food is not None:
            near = self._distance(world.food.x, world.food.y) <= C.ARRIVE_RADIUS * 1.6
            return Mode.EAT if (near or self.mode is Mode.EAT) else Mode.GO_EAT
        # A nap already under way runs its full 15 minutes, whatever else
        # happens. Otherwise going hungry outranks going to bed: a starving
        # pet must sulk in the corner rather than quietly napping the neglect
        # off, since sulking is the signal that asks the user for food.
        if st.sleeping:
            return Mode.SLEEP
        if st.is_starving:
            spot = self._sad_spot()
            at_spot = math.dist((self.x, self.y), spot) <= C.ARRIVE_RADIUS
            return Mode.SAD if (at_spot or self.mode is Mode.SAD) else Mode.GO_SAD
        if st.needs_sleep:
            return Mode.GO_SLEEP
        if self._trick is not None:
            return Mode.TRICK
        if world.toys:
            return Mode.PLAY_TOY
        if world.idle_seconds >= C.IDLE_BEFORE_CURSOR_PLAY:
            return Mode.CHASE_CURSOR
        return Mode.SNIFF if self.mode is Mode.SNIFF and self._pause > 0 else Mode.ROAM

    def _on_mode_change(self, old: Mode, new: Mode) -> None:
        self._target = None
        self._pause = 0.0
        if new is Mode.EAT:
            self._eat_t = 0.0
        if new in (Mode.PLAY_TOY, Mode.CHASE_CURSOR):
            self._orbit = self.rng.uniform(0, math.tau)
        if old is Mode.SLEEP and new is not Mode.SLEEP:
            self._emit("heart", 1.5)

    def _activity(self) -> Activity:
        if self.mode is Mode.SLEEP:
            return Activity.SLEEPING
        if self.mode in (Mode.PLAY_TOY, Mode.CHASE_CURSOR):
            return Activity.PLAYING
        if self.speed > 1.0:
            return Activity.MOVING
        return Activity.RESTING

    # ------------------------------------------------------------ steering --
    def _distance(self, x: float, y: float) -> float:
        return math.dist((self.x, self.y), (x, y))

    def _move_toward(self, tx: float, ty: float, dt: float, speed: float) -> bool:
        """Step toward a point. Returns True once we have arrived."""
        dx, dy = tx - self.x, ty - self.y
        dist = math.hypot(dx, dy)
        if dist <= max(C.ARRIVE_RADIUS, speed * dt):
            self.x, self.y = tx, ty
            self.speed = 0.0
            return True
        step = speed * dt
        self.x += dx / dist * step
        self.y += dy / dist * step
        self.speed = speed
        return False

    def _hold(self, dt: float) -> None:
        self.speed = 0.0

    # -------------------------------------------------------------- states --
    def _do_roam(self, dt: float, world: World) -> None:
        if self._pause > 0:
            self._pause -= dt
            self._hold(dt)
            return
        if self._target is None:
            self._target = self._random_point()
        if self._move_toward(*self._target, dt, C.SPEED_WALK):
            self._target = None
            if self.rng.random() < C.SNIFF_CHANCE:
                # Pretend there is a desktop icon here worth investigating.
                self.mode = Mode.SNIFF
                self._pause = self.rng.uniform(*C.SNIFF_DURATION)
                self._emit(self.rng.choice(["sniff", "sniff", "bump"]), self._pause)
            else:
                self._pause = self.rng.uniform(*C.ROAM_PAUSE)

    def _do_sniff(self, dt: float, world: World) -> None:
        self._pause -= dt
        self._hold(dt)
        if self._pause <= 0:
            self.mode = Mode.ROAM
            self._target = None

    def _do_chase_cursor(self, dt: float, world: World) -> None:
        self._orbit_around(world.cursor, dt, C.SPEED_RUN)

    def _do_play_toy(self, dt: float, world: World) -> None:
        toy = min(world.toys, key=lambda t: self._distance(t.x, t.y))
        self._orbit_around((toy.x, toy.y), dt, C.SPEED_RUN)

    def _orbit_around(self, point: tuple[float, float], dt: float, speed: float) -> None:
        """Run to a point, then circle it playfully."""
        px, py = point
        dist = self._distance(px, py)
        if dist > C.PLAY_ORBIT * 1.6:
            self._move_toward(px, py, dt, speed)
            return
        self._orbit += C.PLAY_ORBIT_SPEED * dt
        tx = px + math.cos(self._orbit) * C.PLAY_ORBIT
        ty = py + math.sin(self._orbit) * C.PLAY_ORBIT * 0.55
        self.x += (tx - self.x) * min(1.0, dt * 6.0)
        self.y += (ty - self.y) * min(1.0, dt * 6.0)
        self.speed = speed * 0.8

    def _do_go_sleep(self, dt: float, world: World) -> None:
        if self._move_toward(*self._sleep_spot(), dt, C.SPEED_WALK * 0.8):
            self.state.start_sleep()
            self.mode = Mode.SLEEP

    def _do_sleep(self, dt: float, world: World) -> None:
        # Drift to the pillow if we were teleported mid-nap.
        self._move_toward(*self._sleep_spot(), dt, C.SPEED_WALK * 0.6)
        self._hold(dt)
        self._emit("zzz", 0.5)

    def _do_go_sad(self, dt: float, world: World) -> None:
        if self._move_toward(*self._sad_spot(), dt, C.SPEED_WALK * 0.7):
            self.mode = Mode.SAD

    def _do_sad(self, dt: float, world: World) -> None:
        self._move_toward(*self._sad_spot(), dt, C.SPEED_WALK * 0.7)
        self._hold(dt)
        self._emit("hungry", 0.5)

    def _do_trick(self, dt: float, world: World) -> None:
        self._trick_t += dt
        self._hold(dt)
        if self._trick_t >= self._trick_len:
            self._trick = None
            self.mode = Mode.ROAM

    def _do_go_eat(self, dt: float, world: World) -> None:
        if world.food is None:
            return
        self._move_toward(world.food.x, world.food.y, dt, C.SPEED_RUN)

    def _do_eat(self, dt: float, world: World) -> None:
        self._hold(dt)
        self._eat_t += dt
        self._emit("heart", 0.5)

    @property
    def eat_progress(self) -> float:
        return self._eat_t

    # -------------------------------------------------------------- visual --
    def visual(self) -> Visual:
        pose, progress, bob = self._pose_now()
        return Visual(
            pose=pose,
            frame=animation.frame_for(pose, self._anim, progress),
            facing=self.facing,
            bob=bob,
            emote=self._emote,
        )

    def _pose_now(self) -> tuple[str, float | None, float]:
        """(pose, one-shot progress or None, vertical offset in px)."""
        if self.mode is Mode.SLEEP:
            return "sleep", None, 0.0
        if self.mode is Mode.SAD:
            return "sad", None, 0.0
        if self.mode is Mode.EAT:
            return "eat", None, 0.0
        if self.mode is Mode.TRICK and self._trick:
            return self._trick_pose()
        if self.mode is Mode.SNIFF:
            return "sniff", None, 0.0
        return self._gait(), None, 0.0

    def _gait(self) -> str:
        if self.speed >= C.SPEED_RUN * 0.7:
            return "run"
        return "walk" if self.speed > 1.0 else "idle"

    def _trick_pose(self) -> tuple[str, float, float]:
        progress = min(1.0, self._trick_t / max(1e-6, self._trick_len))
        pose = animation.TRICK_POSES[self._trick]
        # The jump is the one trick that actually leaves the ground; the rest
        # of the motion lives in the frames themselves.
        bob = -math.sin(progress * math.pi) * 46.0 if pose == "jump" else 0.0
        return pose, progress, bob

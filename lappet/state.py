"""Pure simulation state for the pet: hunger, energy, mood.

Deliberately free of any Qt import so it can be unit tested headlessly and so
the UI layer can be swapped without touching the rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from . import config as C


class Mood(str, Enum):
    HAPPY = "happy"
    NEUTRAL = "neutral"
    HUNGRY = "hungry"
    SAD = "sad"
    SLEEPY = "sleepy"
    ASLEEP = "asleep"


class Activity(str, Enum):
    """How hard the pet is working right now — drives energy drain."""

    RESTING = "resting"
    MOVING = "moving"
    PLAYING = "playing"
    SLEEPING = "sleeping"


@dataclass
class PetState:
    """The pet's vitals and the clock that ages them."""

    energy: float = C.ENERGY_START
    time_since_fed: float = 0.0
    clock: float = 0.0            # total simulated seconds the app has run
    sleeping: bool = False
    sleep_remaining: float = 0.0
    meals_eaten: int = 0
    # Set when a nap completes so the UI can play a little wake-up beat.
    just_woke: bool = field(default=False, repr=False)

    # ------------------------------------------------------------- update --
    def tick(self, dt: float, activity: Activity) -> None:
        """Advance the simulation by ``dt`` simulated seconds."""
        if dt <= 0:
            return
        self.clock += dt
        self.just_woke = False

        if self.sleeping:
            self.sleep_remaining -= dt
            # A nap still costs the pet its meal timer, but not energy.
            self.time_since_fed += dt
            if self.sleep_remaining <= 0:
                self.sleeping = False
                self.sleep_remaining = 0.0
                self.energy = C.ENERGY_WAKE_VALUE
                self.just_woke = True
            return

        self.time_since_fed += dt
        self.energy = max(0.0, self.energy - self._drain_rate(activity) * dt)

    @staticmethod
    def _drain_rate(activity: Activity) -> float:
        if activity is Activity.PLAYING:
            return C.ENERGY_DRAIN_PLAYING
        if activity is Activity.MOVING:
            return C.ENERGY_DRAIN_MOVING
        return C.ENERGY_DRAIN_IDLE

    # ------------------------------------------------------------ actions --
    def feed(self) -> None:
        """Give the pet a meal: resets hunger, small energy top-up."""
        self.time_since_fed = 0.0
        self.meals_eaten += 1
        self.energy = min(C.ENERGY_MAX, self.energy + C.FEED_ENERGY_BONUS)

    def start_sleep(self) -> None:
        if self.sleeping:
            return
        self.sleeping = True
        self.sleep_remaining = C.SLEEP_DURATION

    def wake(self) -> None:
        """Force an early wake-up (used when the user feeds a sleeping pet)."""
        if not self.sleeping:
            return
        self.sleeping = False
        self.sleep_remaining = 0.0
        self.energy = max(self.energy, C.ENERGY_WAKE_VALUE * 0.5)

    # ----------------------------------------------------------- queries ---
    @property
    def is_hungry(self) -> bool:
        return self.time_since_fed >= C.FEED_INTERVAL

    @property
    def is_starving(self) -> bool:
        """Two hours without food — the pet gives up and sulks."""
        return self.time_since_fed >= C.SAD_AFTER

    @property
    def needs_sleep(self) -> bool:
        return self.energy <= C.ENERGY_SLEEP_THRESHOLD

    @property
    def mood(self) -> Mood:
        if self.sleeping:
            return Mood.ASLEEP
        if self.is_starving:
            return Mood.SAD
        if self.needs_sleep:
            return Mood.SLEEPY
        if self.is_hungry:
            return Mood.HUNGRY
        if self.energy > 60.0:
            return Mood.HAPPY
        return Mood.NEUTRAL

    @property
    def hunger_fraction(self) -> float:
        """0.0 = just fed, 1.0 = due for a meal (clamped)."""
        return min(1.0, self.time_since_fed / C.FEED_INTERVAL)

    def status_line(self) -> str:
        mins = int(self.time_since_fed // 60)
        if self.sleeping:
            left = int(self.sleep_remaining // 60) + 1
            return f"Asleep — {left} min left"
        return f"{self.mood.value.title()} · energy {self.energy:.0f}% · fed {mins} min ago"

"""Vitals: hunger, energy and the 15-minute nap."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lappet import config as C  # noqa: E402
from lappet.state import Activity, Mood, PetState  # noqa: E402


def run(state: PetState, seconds: float, activity=Activity.RESTING, step=1.0) -> None:
    remaining = seconds
    while remaining > 0:
        dt = min(step, remaining)
        state.tick(dt, activity)
        remaining -= dt


def test_hunger_thresholds():
    s = PetState()
    assert not s.is_hungry
    run(s, C.FEED_INTERVAL - 5)
    assert not s.is_hungry, "should not be hungry a few seconds early"
    run(s, 10)
    assert s.is_hungry and not s.is_starving
    run(s, C.SAD_AFTER - s.time_since_fed + 1)
    assert s.is_starving
    assert s.mood is Mood.SAD


def test_feeding_resets_hunger():
    s = PetState()
    run(s, C.SAD_AFTER + 60)
    assert s.is_starving
    s.feed()
    assert s.time_since_fed == 0
    assert not s.is_hungry and not s.is_starving
    assert s.meals_eaten == 1


def test_energy_drains_faster_when_playing():
    resting, playing = PetState(), PetState()
    run(resting, 600, Activity.RESTING)
    run(playing, 600, Activity.PLAYING)
    assert playing.energy < resting.energy < C.ENERGY_START


def test_energy_never_negative():
    s = PetState(energy=1.0)
    run(s, 10 * C.HOUR, Activity.PLAYING, step=5.0)
    assert s.energy == 0.0


def test_nap_lasts_exactly_fifteen_minutes():
    s = PetState(energy=5.0)
    assert s.needs_sleep
    s.start_sleep()
    assert s.sleeping

    run(s, C.SLEEP_DURATION - 1.0, Activity.SLEEPING, step=1.0)
    assert s.sleeping, "must still be asleep one second before the alarm"

    run(s, 1.0, Activity.SLEEPING)
    assert not s.sleeping
    assert s.just_woke
    assert s.energy == C.ENERGY_WAKE_VALUE
    assert not s.needs_sleep


def test_sleeping_does_not_drain_energy_but_hunger_still_ticks():
    s = PetState(energy=10.0)
    s.start_sleep()
    before_energy = s.energy
    run(s, 60, Activity.SLEEPING)
    assert s.energy == before_energy
    assert s.time_since_fed == 60


def test_feed_wakes_a_sleeping_pet():
    s = PetState(energy=5.0)
    s.start_sleep()
    s.wake()
    assert not s.sleeping
    assert s.sleep_remaining == 0.0


def test_mood_ladder():
    assert PetState(energy=90).mood is Mood.HAPPY
    assert PetState(energy=40).mood is Mood.NEUTRAL
    assert PetState(energy=5).mood is Mood.SLEEPY
    hungry = PetState(energy=90, time_since_fed=C.FEED_INTERVAL + 1)
    assert hungry.mood is Mood.HUNGRY
    starving = PetState(energy=90, time_since_fed=C.SAD_AFTER + 1)
    assert starving.mood is Mood.SAD


def test_zero_and_negative_dt_are_ignored():
    s = PetState()
    s.tick(0, Activity.MOVING)
    s.tick(-5, Activity.MOVING)
    assert s.clock == 0 and s.time_since_fed == 0

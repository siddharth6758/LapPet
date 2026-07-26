"""Behaviour brain: roaming, cursor play, toys, sleep spot, sad corner, tricks."""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lappet import config as C  # noqa: E402
from lappet.behavior import Behavior, Mode, Toy, World  # noqa: E402
from lappet.state import Activity, PetState  # noqa: E402

BOUNDS = (0.0, 0.0, 1920.0, 1040.0)  # a 1080p screen minus the taskbar
DT = 1 / 60


def make(state: PetState | None = None, seed: int = 7) -> Behavior:
    return Behavior(state or PetState(), BOUNDS, rng=random.Random(seed))


def world(**kw) -> World:
    kw.setdefault("bounds", BOUNDS)
    return World(**kw)


def simulate(b: Behavior, seconds: float, w: World, dt: float = DT):
    """Drive brain and vitals together, exactly as the overlay's loop does."""
    steps = int(seconds / dt)
    last = Activity.RESTING
    for _ in range(steps):
        last = b.update(dt, w)
        b.state.tick(dt, last)
    return last


def test_stays_inside_bounds_while_roaming():
    b = make()
    w = world()
    half = C.PET_SIZE / 2
    for _ in range(60 * 120):  # two simulated minutes
        b.update(DT, w)
        assert BOUNDS[0] <= b.x - half + C.EDGE_MARGIN + 1
        assert b.x + half - C.EDGE_MARGIN - 1 <= BOUNDS[0] + BOUNDS[2]
        assert BOUNDS[1] <= b.y - half + C.EDGE_MARGIN + 1
        assert b.y + half - C.EDGE_MARGIN - 1 <= BOUNDS[1] + BOUNDS[3]


def test_roaming_actually_moves_and_sniffs():
    b = make()
    w = world()
    start = b.pos
    modes = set()
    for _ in range(60 * 90):
        b.update(DT, w)
        modes.add(b.mode)
    assert math.dist(start, b.pos) > 50, "the pet should have wandered off"
    assert Mode.ROAM in modes
    assert Mode.SNIFF in modes, "the pet should stop to sniff imaginary things"


def test_roaming_prefers_the_screen_edges():
    b = make()
    pts = [b._random_point() for _ in range(400)]
    half = C.PET_SIZE / 2 + C.EDGE_MARGIN
    on_edge = sum(
        1
        for x, y in pts
        if min(x - half, BOUNDS[2] - half - x, y - half, BOUNDS[3] - half - y) < 1.0
    )
    assert on_edge / len(pts) > 0.5


def test_idle_user_triggers_cursor_play():
    b = make()
    busy = world(cursor=(400, 300), idle_seconds=0.0)
    simulate(b, 2, busy)
    assert b.mode in (Mode.ROAM, Mode.SNIFF)

    idle = world(cursor=(400, 300), idle_seconds=C.IDLE_BEFORE_CURSOR_PLAY + 0.1)
    activity = simulate(b, 20, idle)
    assert b.mode is Mode.CHASE_CURSOR
    assert activity is Activity.PLAYING
    assert math.dist(b.pos, (400, 300)) < C.PLAY_ORBIT * 1.8


def test_cursor_play_stops_when_the_user_returns():
    b = make()
    simulate(b, 20, world(cursor=(900, 500), idle_seconds=30))
    assert b.mode is Mode.CHASE_CURSOR
    simulate(b, 1, world(cursor=(900, 500), idle_seconds=0.0))
    assert b.mode is not Mode.CHASE_CURSOR


def test_pet_goes_to_a_toy_and_plays_with_it():
    b = make()
    ball = Toy("ball", 1500.0, 800.0)
    w = world(toys=[ball])
    simulate(b, 25, w)
    assert b.mode is Mode.PLAY_TOY
    assert math.dist(b.pos, (ball.x, ball.y)) < C.PLAY_ORBIT * 1.7


def test_pet_picks_the_nearer_toy():
    b = make()
    b.nudge_to(200, 200)
    near = Toy("ball", 320.0, 260.0)
    far = Toy("bone", 1700.0, 900.0)
    simulate(b, 12, world(toys=[near, far]))
    assert math.dist(b.pos, (near.x, near.y)) < math.dist(b.pos, (far.x, far.y))


def test_toys_outrank_cursor_play():
    b = make()
    w = world(cursor=(100, 100), idle_seconds=60, toys=[Toy("bone", 1600.0, 900.0)])
    simulate(b, 5, w)
    assert b.mode is Mode.PLAY_TOY


def test_low_energy_sends_the_pet_to_the_middle_left_edge():
    st = PetState(energy=5.0)
    b = make(st)
    b.nudge_to(1800, 200)
    simulate(b, 60, world())
    assert b.mode is Mode.SLEEP
    assert st.sleeping
    spot = b._sleep_spot()
    assert math.dist(b.pos, spot) < 2.0
    assert b.x < BOUNDS[2] * 0.1, "should be hugging the left edge"
    assert abs(b.y - BOUNDS[3] / 2) < 5, "should be vertically centred"


def test_sleep_beats_toys_and_cursor():
    st = PetState(energy=2.0)
    b = make(st)
    w = world(idle_seconds=99, toys=[Toy("ball", 900.0, 500.0)])
    simulate(b, 40, w)
    assert b.mode is Mode.SLEEP


def test_starving_pet_sulks_in_the_bottom_right():
    st = PetState(time_since_fed=C.SAD_AFTER + 1)
    b = make(st)
    b.nudge_to(200, 200)
    simulate(b, 60, world(idle_seconds=99))
    assert b.mode is Mode.SAD
    assert b.x > BOUNDS[2] * 0.9 and b.y > BOUNDS[3] * 0.9
    assert b.visual().pose == "sad"


def test_starving_outranks_going_to_sleep():
    """Both triggers fire together in normal use; sulking must win, or the
    pet would nap the neglect off and never show the sad state."""
    st = PetState(energy=0.0, time_since_fed=C.SAD_AFTER + 1)
    assert st.needs_sleep and st.is_starving
    b = make(st)
    b.nudge_to(400, 300)
    simulate(b, 60, world())
    assert b.mode is Mode.SAD
    assert not st.sleeping
    assert b.x > BOUNDS[2] * 0.9 and b.y > BOUNDS[3] * 0.9


def test_a_nap_in_progress_is_never_cut_short_by_hunger():
    st = PetState(energy=1.0)
    b = make(st)
    b.nudge_to(*b._sleep_spot())
    simulate(b, 2, world())
    assert st.sleeping

    st.time_since_fed = C.SAD_AFTER + 1  # crosses the sad threshold mid-nap
    simulate(b, 5, world())
    assert b.mode is Mode.SLEEP, "the 15-minute nap must run to completion"
    assert st.sleeping

    # Once the alarm goes off, the sad state takes over.
    st.sleep_remaining = 0.1
    simulate(b, 40, world())
    assert not st.sleeping
    assert b.mode in (Mode.GO_SAD, Mode.SAD)


def test_feeding_a_sad_exhausted_pet_lets_it_sleep_again():
    st = PetState(energy=0.0, time_since_fed=C.SAD_AFTER + 1)
    b = make(st)
    simulate(b, 30, world())
    assert b.mode is Mode.SAD

    st.feed()  # energy is still low, so now the nap is allowed
    simulate(b, 60, world())
    assert b.mode is Mode.SLEEP
    assert st.sleeping


def test_food_outranks_the_sad_state():
    st = PetState(time_since_fed=C.SAD_AFTER + 1)
    b = make(st)
    w = world(food=Toy("food", 500.0, 400.0))
    simulate(b, 30, w)
    assert b.mode is Mode.EAT
    assert b.eat_progress > 0


def test_every_trick_runs_and_finishes():
    for trick in C.TRICKS:
        b = make()
        assert b.do_trick(trick) == trick
        b.update(DT, world())
        assert b.mode is Mode.TRICK
        poses = set()
        for _ in range(int(C.TRICK_DURATION[trick] / DT) + 2):
            b.update(DT, world())
            poses.add(b.visual().pose)
        assert b.mode is not Mode.TRICK, f"{trick} never ended"
        assert poses, f"{trick} produced no frames"


def test_click_trick_is_one_of_the_five():
    b = make()
    assert set(C.TRICKS) == {"bark", "rollover", "sit", "jump", "spin"}
    chosen = {b.do_trick() for _ in range(60)}
    assert chosen <= set(C.TRICKS)
    assert len(chosen) > 1, "the trick should be random"


def test_pet_does_not_drift_while_doing_a_trick():
    b = make()
    b.nudge_to(800, 400)
    b.do_trick("spin")
    before = b.pos
    simulate(b, C.TRICK_DURATION["spin"] * 0.5, world())
    assert math.dist(before, b.pos) < 1.0


def test_triple_click_teleports_to_a_different_third_of_the_screen():
    b = make()
    for _ in range(30):
        old_cell = (int(b.x / (BOUNDS[2] / 3)), int(b.y / (BOUNDS[3] / 3)))
        b.teleport_away()
        new_cell = (int(b.x / (BOUNDS[2] / 3)), int(b.y / (BOUNDS[3] / 3)))
        assert new_cell != old_cell
        assert C.PET_SIZE / 2 <= b.x <= BOUNDS[2] - C.PET_SIZE / 2


def test_bounds_change_keeps_the_pet_on_screen():
    b = make()
    b.nudge_to(1900, 1030)
    b.set_bounds((0.0, 0.0, 800.0, 600.0))
    assert b.x <= 800 - C.PET_SIZE / 2
    assert b.y <= 600 - C.PET_SIZE / 2


def test_activity_reporting_matches_what_the_pet_is_doing():
    b = make()
    assert simulate(b, 3, world(idle_seconds=99, cursor=(960, 520))) is Activity.PLAYING
    st = PetState(energy=1.0)
    b2 = make(st)
    assert simulate(b2, 60, world()) is Activity.SLEEPING


def test_visual_is_always_renderable():
    from lappet.animation import ANIMS, frame_count

    seen = set()
    for st, w in [
        (PetState(), world()),
        (PetState(), world(idle_seconds=99)),
        (PetState(), world(toys=[Toy("ball", 500.0, 500.0)])),
        (PetState(energy=1.0), world()),
        (PetState(time_since_fed=C.SAD_AFTER + 1), world()),
        (PetState(), world(food=Toy("food", 500.0, 500.0))),
    ]:
        b = make(st)
        for _ in range(60 * 40):
            b.update(DT, w)
            v = b.visual()
            seen.add(v.pose)
            assert v.pose in ANIMS, f"unknown pose {v.pose}"
            assert 0 <= v.frame < frame_count(v.pose), f"{v.pose} frame {v.frame}"
            assert -60 <= v.bob <= 60
            assert v.facing in (1, -1)
    assert {"idle", "walk", "run", "sleep", "sad", "eat"} <= seen


def test_gait_changes_with_speed():
    b = make()
    b.speed = 0.0
    assert b.visual().pose == "idle"
    b.speed = C.SPEED_WALK
    assert b.visual().pose == "walk"
    b.speed = C.SPEED_RUN
    assert b.visual().pose == "run"


def test_walking_animation_advances_over_time():
    """The frame must change as the pet moves, or it would slide along
    frozen in a single pose."""
    b = make()
    frames = set()
    for _ in range(120):
        b.update(DT, world(idle_seconds=99, cursor=(1500, 800)))
        v = b.visual()
        if v.pose in ("walk", "run"):
            frames.add(v.frame)
    assert len(frames) >= 3, f"gait animation barely moved: {frames}"


def test_each_trick_plays_its_own_animation_through():
    from lappet.animation import TRICK_POSES, frame_count

    for trick in C.TRICKS:
        b = make()
        b.do_trick(trick)
        pose = TRICK_POSES[trick]
        frames = set()
        for _ in range(int(C.TRICK_DURATION[trick] / DT)):
            b.update(DT, world())
            v = b.visual()
            if v.pose == pose:
                frames.add(v.frame)
        assert frames == set(range(frame_count(pose))), (
            f"{trick} showed {sorted(frames)} of {frame_count(pose)} frames"
        )


def test_only_the_jump_leaves_the_ground():
    for trick in C.TRICKS:
        b = make()
        b.do_trick(trick)
        lift = 0.0
        for _ in range(int(C.TRICK_DURATION[trick] / DT)):
            b.update(DT, world())
            lift = min(lift, b.visual().bob)
        if trick == "jump":
            assert lift < -20, "the jump should visibly leave the ground"
        else:
            assert lift == 0.0, f"{trick} should not float"

"""Frame sequencing: looping poses, one-shot tricks, and sprite naming."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from lappet import animation as A  # noqa: E402
from lappet import config as C  # noqa: E402
from lappet.petart import ANIMATION_POSES  # noqa: E402


def test_every_pose_has_matching_artwork():
    for pose, anim in A.ANIMS.items():
        assert pose in ANIMATION_POSES, f"no art for {pose}"
        assert len(ANIMATION_POSES[pose]) == anim.frames


def test_all_five_tricks_map_to_a_pose():
    assert set(A.TRICK_POSES) == set(C.TRICKS)
    for pose in A.TRICK_POSES.values():
        assert pose in A.ANIMS


def test_multi_frame_animations_everywhere():
    for pose, anim in A.ANIMS.items():
        assert anim.frames >= 2, f"{pose} is a single still frame"


@pytest.mark.parametrize("pose", sorted(A.ANIMS))
def test_loop_frame_stays_in_range_and_wraps(pose):
    n = A.frame_count(pose)
    seen = set()
    t = 0.0
    while t < 20.0:
        f = A.loop_frame(pose, t)
        assert 0 <= f < n
        seen.add(f)
        t += 1 / 60
    assert seen == set(range(n)), f"{pose} never shows all {n} frames"


def test_loop_frame_advances_at_the_declared_rate():
    anim = A.ANIMS["walk"]
    assert A.loop_frame("walk", 0.0) == 0
    assert A.loop_frame("walk", 1.0 / anim.fps) == 1
    # A full pass through all frames returns to the start.
    assert A.loop_frame("walk", anim.frames / anim.fps) == 0


@pytest.mark.parametrize("pose", sorted(A.ANIMS))
def test_shot_frame_stays_in_range_across_the_whole_run(pose):
    n = A.frame_count(pose)
    for i in range(0, 201):
        f = A.shot_frame(pose, i / 200)
        assert 0 <= f < n, f"{pose} at {i / 200}: frame {f} out of range"


def test_shot_frame_clamps_outside_zero_to_one():
    for pose in A.ANIMS:
        n = A.frame_count(pose)
        assert A.shot_frame(pose, -5.0) == 0
        assert 0 <= A.shot_frame(pose, 9.0) < n


def test_one_shot_animations_start_at_the_first_frame():
    for pose, anim in A.ANIMS.items():
        if anim.one_shot:
            assert A.shot_frame(pose, 0.0) == 0


def test_hold_last_poses_finish_on_their_final_frame():
    for pose, anim in A.ANIMS.items():
        if anim.one_shot and anim.hold_last:
            assert A.shot_frame(pose, 1.0) == anim.frames - 1, pose


def test_cycling_poses_repeat_within_one_run():
    """spin runs twice and bark three times over a single trick."""
    for pose in ("spin", "bark"):
        anim = A.ANIMS[pose]
        assert anim.cycles > 1
        frames = [A.shot_frame(pose, i / 400) for i in range(401)]
        # Count how often it returns to frame 0 after being elsewhere.
        restarts = sum(
            1 for a, b in zip(frames, frames[1:]) if b == 0 and a == anim.frames - 1
        )
        assert restarts >= anim.cycles - 1, f"{pose} did not cycle"


def test_frame_for_uses_progress_only_for_one_shot_poses():
    # A looping pose ignores progress entirely.
    assert A.frame_for("walk", 0.0, progress=0.99) == A.loop_frame("walk", 0.0)
    # A one-shot pose ignores the clock and follows progress.
    assert A.frame_for("roll", 123.4, progress=0.0) == 0
    assert A.frame_for("roll", 123.4, progress=1.0) == A.frame_count("roll") - 1


def test_frame_for_without_progress_falls_back_to_looping():
    assert A.frame_for("roll", 0.0) == A.loop_frame("roll", 0.0)


def test_sprite_names_are_unique_and_well_formed():
    names = A.all_sprite_names()
    assert len(names) == len(set(names))
    assert len(names) == sum(a.frames for a in A.ANIMS.values())
    assert "pet_walk_0" in names
    assert all(n.startswith("pet_") for n in names)


def test_sprite_name_wraps_out_of_range_frames():
    n = A.frame_count("walk")
    assert A.sprite_name("walk", n) == A.sprite_name("walk", 0)

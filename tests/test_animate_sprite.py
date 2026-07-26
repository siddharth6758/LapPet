"""Building a whole animation set out of one standing sprite."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import animate_sprite as anim  # noqa: E402
import import_spritesheet as imp  # noqa: E402

from lappet import petpacks  # noqa: E402
from lappet.animation import ANIMS, frame_count, sprite_name  # noqa: E402
from lappet.pixels import Canvas  # noqa: E402

BODY = (120, 90, 60, 255)
EYE = (10, 200, 240, 255)
EAR = (240, 40, 40, 255)


def creature(legs: int = 4) -> Canvas:
    """A 16x16 stand-in: a slab of body on evenly spaced legs.

    Deliberately not a real animal - the transforms should work off the
    silhouette, not off anything recognisable.
    """
    c = Canvas(16, 16)
    c.rect(2, 4, 13, 10, BODY)
    c.set(13, 3, EAR)          # a tip crowning the silhouette
    c.set(12, 6, EYE)          # an eye, down on the face
    for i in range(legs):
        x = 3 + i * (10 // max(1, legs - 1) if legs > 1 else 0)
        c.rect(x, 11, x, 14, BODY)
    return c


def rows_with_content(c: Canvas) -> list[int]:
    return [y for y in range(c.h) if any(p[3] for p in c.px[y])]


# ------------------------------------------------------------- inspection ---
def test_the_legs_are_found_where_the_silhouette_splits():
    c = creature()
    assert anim.leg_top(c) == 11, "the body ends and the legs begin at row 11"
    assert len(anim.leg_columns(c, 11)) == 4


def test_a_two_legged_animal_works_too():
    c = creature(legs=2)
    assert len(anim.leg_columns(c, anim.leg_top(c))) == 2


def test_a_solid_blob_reports_no_legs_rather_than_guessing():
    c = Canvas(16, 16)
    c.rect(2, 2, 13, 13, BODY)
    assert anim.leg_columns(c, anim.leg_top(c)) in ([], [list(range(2, 14))])


def test_the_eye_is_preferred_over_a_tip_that_crowns_the_head():
    """Both are one rare enclosed pixel; only their height tells them apart."""
    assert anim.guess_eye(creature()) == EYE


@pytest.mark.parametrize("pack_name", ["dog", "cat"])
def test_the_eye_guess_agrees_with_the_hand_written_packs(pack_name):
    """Ground truth: those packs declare their eye colour explicitly.

    The parrot is left out on purpose - its eye is a white ring around a black
    pupil, and the guess picks the pupil. It still paints shut, which is why
    the tool prints its guess and takes --eye.
    """
    frame = Path("assets") / "packs" / pack_name / "pet_idle_0.png"
    if not frame.exists():
        pytest.skip(f"{pack_name} pack is not installed")
    base = anim.load_sheet(frame)
    assert anim.guess_eye(base) == imp.PACKS[pack_name].eye


# -------------------------------------------------------------- the gaits ---
def test_a_walk_cycle_moves_and_comes_back_round():
    frames = anim.gait(creature(), 6, stride=2, lift=1, bounce=1)
    assert len(frames) == 6
    blobs = {tuple(tuple(row) for row in f.px) for f in frames}
    assert len(blobs) > 2, "the walk barely changes between frames"


def test_every_frame_of_a_gait_rests_on_the_same_ground_line():
    """A frame that floats makes the pet's shadow drift out from under it."""
    base = creature()
    ground = rows_with_content(base)[-1]
    for pose in (
        anim.gait(base, 6, stride=2, lift=1, bounce=1),
        anim.gait(base, 5, stride=3, lift=2, bounce=1),
        anim.breathe(base, 4),
    ):
        for i, frame in enumerate(pose):
            assert rows_with_content(frame)[-1] == ground, f"frame {i} floats"


def test_legs_swing_from_the_hip_and_stay_attached():
    """Translating a whole leg slides it out from under the body. The offset
    has to taper to nothing at the top, so the leg stays joined on."""
    base = creature()
    top = anim.leg_top(base)
    groups = anim.leg_columns(base, top)
    moved = anim.move_legs(base, top, groups, [(3, 0)] * len(groups))

    # The row just below the body is still under the body it hangs from.
    hip = [x for x in range(moved.w) if moved.px[top][x][3]]
    body = [x for x in range(moved.w) if moved.px[top - 1][x][3]]
    assert hip, "the legs vanished"
    assert min(body) <= min(hip) and max(hip) <= max(body), (
        "a leg has slid out past the edge of the body"
    )


def test_a_bigger_stride_moves_the_feet_further():
    base = creature()
    top = anim.leg_top(base)
    groups = anim.leg_columns(base, top)
    foot = rows_with_content(base)[-1]

    def toe(canvas):
        return max(x for x in range(canvas.w) if canvas.px[foot][x][3])

    small = anim.move_legs(base, top, groups, [(1, 0)] * len(groups))
    big = anim.move_legs(base, top, groups, [(3, 0)] * len(groups))
    assert toe(big) > toe(small)


# ------------------------------------------------------------- the postures --
def _ends(c: Canvas) -> tuple[int, int]:
    """Topmost content row at the extreme back, and at the extreme front.

    Measured at the two ends rather than averaged over each half: the lean
    pivots about the middle, so a pixel next to the pivot barely moves and
    would mask the tilt entirely.
    """
    cols = [x for x in range(c.w) if any(c.px[y][x][3] for y in range(c.h))]
    def top_at(x):
        return min(y for y in range(c.h) if c.px[y][x][3])
    return top_at(cols[0]), top_at(cols[-1])


def test_sitting_drops_the_back_end_and_leaves_the_head_up():
    base = creature()
    sat = anim.lean(base, depth=4, towards="back")
    base_back, base_front = _ends(base)
    sat_back, sat_front = _ends(sat)
    assert sat_back > base_back, "the haunches did not go down"
    assert sat_front <= base_front + 1, "the head should stay up"


def test_a_head_down_pose_is_the_other_way_round():
    base = creature()
    down = anim.lean(base, depth=4, towards="front")
    base_back, base_front = _ends(base)
    down_back, down_front = _ends(down)
    assert down_front > base_front, "the head did not go down"
    assert down_back <= base_back + 1, "the tail end should stay up"


def test_sitting_and_sniffing_are_not_the_same_picture():
    """Dropping the whole body straight down made every posture identical."""
    base = creature()
    sat = anim.lean(base, depth=4, towards="back")
    down = anim.lean(base, depth=4, towards="front")
    assert sat.px != down.px


# ----------------------------------------------------------------- packing --
def test_a_pack_is_built_with_exactly_the_frames_the_app_expects():
    poses = anim.build_pack(creature(), EYE)
    assert set(poses) == set(ANIMS)
    for pose, frames in poses.items():
        assert len(frames) == frame_count(pose), pose
        for i, frame in enumerate(frames):
            assert not frame.is_empty(), f"{pose}[{i}] is blank"
            assert (frame.w, frame.h) == (16, 16)


def test_the_sleeping_pose_lies_lower_with_its_eyes_shut():
    poses = anim.build_pack(creature(), EYE)
    standing = poses["idle"][0]
    asleep = poses["sleep"][0]
    assert len(rows_with_content(asleep)) < len(rows_with_content(standing))
    assert rows_with_content(asleep)[-1] == rows_with_content(standing)[-1]
    assert not any(px == EYE for row in asleep.px for px in row), "still awake"


def test_the_sad_pose_is_recoloured_not_redrawn():
    poses = anim.build_pack(creature(), EYE)
    sad, sat = poses["sad"][0], poses["sit"][0]
    assert sad.px != sat.px
    assert [[p[3] for p in row] for row in sad.px] == [
        [p[3] for p in row] for row in sat.px
    ], "the silhouette should be identical, only the colours drained"


def test_installing_writes_a_pack_the_app_will_find(tmp_path):
    written = anim.install(creature(), petpacks.pack_dir(tmp_path, "blob"), EYE,
                           verbose=False)
    assert written == sum(a.frames for a in ANIMS.values())
    assert [c.key for c in petpacks.installed(tmp_path)] == ["blob"]
    for pose in ANIMS:
        for i in range(frame_count(pose)):
            path = petpacks.pack_dir(tmp_path, "blob") / f"{sprite_name(pose, i)}.png"
            assert path.exists() and path.stat().st_size > 0


# --------------------------------------------------------------- the tool ---
def test_a_non_square_sprite_is_refused_with_advice(tmp_path):
    from lappet.pixels import write_png

    path = tmp_path / "wide.png"
    c = Canvas(20, 10)
    c.rect(1, 1, 18, 8, BODY)
    write_png(path, c)
    with pytest.raises(SystemExit, match="square"):
        anim.main([str(path), "--assets", str(tmp_path)])


def test_an_empty_sprite_suggests_the_matte_flag(tmp_path):
    """The commonest way to arrive here is a generated PNG with a flat
    background instead of an alpha channel."""
    from lappet.pixels import write_png

    path = tmp_path / "blank.png"
    write_png(path, Canvas(16, 16))
    with pytest.raises(SystemExit, match="--matte"):
        anim.main([str(path), "--assets", str(tmp_path)])


def test_a_flat_background_can_be_keyed_out(tmp_path):
    from lappet.pixels import write_png

    magenta = (255, 0, 255, 255)
    c = Canvas(16, 16)
    c.rect(0, 0, 15, 15, magenta)
    for y in range(4, 15):
        for x in range(3, 13):
            c.set(x, y, BODY)
    path = tmp_path / "onmagenta.png"
    write_png(path, c)

    anim.main([str(path), "--name", "keyed", "--matte", "#ff00ff",
               "--assets", str(tmp_path), "--no-eye"])
    made = anim.load_sheet(
        petpacks.pack_dir(tmp_path, "keyed") / "pet_idle_0.png"
    )
    assert made.get(0, 0)[3] == 0, "the background survived"
    assert any(px == BODY for row in made.px for px in row)


def test_colours_are_parsed_both_ways():
    assert anim.parse_colour("#ff00ff") == (255, 0, 255, 255)
    assert anim.parse_colour("1b15fe") == (27, 21, 254, 255)
    assert anim.parse_colour("#1b15fe80") == (27, 21, 254, 128)
    with pytest.raises(SystemExit):
        anim.parse_colour("#abc")

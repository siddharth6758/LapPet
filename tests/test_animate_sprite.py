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


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_the_eye_guess_agrees_with_the_hand_written_packs(pack_name):
    """Ground truth: the sheet-imported packs declare their eye colour."""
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


def severed_rows(c: Canvas) -> list[int]:
    """Rows with nothing on them that have drawing both above and below."""
    rows = rows_with_content(c)
    return [] if not rows else [
        y for y in range(rows[0], rows[-1] + 1) if y not in rows
    ]


def test_breathing_does_not_snap_the_pet_in_half_at_the_hip():
    """Lifting the torso a pixel while the legs stayed planted left the row
    they came off empty, so a pet standing at rest was drawn severed at the
    waist. The legs have to stretch up to follow the body."""
    for i, frame in enumerate(anim.breathe(creature(), 4)):
        assert not severed_rows(frame), (
            f"idle[{i}] is cut through at row {severed_rows(frame)}"
        )


def test_no_pose_in_a_whole_pack_is_drawn_severed():
    """The gap spread: bark rocks the body back the same way, and roll and spin
    are built out of the idle frames."""
    for pose, frames in anim.build_pack(creature(), EYE).items():
        for i, frame in enumerate(frames):
            assert not severed_rows(frame), (
                f"{pose}[{i}] is cut through at row {severed_rows(frame)}"
            )


def test_the_stretched_legs_stay_under_the_body_they_hang_from():
    """Filling the gap with the leg row must not smear it across the frame."""
    base = creature()
    top = anim.leg_top(base)
    lifted = anim.lift_body(base, top, 0, -1)
    hip = [x for x in range(lifted.w) if lifted.px[top - 1][x][3]]
    legs = [x for x in range(base.w) if base.px[top][x][3]]
    assert hip == legs, "the filled row is not the legs carried up"


def test_dropping_the_body_is_left_alone():
    """Only a lift can open a gap - moving down overlaps the legs already."""
    base = creature()
    top = anim.leg_top(base)
    assert anim.lift_body(base, top, 0, 1).px == anim.shift(
        base, 0, 1, rows=range(0, top)
    ).px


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


# ------------------------------------- awkward drawings the renders threw up --
def padded_creature() -> Canvas:
    """A creature that does not reach the bottom of its frame.

    Which is what pixelate.square_up produces: the feet land on the ground line
    at 92%, leaving empty rows below.
    """
    c = Canvas(20, 20)
    src = creature()
    for y in range(src.h):
        for x in range(src.w):
            if src.px[y][x][3]:
                c.set(x + 2, y + 1, src.px[y][x])
    return c


def test_the_leg_count_is_measured_from_the_drawing_not_the_frame():
    """Counting empty rows below the feet as leg made a sleeping pet a sliver:
    tucking ate three rows of body along with the legs."""
    padded = padded_creature()
    rows = rows_with_content(padded)
    assert rows[-1] < padded.h - 1, "this fixture is meant to have room below"

    asleep = anim.build_pack(padded, None)["sleep"][0]
    standing = len(rows)
    lying = len(rows_with_content(asleep))
    assert lying < standing, "it did not lie down"
    assert lying > standing * 0.55, (
        f"tucked far too much: {standing} rows became {lying}"
    )


def test_one_foot_reaching_lower_does_not_hide_the_legs():
    """A real render had a single leg one pixel longer than the rest, so the
    bottom row was one unbroken run and no legs were found at all."""
    c = creature()
    c.set(3, 15, BODY)          # the front-left foot, a pixel lower
    assert len(anim.leg_columns(c, anim.leg_top(c))) == 4


def test_a_dangling_tail_is_not_mistaken_for_half_the_animal():
    """A tail hanging clear of the body splits every row from the middle down,
    with no unbroken row between it and the legs to stop the search. Without a
    cap the whole back half is read as leg and the animal flexes in two."""
    c = creature()
    for y in range(5, 15):
        c.set(0, y, BODY)       # a tail, detached, all the way to the floor
    rows = rows_with_content(c)
    top = anim.leg_top(c)
    midpoint = rows[0] + (rows[-1] - rows[0]) / 2
    assert top > midpoint, (
        f"the leg band starts at row {top}, above the midpoint {midpoint:.0f}"
    )


def test_the_cap_does_not_spoil_an_ordinary_animal():
    """It must only bite when the band is implausible, not shorten real legs."""
    assert anim.leg_top(creature()) == 11


def test_only_the_eye_is_shut_when_the_colour_is_used_elsewhere_too():
    """The same colour is usually the nose and the outline as well.

    close_eyes used to fill the bounding box of every matching pixel, so a
    colour that also appeared down the flank spanned the whole sprite and
    closing it blanked the animal into a bar - which is what the first
    generated packs actually looked like. Only one mark is shut now.
    """
    c = creature()
    for y in (5, 8):
        c.set(4, y, EYE)                    # the same colour, far from the head
    closed = imp.close_eyes(c, EYE)
    left = [(x, y) for y in range(c.h) for x in range(c.w) if closed.px[y][x] == EYE]
    assert len(left) == 2, f"closing one mark took the other two with it: {left}"


def test_a_colour_only_ever_on_the_outline_is_not_an_eye():
    """An outline is darker than everything it touches too, and is not a face."""
    c = creature()
    edge = (200, 30, 30, 255)
    for y in range(4, 11):
        c.set(2, y, edge)                   # down the left-hand silhouette
    assert not anim.eye_is_plausible(c, edge)
    assert imp.close_eyes(c, edge).px == c.px


def test_a_marking_too_big_to_be_an_eye_is_left_alone():
    """A lid is ruled right across whatever gets closed, so a saddle-sized
    patch has to be refused: closing one drew a stripe along the shiba's back."""
    c = creature()
    c.rect(6, 5, 11, 9, EYE)
    assert not anim.eye_is_plausible(c, EYE)


def test_a_real_eye_still_passes_both_checks():
    c = creature()
    assert anim.eye_is_plausible(c, EYE)
    assert anim.guess_eye(c) == EYE


def test_a_doubtful_eye_leaves_the_sleeping_pose_untouched():
    """Better a pet that sleeps with its eyes open than one painted over.

    Compared against building with no eye at all: if the guard is working the
    two are identical, because closing was refused rather than done badly.
    """
    c = creature()
    c.rect(6, 5, 11, 9, EYE)                # far too big to be an eye
    doubtful = anim.build_pack(c, EYE)["sleep"][0]
    untouched = anim.build_pack(c, None)["sleep"][0]
    assert doubtful.px == untouched.px, "a doubtful eye was painted shut anyway"


def test_a_believable_eye_is_still_closed():
    """The guard must not refuse every eye, or nothing ever sleeps properly."""
    c = creature()
    closed = anim.build_pack(c, EYE)["sleep"][0]
    open_ = anim.build_pack(c, None)["sleep"][0]
    assert closed.px != open_.px
    assert not any(px == EYE for row in closed.px for px in row)


def test_the_eye_is_found_when_its_colour_is_used_all_over_the_body():
    """The husky's eye is one pixel of a grey that also shades its flank.
    Looking for a rare colour found a stray highlight instead, and the dog
    slept with its eyes wide open."""
    c = creature()
    shade = (60, 45, 30, 255)               # darker than the body, used widely
    for y in range(5, 10):
        c.set(3, y, shade)
        c.set(5, y, shade)
    c.set(12, 6, shade)                     # ...and once, as the eye
    assert anim.guess_eye(c) == shade

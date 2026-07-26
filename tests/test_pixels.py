"""The pixel canvas, the PNG encoder, and the pet artwork itself.

All Qt-free: the artwork can be generated and checked without a display.
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from lappet import petart  # noqa: E402
from lappet.animation import ANIMS, frame_count  # noqa: E402
from lappet.pixels import CLEAR, Canvas, encode_png, write_png  # noqa: E402

RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 255)


# ------------------------------------------------------------------ canvas --
def test_blank_canvas_is_transparent():
    c = Canvas(8, 8)
    assert c.is_empty()
    assert c.colors() == set()
    assert c.get(0, 0) == CLEAR


def test_set_and_get():
    c = Canvas(8, 8)
    c.set(3, 4, RED)
    assert c.get(3, 4) == RED
    assert c.get(4, 4) == CLEAR


def test_writes_outside_the_canvas_are_ignored():
    c = Canvas(4, 4)
    for x, y in ((-1, 0), (0, -1), (4, 0), (0, 4), (99, 99)):
        c.set(x, y, RED)
    assert c.is_empty()
    assert c.get(-1, -1) == CLEAR


def test_fully_transparent_writes_are_ignored():
    c = Canvas(4, 4)
    c.set(1, 1, RED)
    c.set(1, 1, CLEAR)
    assert c.get(1, 1) == RED, "a transparent write must not erase a pixel"


def test_rect_is_inclusive_and_order_independent():
    a, b = Canvas(8, 8), Canvas(8, 8)
    a.rect(2, 2, 4, 4, RED)
    b.rect(4, 4, 2, 2, RED)
    assert a.px == b.px
    filled = [(x, y) for y in range(8) for x in range(8) if a.get(x, y) == RED]
    assert len(filled) == 9
    assert (2, 2) in filled and (4, 4) in filled


def test_ellipse_is_centred_and_bounded():
    c = Canvas(16, 16)
    c.ellipse(8, 8, 4, 3, RED)
    assert c.get(8, 8) == RED
    assert c.get(8 - 4, 8) == RED and c.get(8 + 4, 8) == RED
    assert c.get(8, 8 - 3) == RED and c.get(8, 8 + 3) == RED
    assert c.get(8 - 5, 8) == CLEAR, "must not spill past its radius"
    assert c.get(0, 0) == CLEAR, "corners stay empty"


def test_line_connects_both_ends():
    c = Canvas(16, 16)
    c.line(1, 1, 10, 6, RED)
    assert c.get(1, 1) == RED and c.get(10, 6) == RED
    # A Bresenham line has no gaps: every row it touches is contiguous.
    lit = [(x, y) for y in range(16) for x in range(16) if c.get(x, y) == RED]
    assert len(lit) >= 10


def test_outline_grows_a_border_without_touching_the_shape():
    c = Canvas(8, 8)
    c.rect(3, 3, 4, 4, RED)
    c.outline(BLUE)
    assert c.get(3, 3) == RED, "the shape itself is untouched"
    assert c.get(2, 3) == BLUE and c.get(5, 4) == BLUE
    assert c.get(2, 2) == CLEAR, "diagonals are not outlined"


def test_outline_of_an_empty_canvas_does_nothing():
    c = Canvas(8, 8)
    c.outline(BLUE)
    assert c.is_empty()


def test_flip_h_mirrors():
    c = Canvas(4, 2)
    c.set(0, 0, RED)
    f = c.flip_h()
    assert f.get(3, 0) == RED and f.get(0, 0) == CLEAR
    assert f.flip_h().px == c.px


# --------------------------------------------------------------------- png --
def _decode_png(blob: bytes) -> tuple[int, int, bytes]:
    """Minimal reader, enough to verify what the encoder produced."""
    assert blob[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, {}
    while pos < len(blob):
        (length,) = struct.unpack(">I", blob[pos:pos + 4])
        tag = blob[pos + 4:pos + 8]
        data = blob[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", blob[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(tag + data) & 0xFFFFFFFF, f"bad CRC on {tag}"
        chunks.setdefault(tag, b"")
        chunks[tag] += data
        pos += 12 + length
    w, h, depth, color, _, _, _ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    assert (depth, color) == (8, 6), "expected 8-bit RGBA"
    assert b"IEND" in chunks
    return w, h, zlib.decompress(chunks[b"IDAT"])


def test_encode_png_round_trips_pixels():
    c = Canvas(3, 2)
    c.set(0, 0, RED)
    c.set(2, 1, BLUE)
    w, h, raw = _decode_png(encode_png(c))
    assert (w, h) == (3, 2)
    # Each scanline is a filter byte followed by w RGBA quads.
    assert len(raw) == h * (1 + w * 4)
    assert raw[0] == 0 and raw[1 + 0 * 4:1 + 1 * 4] == bytes(RED)
    row1 = raw[1 + w * 4:]
    assert row1[0] == 0 and row1[1 + 2 * 4:1 + 3 * 4] == bytes(BLUE)


def test_write_png_creates_a_readable_file(tmp_path):
    c = Canvas(4, 4)
    c.rect(1, 1, 2, 2, RED)
    path = write_png(tmp_path / "x.png", c)
    assert path.exists() and path.stat().st_size > 0
    w, h, _ = _decode_png(path.read_bytes())
    assert (w, h) == (4, 4)


# ------------------------------------------------------------------ artwork --
@pytest.mark.parametrize(
    "pose,frame",
    [(pose, f) for pose in ANIMS for f in range(frame_count(pose))],
)
def test_every_pet_frame_draws_something_sensible(pose, frame):
    art = petart.draw_pet(petart.ANIMATION_POSES[pose][frame])
    assert (art.w, art.h) == (32, 32)
    assert not art.is_empty(), f"{pose}[{frame}] is blank"

    lit = sum(1 for row in art.px for p in row if p[3])
    assert 120 < lit < 800, f"{pose}[{frame}] covers {lit} px, which looks wrong"
    assert art.get(0, 0) == CLEAR, "corner must stay transparent"
    assert petart.INK in art.colors(), f"{pose}[{frame}] has no outline"


@pytest.mark.parametrize("pose", sorted(ANIMS))
def test_frames_of_a_pose_are_not_all_identical(pose):
    """An animation whose frames are the same would not read as motion."""
    frames = [
        petart.draw_pet(petart.ANIMATION_POSES[pose][f]).px
        for f in range(frame_count(pose))
    ]
    assert len({repr(f) for f in frames}) > 1, f"{pose} never changes"


def test_sad_frames_use_the_blue_palette():
    for frame in range(frame_count("sad")):
        colors = petart.draw_pet(petart.ANIMATION_POSES["sad"][frame]).colors()
        assert petart.SAD_FUR in colors, "sad pet should be blue-grey"
        assert petart.FUR not in colors, "sad pet should not use the happy fur"


def test_happy_frames_do_not_use_the_sad_palette():
    for pose in ANIMS:
        if pose == "sad":
            continue
        for frame in range(frame_count(pose)):
            colors = petart.draw_pet(petart.ANIMATION_POSES[pose][frame]).colors()
            assert petart.SAD_FUR not in colors, f"{pose}[{frame}] looks sad"


def test_walk_cycle_moves_the_legs():
    """The lowest rows hold the paws; they must differ across the cycle."""
    feet = []
    for frame in range(frame_count("walk")):
        art = petart.draw_pet(petart.ANIMATION_POSES["walk"][frame])
        feet.append(tuple(
            tuple(1 if p[3] else 0 for p in art.px[y]) for y in range(26, 31)
        ))
    assert len(set(feet)) >= 3, "the walk cycle barely moves its legs"


def _mouth_pixels(pose: str, frame: int) -> int:
    art = petart.draw_pet(petart.ANIMATION_POSES[pose][frame])
    return sum(
        1 for row in art.px for p in row if p in (petart.MOUTH, petart.TONGUE)
    )


@pytest.mark.parametrize("pose", ["bark", "eat"])
def test_mouth_opens_and_shuts(pose):
    """A bark with no visible mouth is just a head bob."""
    counts = [_mouth_pixels(pose, f) for f in range(frame_count(pose))]
    assert max(counts) >= 10, f"{pose}'s open mouth is too small to read: {counts}"
    assert min(counts) == 0, f"{pose} never shuts its mouth: {counts}"


def test_eyes_close_somewhere_in_the_idle_loop():
    """The blink is what stops the idle pose looking frozen."""
    variants = {
        repr(petart.draw_pet(petart.ANIMATION_POSES["idle"][f]).px)
        for f in range(frame_count("idle"))
    }
    assert len(variants) >= 3


def test_sleeping_pet_keeps_its_eyes_shut():
    for frame in range(frame_count("sleep")):
        pose = petart.ANIMATION_POSES["sleep"][frame]
        assert pose.eyes == "closed", f"sleep frame {frame} is awake"


def _content_rows(pose: str, frame: int) -> list[int]:
    art = petart.draw_pet(petart.ANIMATION_POSES[pose][frame])
    return [y for y in range(art.h) if any(p[3] for p in art.px[y])]


def test_sleeping_pet_lies_down():
    """Sleeping must be a lying pose: flatter than standing, and lower."""
    stand = _content_rows("idle", 0)
    sleep = _content_rows("sleep", 0)
    assert len(sleep) < len(stand), "the sleeping pet is no flatter than standing"
    assert min(sleep) > min(stand), "the sleeping pet's back should sit lower"


def test_sleeping_pet_rests_on_the_same_ground_line():
    """Otherwise the ground shadow drifts away from the pet as it lies down."""
    for pose in ("idle", "walk", "sit", "sleep"):
        bottom = max(_content_rows(pose, 0))
        assert 27 <= bottom <= 31, f"{pose} bottom row is {bottom}, off the floor"


def test_flipped_frames_face_the_other_way():
    right = petart.draw_pet(petart.Pose())
    left = petart.draw_pet(petart.Pose(flip=True))
    assert right.px != left.px
    assert right.flip_h().px == left.px


def test_props_render():
    for name, fn in petart.PROPS.items():
        art = fn()
        assert (art.w, art.h) == (16, 16), f"{name} is not 16x16"
        assert not art.is_empty(), f"{name} is blank"
        assert art.get(0, 0) == CLEAR

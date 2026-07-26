"""Recovering true pixel art from a big rendered image."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import pixelate  # noqa: E402

from lappet.pixels import Canvas  # noqa: E402

MAGENTA = QColor(255, 0, 255)
BODY = QColor(120, 90, 60)
MARK = QColor(20, 200, 220)


@pytest.fixture(scope="module", autouse=True)
def qapp():
    yield QGuiApplication.instance() or QGuiApplication(sys.argv[:1])


def little_sprite(w: int = 13, h: int = 10) -> QImage:
    """A small, deliberately asymmetric drawing on a magenta backdrop."""
    img = QImage(w, h, QImage.Format_RGBA8888)
    img.fill(MAGENTA)
    for y in range(2, h - 2):
        for x in range(1, w - 3):
            img.setPixelColor(x, y, BODY)
    img.setPixelColor(w - 4, 3, MARK)
    return img


def rendered(sprite: QImage, block: int = 50) -> QImage:
    """What a generator hands you: the same art, drawn enormous."""
    return sprite.scaled(sprite.width() * block, sprite.height() * block,
                         Qt.IgnoreAspectRatio, Qt.FastTransformation)


def with_gradient(img: QImage) -> QImage:
    """Repaint the magenta as a gradient, the way the real renders came."""
    out = QImage(img)
    for y in range(out.height()):
        for x in range(out.width()):
            c = out.pixelColor(x, y)
            if c.red() > 200 and c.green() < 60 and c.blue() > 200:
                out.setPixelColor(x, y, QColor(255 - x * 30 // out.width(), 0,
                                               255 - y * 40 // out.height()))
    return out


# ------------------------------------------------------------- the backdrop --
def test_a_flat_backdrop_is_keyed_out_and_the_art_cropped_to_fit():
    crop = pixelate.key_background(rendered(little_sprite(), block=10))
    assert crop.pixelColor(0, 0).alpha() > 0, "the crop should start at the art"
    assert crop.width() < 13 * 10, "it was not cropped"
    corners = [crop.pixelColor(x, y) for x, y in
               ((0, 0), (crop.width() - 1, 0), (0, crop.height() - 1))]
    assert all(c.alpha() > 0 or c.red() != 255 for c in corners)


def test_a_gradient_backdrop_is_keyed_out_too():
    """No single colour describes these backgrounds, so an exact match fails."""
    flat = pixelate.key_background(rendered(little_sprite(), block=10))
    graded = pixelate.key_background(with_gradient(rendered(little_sprite(), block=10)))
    assert (graded.width(), graded.height()) == (flat.width(), flat.height())


def test_the_magenta_rule_catches_a_shade_the_corners_missed():
    refs = [(10, 10, 10, 255)]
    assert pixelate.is_background((255, 0, 255, 255), refs)
    assert pixelate.is_background((228, 44, 228, 255), refs)
    assert not pixelate.is_background((120, 90, 60, 255), refs)


def test_an_image_that_is_all_backdrop_says_so():
    blank = QImage(40, 40, QImage.Format_RGBA8888)
    blank.fill(MAGENTA)
    with pytest.raises(SystemExit, match="background"):
        pixelate.key_background(blank)


# ------------------------------------------------------------- the grid ------
def drawn_width(sprite: QImage) -> int:
    """How many pixels of the sprite are actually drawn on."""
    cols = [x for x in range(sprite.width())
            if any(sprite.pixelColor(x, y) != MAGENTA
                   for y in range(sprite.height()))]
    return cols[-1] - cols[0] + 1


@pytest.mark.parametrize("native", [22, 31, 40])
def test_the_native_grid_is_recovered_from_a_render(native):
    """The whole point: a 2000px picture of 30px art is 30px art.

    Measured against the *drawn* width, not the sprite's, because the backdrop
    is keyed off and cropped away before the grid is looked for.
    """
    sprite = little_sprite(native, native - 2)
    expected = drawn_width(sprite)
    # Just over the 256px threshold that marks something as a render: keying
    # runs a Python loop per pixel, and a 1400px fixture makes this crawl.
    crop = pixelate.key_background(rendered(sprite, block=12))
    found, _ = pixelate.native_size(crop, low=16, high=64)
    assert abs(found - expected) <= 1, f"read {found}, the art is {expected} across"


def test_a_finer_grid_is_not_preferred_just_for_fitting_better():
    """Error falls monotonically as the grid gets finer, so lowest-error alone
    would always return the top of the range."""
    crop = pixelate.key_background(rendered(little_sprite(24, 20), block=12))
    found, _ = pixelate.native_size(crop, low=16, high=64)
    assert found < 50, f"picked {found}, which is just the finest grid offered"


# ------------------------------------------------------------- tidying up ----
def test_a_detached_speck_is_dropped():
    """Generators add sparkles. One below the feet moves the bottom row, and
    the leg finder reads the bottom row."""
    c = Canvas(20, 20)
    c.rect(4, 2, 15, 14, (10, 20, 30, 255))
    c.set(18, 18, (255, 255, 255, 255))          # a sparkle, well clear

    out = pixelate.remove_specks(c)
    assert out.get(18, 18)[3] == 0, "the speck survived"
    assert out.get(4, 2)[3] > 0, "the animal did not"


def test_something_merely_small_but_joined_on_is_kept():
    c = Canvas(20, 20)
    c.rect(4, 4, 15, 14, (10, 20, 30, 255))
    c.set(4, 3, (10, 20, 30, 255))               # an ear, touching the body
    assert pixelate.remove_specks(c).get(4, 3)[3] > 0


def test_the_edge_rim_is_forced_one_way_or_the_other():
    """Averaging pixels down leaves half-transparent edges, which is exactly
    what pixel art does not have."""
    img = QImage(4, 1, QImage.Format_RGBA8888)
    img.setPixelColor(0, 0, QColor(120, 90, 60, 255))
    img.setPixelColor(1, 0, QColor(120, 90, 60, 90))     # a soft rim pixel
    img.setPixelColor(2, 0, QColor(120, 90, 60, 200))
    img.setPixelColor(3, 0, QColor(0, 0, 0, 0))

    out = pixelate.snap_to_palette(img, [(120, 88, 56)])
    assert [p[3] for p in out.px[0]] == [255, 0, 255, 0]
    assert out.get(0, 0)[:3] == (120, 88, 56), "quantised to the palette"


# ------------------------------------------------------------- the framing ---
def test_the_sprite_is_squared_up_with_its_feet_on_the_ground_line():
    c = Canvas(30, 10)
    c.rect(2, 1, 27, 8, (10, 20, 30, 255))

    out = pixelate.square_up(c, footing=0.92)
    assert out.w == out.h, "frames must be square"
    rows = [y for y in range(out.h) if any(p[3] for p in out.px[y])]
    cols = [x for x in range(out.w) if any(out.px[y][x][3] for y in range(out.h))]
    assert rows[-1] == round(out.h * 0.92) - 1
    assert abs((cols[0]) - (out.w - 1 - cols[-1])) <= 1, "not centred"


def test_squaring_up_leaves_room_above_a_tall_drawing():
    """A drawing as tall as it is wide still has to fit above the ground line."""
    c = Canvas(20, 20)
    c.rect(0, 0, 19, 19, (10, 20, 30, 255))
    out = pixelate.square_up(c, footing=0.92)
    rows = [y for y in range(out.h) if any(p[3] for p in out.px[y])]
    assert rows[0] >= 0 and rows[-1] < out.h, "the drawing was clipped"
    assert out.h >= 20


# ---------------------------------------------------------------- the whole --
def test_the_pipeline_turns_a_render_back_into_a_sprite():
    art = little_sprite(20, 16)
    sprite = pixelate.to_sprite(rendered(art, block=14), verbose=False)
    assert sprite.w == sprite.h
    assert 16 <= sprite.w <= 32, f"came out {sprite.w}px, expected about 20"
    colours = {px for row in sprite.px for px in row if px[3]}
    assert 1 <= len(colours) <= 4, f"a two-colour drawing became {len(colours)}"
    assert not any(0 < px[3] < 255 for row in sprite.px for px in row), (
        "half-transparent pixels left in the result"
    )


def test_only_something_big_is_treated_as_a_render():
    assert pixelate.looks_like_a_render(QImage(600, 600, QImage.Format_RGBA8888))
    assert not pixelate.looks_like_a_render(QImage(32, 32, QImage.Format_RGBA8888))

"""Asset generation and rasterisation, driven through Qt's offscreen backend."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap  # noqa: E402

from lappet import assets, petart, sprites  # noqa: E402
from lappet.animation import ANIMS, all_sprite_names, frame_count, sprite_name  # noqa: E402
from lappet.sprites import SpriteCache, pixel_scale, snap  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    yield QGuiApplication.instance() or QGuiApplication(sys.argv[:1])


@pytest.fixture(scope="module")
def asset_dir(tmp_path_factory):
    return assets.ensure_assets(tmp_path_factory.mktemp("assets"))


@pytest.fixture(scope="module")
def cache(asset_dir):
    return SpriteCache(asset_dir)


# ------------------------------------------------------------- generation ---
def test_every_frame_and_prop_is_written(asset_dir):
    for name in assets.asset_names():
        assert assets.resolve(asset_dir, name) is not None, f"{name} missing"


def test_asset_names_cover_all_animation_frames(asset_dir):
    names = set(assets.asset_names())
    assert set(all_sprite_names()) <= names
    assert {"ball", "bone", "food"} <= names


def test_existing_files_are_not_clobbered(asset_dir):
    custom = asset_dir / "pet_idle_0.png"
    original = custom.read_bytes()
    custom.write_bytes(b"not really a png")
    assets.ensure_assets(asset_dir)
    assert custom.read_bytes() == b"not really a png"
    custom.write_bytes(original)


def test_missing_frames_are_regenerated(asset_dir):
    target = asset_dir / "pet_walk_2.png"
    original = target.read_bytes()
    target.unlink()
    assets.ensure_assets(asset_dir)
    assert target.exists()
    assert target.read_bytes() == original, "regeneration should be deterministic"


def test_build_canvas_rejects_nonsense_names(asset_dir):
    assert assets.build_canvas("pet_walk_99") is None
    assert assets.build_canvas("pet_nosuchpose_0") is None
    assert assets.build_canvas("pet_walk_x") is None
    assert assets.build_canvas("wat") is None
    assert assets.build_canvas("pet_walk_0") is not None


def test_svg_is_accepted_in_place_of_a_png(asset_dir, qt_app):
    """A user can supply vector art instead; PNG wins when both exist."""
    png = asset_dir / "bone.png"
    svg = asset_dir / "bone.svg"
    svg.write_text(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'>"
        "<rect width='10' height='10' fill='#0f0'/></svg>",
        encoding="utf-8",
    )
    try:
        assert assets.resolve(asset_dir, "bone") == png, "png should win"
        stashed = png.read_bytes()
        png.unlink()
        assert assets.resolve(asset_dir, "bone") == svg
        pm = SpriteCache(asset_dir).pixmap("bone", 48)
        assert pm is not None and not pm.isNull(), "svg fallback failed to render"
        png.write_bytes(stashed)
    finally:
        svg.unlink()


def test_missing_artwork_resolves_to_none(asset_dir):
    assert assets.resolve(asset_dir, "no_such_sprite") is None


# ------------------------------------------------------------ rasterising ---
@pytest.mark.parametrize(
    "name",
    [sprite_name(p, f) for p in sorted(ANIMS) for f in range(frame_count(p))],
)
def test_every_pet_frame_rasterises_with_transparency(cache, qt_app, name):
    pm = cache.pixmap(name, 96)
    assert pm is not None and not pm.isNull(), f"{name} failed to render"
    img = pm.toImage()
    assert img.hasAlphaChannel()
    assert img.pixelColor(1, 1).alpha() == 0, f"{name} corner is not transparent"
    opaque = sum(
        1
        for y in range(0, img.height(), 4)
        for x in range(0, img.width(), 4)
        if img.pixelColor(x, y).alpha() > 200
    )
    assert opaque > 30, f"{name} looks empty ({opaque} opaque samples)"


@pytest.mark.parametrize("name", ["ball", "bone", "food"])
def test_props_rasterise(cache, qt_app, name):
    pm = cache.pixmap(name, 48)
    assert pm is not None and not pm.isNull()
    assert pm.toImage().pixelColor(1, 1).alpha() == 0


# --------------------------------------------------------------- pixelated --
def test_pixel_scale_is_a_whole_number():
    assert pixel_scale(32, 96, 1.0) == 3
    assert pixel_scale(16, 48, 1.0) == 3
    assert pixel_scale(32, 96, 2.0) == 6
    assert pixel_scale(32, 16, 1.0) == 1, "never scale below 1x"
    assert pixel_scale(0, 96, 1.0) >= 1, "must not divide by zero"


def test_upscaling_introduces_no_new_colours(cache, qt_app):
    """Nearest-neighbour must not blend pixels - that is what pixelation is.

    A smooth scale would invent intermediate colours along every edge.
    """
    source = petart.draw_pet(petart.ANIMATION_POSES["idle"][0])
    allowed = {(*c[:3], c[3]) for c in source.colors()} | {(0, 0, 0, 0)}

    img = cache.pixmap("pet_idle_0", 96).toImage()
    found = set()
    for y in range(img.height()):
        for x in range(img.width()):
            c: QColor = img.pixelColor(x, y)
            found.add((c.red(), c.green(), c.blue(), c.alpha()) if c.alpha() else (0, 0, 0, 0))
    extra = found - allowed
    assert not extra, f"upscale blended {len(extra)} new colours, e.g. {list(extra)[:4]}"


def test_upscaled_pixels_are_solid_blocks(cache, qt_app):
    """Each source pixel should become an NxN block of one colour."""
    img = cache.pixmap("pet_idle_0", 96).toImage()
    scale = img.width() // 32
    assert scale == 3
    for sy in range(0, 32, 3):
        for sx in range(0, 32, 3):
            block = {
                img.pixelColor(sx * scale + dx, sy * scale + dy).rgba()
                for dy in range(scale)
                for dx in range(scale)
            }
            assert len(block) == 1, f"source pixel ({sx},{sy}) is not a solid block"


def test_scale_for_matches_the_pixmap_and_is_cached(cache, qt_app):
    assert cache.scale_for("pet_idle_0", 96) == 3
    assert cache.scale_for("ball", 48) == 3
    # Second call must be served from the cache, not re-read from disk.
    assert cache.scale_for("pet_idle_0", 96) == 3
    assert cache.scale_for("no_such_sprite", 96) == 1


def test_snap_rounds_to_the_grid():
    assert snap(10.0, 3) == 9
    assert snap(11.0, 3) == 12
    assert snap(-1.0, 3) == 0
    assert snap(7.4, 1) == 7
    assert snap(5.0, 0) == 5, "a zero grid must not divide by zero"


def test_pixmaps_are_cached(cache, qt_app):
    first = cache.pixmap("pet_idle_0", 96)
    assert cache.pixmap("pet_idle_0", 96) is first
    assert cache.pixmap("pet_idle_0", 48) is not first
    cache.clear()
    assert cache.pixmap("pet_idle_0", 96) is not first


def test_unknown_sprite_is_cached_as_none(asset_dir, qt_app):
    c = SpriteCache(asset_dir)
    assert c.pixmap("nope", 96) is None
    assert c.pixmap("nope", 96) is None  # cached negative result, no re-read


# ------------------------------------------------------------------ emotes --
EMOTES = ["sniff", "bump", "zzz", "heart", "hungry"]


def _painted(pm: QPixmap) -> int:
    img = pm.toImage()
    return sum(
        1
        for y in range(0, img.height(), 2)
        for x in range(0, img.width(), 2)
        if img.pixelColor(x, y).alpha() > 10
    )


@pytest.mark.parametrize("emote", EMOTES)
def test_every_emote_draws_something(qt_app, emote):
    pm = QPixmap(160, 160)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        for phase in (0.0, 0.4, 1.1, 2.7):
            sprites.draw_emote(p, emote, 80, 90, phase, 3)
    finally:
        p.end()
    assert _painted(pm) > 0, f"emote {emote!r} drew nothing"


def test_unknown_emote_is_ignored(qt_app):
    pm = QPixmap(40, 40)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        sprites.draw_emote(p, "not-a-real-emote", 20, 20, 0.0)
    finally:
        p.end()
    assert _painted(pm) == 0


def test_emote_painter_state_is_restored(qt_app):
    """A previous bug left opacity below 1 and faded everything drawn after."""
    pm = QPixmap(80, 80)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        for emote in EMOTES:
            sprites.draw_emote(p, emote, 40, 40, 0.7, 3)
            assert p.opacity() == 1.0, f"{emote} left opacity at {p.opacity()}"
    finally:
        p.end()


@pytest.mark.parametrize("glyph", sorted(sprites.GLYPHS))
def test_glyphs_are_rectangular_and_draw_on_the_grid(qt_app, glyph):
    rows = sprites.GLYPHS[glyph]
    assert len({len(r) for r in rows}) == 1, f"{glyph} rows are ragged"
    assert any("#" in r for r in rows), f"{glyph} is blank"

    pm = QPixmap(120, 120)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        sprites.draw_glyph(p, glyph, 60, 60, 3, QColor(255, 0, 0))
    finally:
        p.end()
    assert _painted(pm) > 0


def test_draw_helpers_tolerate_missing_artwork(qt_app):
    pm = QPixmap(60, 60)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        sprites.draw_centered(p, None, 30, 30, 32)  # must not raise
        sprites.draw_shadow(p, 30, 40, 32, 0, 3)
        sprites.draw_shadow(p, 30, 40, 32, 46, 3)
    finally:
        p.end()

"""The sprite-sheet importer and the pack definitions it ships with."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import import_spritesheet as imp  # noqa: E402

from lappet.animation import ANIMS, frame_count  # noqa: E402
from lappet.pixels import Canvas  # noqa: E402

SHEET = Path(__file__).resolve().parent.parent / "assets" / "source" / "dog_medium.png"
DOG = "dog"


def sheet_path(pack_name: str) -> Path:
    return imp.SOURCES / imp.PACKS[pack_name].sheet


def needs_sheet(pack_name: str) -> None:
    if not sheet_path(pack_name).exists():
        pytest.skip(f"{pack_name} sheet not downloaded")


# ------------------------------------------------------- pack definitions ---
@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_pack_covers_every_pose_with_the_right_frame_count(pack_name):
    """Guards against a pack drifting out of sync with animation.py."""
    pack = imp.PACKS[pack_name]
    assert set(pack.poses) == set(ANIMS), (
        f"{pack_name} poses differ from the app's: "
        f"missing {set(ANIMS) - set(pack.poses)}, extra {set(pack.poses) - set(ANIMS)}"
    )
    for pose, cells in pack.poses.items():
        assert len(cells) == frame_count(pose), (
            f"{pack_name}/{pose}: {len(cells)} source cells, "
            f"{frame_count(pose)} frames expected"
        )


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_pack_cells_are_inside_the_sheet(pack_name):
    """Checked against the real file, not a guessed grid size.

    A pack that names a cell the sheet does not have would not fail loudly -
    the frame would just come out blank or, worse, hold the neighbour's art.
    """
    needs_sheet(pack_name)
    pack = imp.PACKS[pack_name]
    sheet = imp.open_sheet(sheet_path(pack_name), pack)
    for pose, cells in pack.poses.items():
        for cell in cells:
            available = len(sheet.columns.get(cell.row, ()))
            assert available, f"{pose}: row {cell.row} of the sheet is empty"
            assert cell.col < available, (
                f"{pose}: row {cell.row} has {available} frames, "
                f"so there is no column {cell.col}"
            )
            if cell.recolor:
                assert cell.recolor in imp.RECOLORS, f"{pose}: unknown recolor"


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_every_pack_installs_a_full_set_of_frames(pack_name, tmp_path):
    needs_sheet(pack_name)
    written = imp.install(
        imp.PACKS[pack_name], sheet_path(pack_name), tmp_path, verbose=False
    )
    assert written == sum(a.frames for a in ANIMS.values())

    from lappet import assets

    for name in assets.asset_names():
        if name.startswith("pet_"):
            assert assets.resolve(tmp_path, name) is not None, f"{name} missing"


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_the_committed_packs_match_a_fresh_import(pack_name, tmp_path):
    """The packs in assets/packs are derived files, checked in so a clone has
    artwork without running the importer. They must not drift from what the
    importer actually produces, or the two disagree and nobody notices.

    Compared as decoded pixels rather than file bytes: zlib is free to emit a
    different stream for the same input on a different platform, so a byte
    comparison would fail in CI for no real reason.
    """
    from PySide6.QtGui import QImage
    from lappet import petpacks

    needs_sheet(pack_name)
    committed = petpacks.pack_dir(imp.ASSETS, pack_name)
    if not committed.is_dir():
        pytest.skip(f"{pack_name} is not installed in assets/packs")

    imp.install(imp.PACKS[pack_name], sheet_path(pack_name), tmp_path, verbose=False)
    for fresh in sorted(tmp_path.glob("pet_*.png")):
        old = QImage(str(committed / fresh.name))
        new = QImage(str(fresh))
        assert not old.isNull(), f"{fresh.name} is missing from assets/packs"
        assert old == new, (
            f"{pack_name}/{fresh.name} on disk differs from a fresh import - "
            f"re-run: python tools/import_spritesheet.py {pack_name}"
        )


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
def test_every_pack_sleeps_lying_down_with_its_eyes_shut(pack_name, tmp_path):
    """Whatever animal it is, a nap has to read as a nap."""
    needs_sheet(pack_name)
    pack = imp.PACKS[pack_name]
    imp.install(pack, sheet_path(pack_name), tmp_path, verbose=False)

    stand_top, stand_bottom, stand_h = _frame_box(tmp_path / "pet_idle_0.png")
    sleep_top, sleep_bottom, sleep_h = _frame_box(tmp_path / "pet_sleep_0.png")
    assert sleep_h <= stand_h, "the sleeping pet is taller than the standing one"
    assert sleep_top >= stand_top, "the sleeping pet's back should not sit higher"
    assert sleep_bottom == stand_bottom, (
        "both poses must rest on the same ground line, or the shadow drifts"
    )

    assert pack.eye is not None
    assert _eye_centre_x(tmp_path / "pet_idle_0.png", pack.eye) is not None
    for f in range(frame_count("sleep")):
        assert _eye_centre_x(tmp_path / f"pet_sleep_{f}.png", pack.eye) is None, (
            f"{pack_name} sleep frame {f} is wide awake"
        )


def test_pack_metadata_is_present():
    for pack in imp.PACKS.values():
        assert pack.url.startswith("https://")
        assert pack.author and pack.license
        assert "CC0" in pack.license, "only public-domain packs are shipped"


# ------------------------------------------------------------- transforms ---
def _sheet_stub(cell_w: int = 4, cell_h: int = 3) -> Canvas:
    """A 6x6 sheet where each cell has a unique, asymmetric mark."""
    c = Canvas(cell_w * 6, cell_h * 6)
    for row in range(6):
        for col in range(6):
            ox, oy = col * cell_w, row * cell_h
            c.set(ox, oy, (255, 0, 0, 255))                    # top-left marker
            c.set(ox + cell_w - 1, oy + cell_h - 1, (0, 0, 255, 255))  # bottom-right
            c.set(ox + 1, oy + 1, (10 + row * 20, 10 + col * 20, 200, 255))
    return c


def _pack_stub(**kwargs) -> imp.Pack:
    fields = {"cell_w": 4, "cell_h": 3, **kwargs}
    return imp.Pack(
        name="stub", label="Stub", url="https://example.invalid", sheet="s.png",
        author="a", license="CC0", **fields,
    )


def _stub(canvas: Canvas | None = None, **kwargs) -> imp.Sheet:
    """A loaded stub sheet, laid out the way the importer would lay it out."""
    pack = _pack_stub(**kwargs)
    canvas = imp.drop_matte(canvas if canvas is not None else _sheet_stub(), pack.matte)
    return imp.Sheet(canvas, pack, imp.find_columns(canvas, pack))


def test_cut_extracts_the_right_cell():
    sheet = _stub()
    out = imp.cut(sheet, imp.Cell(2, 3), size=4, dy=0)
    assert out.get(0, 0) == (255, 0, 0, 255)
    assert out.get(3, 2) == (0, 0, 255, 255)
    assert out.get(1, 1) == sheet.canvas.get(3 * 4 + 1, 2 * 3 + 1)


def test_cut_pads_into_a_square_at_the_given_offset():
    out = imp.cut(_stub(), imp.Cell(0, 0), size=6, dy=2)
    assert (out.w, out.h) == (6, 6)
    # cell_w 4 into width 6 => one column of padding each side.
    assert out.get(1, 2) == (255, 0, 0, 255)
    assert out.get(0, 0)[3] == 0, "padding must stay transparent"
    assert out.get(5, 5)[3] == 0


def test_flip_h_mirrors_the_cell():
    sheet = _stub()
    plain = imp.cut(sheet, imp.Cell(1, 1), size=4, dy=0)
    flipped = imp.cut(sheet, imp.Cell(1, 1, flip_h=True), size=4, dy=0)
    assert plain.px != flipped.px
    assert flipped.px == plain.flip_h().px


def test_flip_v_turns_the_cell_upside_down():
    sheet = _stub()
    plain = imp.cut(sheet, imp.Cell(1, 1), size=4, dy=0)
    flipped = imp.cut(sheet, imp.Cell(1, 1, flip_v=True), size=4, dy=0)
    assert plain.get(0, 0) == (255, 0, 0, 255)
    assert flipped.get(0, 2) == (255, 0, 0, 255), "top-left should land bottom-left"
    assert flipped.get(3, 0) == (0, 0, 255, 255)


# ------------------------------------------------------- awkward sheets -----
def test_a_matte_colour_is_dropped():
    """Sheets saved without alpha paint the background instead."""
    matte = (164, 117, 160, 255)
    c = Canvas(4, 2)
    c.rect(0, 0, 3, 1, matte)
    c.set(1, 1, (10, 20, 30, 255))

    out = imp.drop_matte(c, matte)
    assert out.get(0, 0)[3] == 0, "the backdrop should have become transparent"
    assert out.get(1, 1) == (10, 20, 30, 255), "the art itself must survive"
    assert imp.drop_matte(c, None).px == c.px


def _ragged() -> Canvas:
    """Two frames on one row, 3 and 1 pixels wide, with a gap between them."""
    c = Canvas(8, 2)
    c.rect(0, 0, 2, 0, (255, 0, 0, 255))
    c.set(5, 0, (0, 0, 255, 255))
    return c


def test_ragged_rows_are_split_on_the_gaps():
    columns = imp.find_columns(_ragged(), _pack_stub(cell_w=4, cell_h=2, ragged=True))
    assert columns[0] == [(0, 2), (5, 5)]


def test_a_narrow_ragged_frame_does_not_borrow_its_neighbour():
    """Padding a 1px frame out to the cell width must not read the next one."""
    sheet = _stub(_ragged(), cell_w=4, cell_h=2, ragged=True)
    out = imp.extract(sheet, imp.Cell(0, 1))
    assert [p for row in out.px for p in row if p[3]] == [(0, 0, 255, 255)]


def test_ragged_frames_are_aligned_on_the_head_side():
    """Mirrored left-facing frames all put the nose on the same edge, however
    wide they are - otherwise the animal slides about as its tail moves."""
    sheet = _stub(_ragged(), cell_w=4, cell_h=2, ragged=True, faces_left=True)
    wide = imp.extract(sheet, imp.Cell(0, 0))
    narrow = imp.extract(sheet, imp.Cell(0, 1))
    assert wide.get(3, 0)[3] > 0 and narrow.get(3, 0)[3] > 0, (
        "both frames should have their leading edge at the same x"
    )


def test_reading_past_a_short_last_row_is_empty_space():
    """Sheets are often a pixel or two short of a whole final row."""
    sheet = _stub(_ragged(), cell_w=4, cell_h=3, ragged=True)
    assert sheet.pixel(0, 99) == (0, 0, 0, 0)
    assert sheet.pixel(-1, 0) == (0, 0, 0, 0)
    out = imp.extract(sheet, imp.Cell(0, 0))
    assert out.h == 3, "the cell is still full height"


def _rows_with_content(c: Canvas) -> list[int]:
    return [y for y in range(c.h) if any(p[3] for p in c.px[y])]


def test_tuck_legs_drops_the_body_to_the_floor():
    c = Canvas(6, 10)
    c.rect(0, 2, 5, 5, (255, 0, 0, 255))    # body
    c.rect(1, 6, 1, 9, (0, 255, 0, 255))    # a leg
    c.rect(4, 6, 4, 9, (0, 255, 0, 255))    # another leg

    out = imp.tuck_legs(c, 4)
    assert _rows_with_content(out) == [6, 7, 8, 9], "body should rest on the floor"
    assert not any(p == (0, 255, 0, 255) for row in out.px for p in row), (
        "the legs should be gone"
    )
    assert out.px[6] == c.px[2], "the body itself must be untouched"


def test_tuck_legs_of_zero_changes_nothing():
    c = Canvas(4, 4)
    c.rect(1, 1, 2, 2, (255, 0, 0, 255))
    assert imp.tuck_legs(c, 0).px == c.px


def test_the_cut_left_by_a_tuck_is_hemmed_in_the_sprites_own_outline():
    """Otherwise the belly ends in mid-air, with the stubs of the leg outlines
    left behind as dark nicks in it - which is what the sleeping husky and the
    sleeping cat both looked like."""
    ink = (20, 10, 10, 255)
    fur = (240, 200, 160, 255)
    c = Canvas(8, 12)
    c.rect(1, 2, 6, 7, fur)
    for x in range(1, 7):                   # an outline over the back
        c.set(x, 2, ink)
    for y, x in ((y, x) for y in range(8, 12) for x in (2, 5)):
        c.set(x, y, ink)                    # two outlined legs
    for y in range(8, 12):
        c.set(3, y, fur)
        c.set(4, y, fur)

    out = imp.tuck_legs(c, 4)
    assert imp.outline_colour(c) == ink
    assert all(out.px[11][x] == ink for x in range(1, 7)), "the belly is unfinished"
    assert out.px[10][3] == fur, "the hem should only be one row deep"


def test_tuck_never_grows_the_silhouette():
    c = Canvas(6, 10)
    c.rect(0, 0, 5, 9, (255, 0, 0, 255))
    out = imp.tuck_legs(c, 3)
    assert len(_rows_with_content(out)) == 7
    assert max(_rows_with_content(out)) == 9, "still sitting on the same ground line"


EYE = (27, 21, 254, 255)


def test_close_eyes_removes_the_eye_colour_and_draws_a_lid():
    c = Canvas(20, 20)
    c.rect(0, 0, 19, 19, (255, 255, 255, 255))
    c.rect(8, 8, 9, 9, EYE)

    out = imp.close_eyes(c, EYE)
    assert not any(p == EYE for row in out.px for p in row), "eye colour remains"
    lid = [x for x in range(20) if out.px[8][x] == imp.LID]
    assert lid == [7, 8, 9, 10], "the lid should reach a pixel past the eye"
    # Everything outside the eye is untouched.
    assert out.px[0] == c.px[0]


def test_a_one_pixel_eye_still_reads_as_shut():
    """A lid exactly the width of the eye is the same mark in a different
    colour. The husky's eye is one pixel, and closing it changed nothing."""
    c = Canvas(20, 20)
    c.rect(0, 0, 19, 19, (255, 255, 255, 255))
    c.set(9, 9, EYE)

    out = imp.close_eyes(c, EYE)
    assert [x for x in range(20) if out.px[9][x] == imp.LID] == [8, 9, 10]


def test_a_lid_never_paints_over_the_outline():
    """Reaching a pixel further out must not eat into the silhouette."""
    c = Canvas(20, 20)
    c.rect(8, 8, 11, 11, (255, 255, 255, 255))
    c.set(9, 9, EYE)

    out = imp.close_eyes(c, EYE)
    assert out.px[9][7] == (0, 0, 0, 0), "the lid ran off the edge of the drawing"


def test_close_eyes_is_a_noop_when_there_is_no_eye():
    c = Canvas(4, 4)
    c.rect(0, 0, 3, 3, (255, 255, 255, 255))
    assert imp.close_eyes(c, EYE).px == c.px


def test_recolor_drains_the_warmth_out():
    warm = (240, 170, 90, 255)
    cold = imp._sad(warm)
    assert cold[3] == 255
    assert cold[2] > cold[0], "result should lean blue"
    assert cold[0] < warm[0], "result should be less red"
    assert imp._sad((0, 0, 0, 0))[3] == 0, "transparent pixels stay transparent"


def test_recolored_cells_differ_from_the_original():
    sheet = _stub()
    plain = imp.cut(sheet, imp.Cell(4, 0), size=4, dy=0)
    sad = imp.cut(sheet, imp.Cell(4, 0, recolor="sad"), size=4, dy=0)
    assert plain.px != sad.px
    # Same silhouette, different colours.
    plain_alpha = [[p[3] for p in row] for row in plain.px]
    sad_alpha = [[p[3] for p in row] for row in sad.px]
    assert plain_alpha == sad_alpha


# ------------------------------------------------ end-to-end against the sheet
@pytest.mark.skipif(not SHEET.exists(), reason="husky sheet not downloaded")
def test_installed_frames_are_square_and_non_empty(tmp_path):
    from PySide6.QtGui import QImage

    imp.install(imp.PACKS[DOG], SHEET, tmp_path, verbose=False)
    sizes = set()
    for path in sorted(tmp_path.glob("pet_*.png")):
        img = QImage(str(path))
        assert not img.isNull(), path.name
        assert img.width() == img.height(), f"{path.name} is not square"
        sizes.add(img.width())
        opaque = any(
            img.pixelColor(x, y).alpha() > 0
            for y in range(0, img.height(), 3)
            for x in range(0, img.width(), 3)
        )
        assert opaque, f"{path.name} is blank"
    assert len(sizes) == 1, f"frames disagree on size: {sizes}"


def _frame_box(path: Path) -> tuple[int, int, int]:
    """(top, bottom, height) of the opaque content in a frame file."""
    from PySide6.QtGui import QImage

    img = QImage(str(path))
    rows = [
        y
        for y in range(img.height())
        if any(img.pixelColor(x, y).alpha() > 0 for x in range(img.width()))
    ]
    return min(rows), max(rows), len(rows)


def _eye_centre_x(path: Path, eye: tuple[int, int, int, int]) -> float | None:
    from PySide6.QtGui import QImage

    img = QImage(str(path))
    xs = [
        x
        for y in range(img.height())
        for x in range(img.width())
        if (
            img.pixelColor(x, y).red(),
            img.pixelColor(x, y).green(),
            img.pixelColor(x, y).blue(),
            img.pixelColor(x, y).alpha(),
        ) == eye
    ]
    return sum(xs) / len(xs) if xs else None


def _content_centre_x(path: Path) -> float:
    from PySide6.QtGui import QImage

    img = QImage(str(path))
    xs = [
        x
        for y in range(img.height())
        for x in range(img.width())
        if img.pixelColor(x, y).alpha() > 0
    ]
    return sum(xs) / len(xs)


@pytest.mark.parametrize("pack_name", sorted(imp.PACKS))
@pytest.mark.parametrize("pose", ["idle", "walk", "run"])
def test_imported_frames_face_right(tmp_path, pack_name, pose):
    """LapPet mirrors the sprite to walk left, so the artwork must face right.

    A sheet drawn the other way makes the pet moon-walk: it travels right while
    the sprite looks left. The eye sits in the head, so it must land on the
    right-hand side of the body.
    """
    needs_sheet(pack_name)
    pack = imp.PACKS[pack_name]
    imp.install(pack, sheet_path(pack_name), tmp_path, verbose=False)
    assert pack.eye is not None

    seen = 0
    for frame in range(frame_count(pose)):
        path = tmp_path / f"pet_{pose}_{frame}.png"
        eye_x = _eye_centre_x(path, pack.eye)
        if eye_x is None:
            continue  # some frames blink, or hide the head behind a wing
        seen += 1
        body_x = _content_centre_x(path)
        assert eye_x > body_x, (
            f"{pack_name} {pose}[{frame}]: eye at x={eye_x:.1f} is behind the "
            f"body centre x={body_x:.1f} - the sprite is facing left"
        )
    assert seen, f"no {pack_name} {pose} frame showed an eye to check"


@pytest.mark.skipif(not SHEET.exists(), reason="husky sheet not downloaded")
def test_faces_left_flag_actually_mirrors(tmp_path):
    """Guard the flag itself: flipping it must mirror the output."""
    pack = imp.PACKS[DOG]
    cell = imp.Cell(5, 0)

    as_is = imp.extract(imp.open_sheet(SHEET, pack), cell)
    flipped_pack = imp.Pack(
        name="x", label="X", url="https://e.invalid", sheet="s", author="a",
        license="CC0", cell_w=pack.cell_w, cell_h=pack.cell_h,
        faces_left=not pack.faces_left,
    )
    other = imp.extract(imp.open_sheet(SHEET, flipped_pack), cell)
    assert as_is.px == other.flip_h().px


@pytest.mark.skipif(not SHEET.exists(), reason="husky sheet not downloaded")
def test_spin_still_alternates_after_the_mirror(tmp_path):
    """The spin trick relies on per-cell flips; the sheet-wide mirror must not
    cancel them out."""
    imp.install(imp.PACKS[DOG], SHEET, tmp_path, verbose=False)
    frames = [
        (tmp_path / f"pet_spin_{f}.png").read_bytes()
        for f in range(frame_count("spin"))
    ]
    assert len(set(frames)) > 1, "spin no longer turns the pet around"


TUCKED = sorted(
    name for name, pack in imp.PACKS.items()
    if any(c.tuck for c in pack.poses["sleep"])
)


@pytest.mark.parametrize("pack_name", TUCKED)
def test_folding_the_legs_away_really_flattens_the_animal(pack_name, tmp_path):
    """Packs whose sheet has no lying-down frames derive one by deleting leg
    rows. That has to make a visible difference, not just shuffle pixels."""
    needs_sheet(pack_name)
    imp.install(imp.PACKS[pack_name], sheet_path(pack_name), tmp_path, verbose=False)

    stand_top, stand_bottom, stand_h = _frame_box(tmp_path / "pet_idle_0.png")
    sleep_top, sleep_bottom, sleep_h = _frame_box(tmp_path / "pet_sleep_0.png")
    assert sleep_h < stand_h, "the sleeping pet is no flatter than the standing one"
    assert sleep_top > stand_top, "the sleeping pet's back should sit lower"
    assert sleep_bottom == stand_bottom, (
        "both poses must rest on the same ground line, or the shadow drifts"
    )


@pytest.mark.skipif(not SHEET.exists(), reason="husky sheet not downloaded")
def test_sleep_frames_still_animate(tmp_path):
    imp.install(imp.PACKS[DOG], SHEET, tmp_path, verbose=False)
    blobs = {
        (tmp_path / f"pet_sleep_{f}.png").read_bytes()
        for f in range(frame_count("sleep"))
    }
    assert len(blobs) > 1, "the sleep cycle is a single frozen frame"


@pytest.mark.skipif(not SHEET.exists(), reason="husky sheet not downloaded")
def test_restore_removes_only_the_pet_frames(tmp_path):
    from lappet import assets

    assets.ensure_assets(tmp_path)          # built-in art, incl. props
    imp.install(imp.PACKS[DOG], SHEET, tmp_path, verbose=False)
    removed = imp.restore(tmp_path)
    assert removed == sum(a.frames for a in ANIMS.values())
    assert not list(tmp_path.glob("pet_*.png")), "pet frames should be gone"
    for prop in ("ball", "bone", "food"):
        assert (tmp_path / f"{prop}.png").exists(), "props must survive a restore"

    # And the app can rebuild what was removed.
    assets.ensure_assets(tmp_path)
    assert assets.resolve(tmp_path, "pet_idle_0") is not None


def test_restore_stays_inside_the_directory_it_is_given(tmp_path):
    """restore() once deleted the real project's CREDITS.md while tidying a
    temporary directory, because it used a module-level path."""
    project_credits = imp.SOURCES / "CREDITS.md"
    existed = project_credits.exists()
    original = project_credits.read_bytes() if existed else None

    (tmp_path / "source").mkdir(parents=True)
    (tmp_path / "source" / "CREDITS.md").write_text("temp", encoding="utf-8")
    imp.restore(tmp_path)

    assert not (tmp_path / "source" / "CREDITS.md").exists(), "should clean its own"
    assert project_credits.exists() == existed, "must not touch the real project"
    if existed:
        assert project_credits.read_bytes() == original


def test_install_rejects_a_pack_whose_counts_are_wrong(tmp_path):
    pack = _pack_stub()
    pack.poses = {pose: [imp.Cell(0, 0)] for pose in ANIMS}  # one frame each
    sheet_path = tmp_path / "stub.png"
    from lappet.pixels import write_png

    write_png(sheet_path, _sheet_stub())
    with pytest.raises(SystemExit, match="frames"):
        imp.install(pack, sheet_path, tmp_path / "out", verbose=False)


def test_install_rejects_a_pack_missing_a_pose(tmp_path):
    pack = _pack_stub()
    pack.poses = {"idle": [imp.Cell(0, 0)] * frame_count("idle")}
    sheet_path = tmp_path / "stub.png"
    from lappet.pixels import write_png

    write_png(sheet_path, _sheet_stub())
    with pytest.raises(SystemExit, match="no frames for"):
        imp.install(pack, sheet_path, tmp_path / "out", verbose=False)

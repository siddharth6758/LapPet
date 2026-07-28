"""Swapping the pet between installed sprite packs."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

from lappet import assets, config as C, petpacks, store  # noqa: E402
from lappet.animation import ANIMS, frame_count, sprite_name  # noqa: E402
from lappet.overlay import PetOverlay  # noqa: E402
from lappet.panel import ControlPanel  # noqa: E402
from lappet.pixels import Canvas, write_png  # noqa: E402
from lappet.sprites import SpriteCache  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv[:1])


def fake_pack(root: Path, key: str, art: int, colour=(200, 40, 40, 255)) -> Path:
    """A complete pack of solid squares, ``art`` pixels on a side."""
    directory = petpacks.pack_dir(root, key)
    directory.mkdir(parents=True, exist_ok=True)
    for pose in ANIMS:
        for frame in range(frame_count(pose)):
            canvas = Canvas(art, art)
            canvas.rect(0, 0, art - 1, art - 1, colour)
            write_png(directory / f"{sprite_name(pose, frame)}.png", canvas)
    return directory


@pytest.fixture
def stocked(tmp_path) -> Path:
    """An asset folder with the built-in art plus two packs."""
    assets.ensure_assets(tmp_path)
    fake_pack(tmp_path, "fox", art=20, colour=(30, 30, 30, 255))
    fake_pack(tmp_path, "otter", art=48, colour=(40, 90, 220, 255))
    return tmp_path


# ------------------------------------------------------------ the registry --
def test_only_packs_that_are_actually_there_are_offered(stocked):
    keys = [c.key for c in petpacks.installed(stocked)]
    assert keys == ["fox", "otter"], "dog is not installed here"
    assert petpacks.installed(stocked / "nothing" / "here") == []


def test_packs_are_listed_in_a_fixed_order(stocked):
    """Buttons jumping around between launches would be maddening."""
    fake_pack(stocked, "dog", art=60)
    assert [c.key for c in petpacks.installed(stocked)] == ["dog", "fox", "otter"]


def test_an_unknown_folder_of_frames_is_still_offered(stocked):
    """Dropping in a folder should be enough to add a pet."""
    fake_pack(stocked, "red_panda", art=32)
    choices = {c.key: c.label for c in petpacks.installed(stocked)}
    assert choices["red_panda"] == "Red Panda", "titled from the folder name"


def test_a_half_written_pack_does_not_count(stocked):
    directory = petpacks.pack_dir(stocked, "ghost")
    directory.mkdir(parents=True)
    (directory / "pet_walk_0.png").write_bytes(b"")
    assert "ghost" not in [c.key for c in petpacks.installed(stocked)]


def test_an_unknown_key_falls_back_rather_than_showing_nothing(stocked):
    assert petpacks.resolve_key(stocked, "dragon") == "fox"
    assert petpacks.resolve_key(stocked, "otter") == "otter"
    assert petpacks.resolve_key(stocked, None) == "fox"


def test_with_no_packs_at_all_there_is_no_default(tmp_path):
    assets.ensure_assets(tmp_path)
    assert petpacks.default_key(tmp_path) is None
    assert petpacks.resolve_key(tmp_path, "fox") is None


# ---------------------------------------------------------- the paid packs --
@pytest.fixture
def shop(tmp_path) -> Path:
    """A free pet and a paid one, in an asset folder of their own.

    Nested inside tmp_path because the licence file sits *beside* the asset
    folder, and one test's purchases must not turn up in the next.
    """
    root = tmp_path / "home" / "assets"
    assets.ensure_assets(root)
    fake_pack(root, "cascaw", art=36, colour=(60, 170, 70, 255))
    fake_pack(root, "shiba", art=43, colour=(230, 150, 70, 255))
    return root


def test_a_paid_pack_is_listed_but_marked_locked(shop):
    """Hiding it would be worse: a pet nobody can see is a pet nobody buys."""
    choices = {c.key: c for c in petpacks.installed(shop)}
    assert set(choices) == {"cascaw", "shiba"}
    assert choices["shiba"].locked and choices["shiba"].paid
    assert not choices["cascaw"].paid and not choices["cascaw"].locked


def test_a_locked_pack_is_offered_with_its_price_on_it(shop):
    choices = {c.key: c for c in petpacks.installed(shop)}
    assert choices["shiba"].offer() == f"Shiba — {store.price('shiba')}"
    assert choices["cascaw"].offer() == "Cascaw", "the free pet has no price tag"


def test_the_app_never_opens_on_a_pack_that_has_not_been_paid_for(shop):
    assert petpacks.default_key(shop) == "cascaw"
    assert [c.key for c in petpacks.available(shop)] == ["cascaw"]
    assert petpacks.resolve_key(shop, "shiba") == "cascaw", "--pet shiba got in free"


def test_buying_one_makes_it_selectable(shop):
    store.unlock(shop, "shiba")
    assert petpacks.resolve_key(shop, "shiba") == "shiba"
    assert [c.key for c in petpacks.available(shop)] == ["cascaw", "shiba"]
    assert petpacks.installed(shop)[1].offer() == "Shiba", "still wearing a price tag"


# ------------------------------------------------------------- the lookups --
def test_a_pack_only_has_to_supply_the_animal(stocked, qapp):
    """Ball, bone and bowl live in the asset root and are shared."""
    cache = SpriteCache(petpacks.pack_dir(stocked, "fox"), fallback=stocked)
    assert cache.resolve("pet_idle_0").parent.name == "fox"
    assert cache.resolve("ball").parent == stocked
    assert cache.resolve("nothing_like_this") is None


def test_pointing_the_cache_somewhere_else_drops_the_old_art(stocked, qapp):
    cache = SpriteCache(petpacks.pack_dir(stocked, "fox"), fallback=stocked)
    assert cache.art_size("pet_idle_0") == 20
    cache.set_dir(petpacks.pack_dir(stocked, "otter"))
    assert cache.art_size("pet_idle_0") == 48, "stale size cached from the fox"


# --------------------------------------------------------------- the swap ---
@pytest.fixture
def overlay(qapp, stocked):
    o = PetOverlay(stocked, rng=random.Random(3))
    o._timer.stop()
    o._topmost_timer.stop()
    yield o
    o.close()
    o.deleteLater()


def test_switching_pet_resizes_the_sprite_to_suit_the_new_art(overlay):
    overlay.set_pet("fox")
    assert overlay.pet_size == 20 * round(C.PET_TARGET_SIZE / 20)
    assert overlay.behavior.pet_size == float(overlay.pet_size)

    overlay.set_pet("otter")
    assert overlay.pet_size == 48 * round(C.PET_TARGET_SIZE / 48)
    assert overlay.behavior.pet_size == float(overlay.pet_size)


def test_switching_pet_keeps_the_pet_the_same_pet(overlay):
    """The animal is artwork; the mood, hunger and place are the pet itself."""
    overlay.set_pet("fox")
    overlay.state.energy = 41.0
    overlay.state.time_since_fed = 900.0
    overlay.behavior.nudge_to(300, 200)
    before = overlay.behavior.pos

    assert overlay.set_pet("otter")
    assert overlay.state.energy == 41.0
    assert overlay.state.time_since_fed == 900.0
    assert overlay.behavior.pos == before


def test_switching_to_the_pet_already_showing_is_a_no_op(overlay):
    overlay.set_pet("fox")
    assert not overlay.set_pet("fox")


def test_an_unknown_pet_leaves_a_working_one_on_screen(overlay):
    overlay.set_pet("kraken")
    assert overlay.pet_key == "fox"
    assert overlay.sprites.pixmap("pet_idle_0", overlay.pet_size) is not None


def test_the_menu_can_switch_pets_too(overlay):
    """Someone running with --no-panel still needs a way to change animal."""
    overlay.set_pet("fox")
    menu = overlay.build_menu()
    submenu = next(m for m in menu.findChildren(type(menu)) if m.title() == "Be a...")
    labels = [a.text() for a in submenu.actions()]
    assert labels == ["Fox", "Otter"]
    assert [a.isChecked() for a in submenu.actions()] == [True, False]

    next(a for a in submenu.actions() if a.text() == "Otter").trigger()
    assert overlay.pet_key == "otter"
    menu.deleteLater()


def test_the_menu_hides_the_switcher_when_there_is_nothing_to_switch_to(tmp_path, qapp):
    from lappet import assets as asset_mod

    asset_mod.ensure_assets(tmp_path)
    fake_pack(tmp_path, "fox", art=20)
    lone = PetOverlay(tmp_path, rng=random.Random(1))
    lone._timer.stop()
    lone._topmost_timer.stop()
    try:
        menu = lone.build_menu()
        assert not [m for m in menu.findChildren(type(menu)) if m.title() == "Be a..."]
        menu.deleteLater()
    finally:
        lone.close()
        lone.deleteLater()


def test_the_props_survive_a_switch(overlay):
    overlay.set_pet("otter")
    for prop in ("ball", "bone", "food"):
        assert overlay.sprites.pixmap(prop, C.TOY_SIZE) is not None, prop


# --------------------------------------------------------------- the panel --
@pytest.fixture
def panel(overlay):
    p = ControlPanel(overlay)
    yield p
    p._refresh_timer.stop()
    p.close()
    p.deleteLater()


def pick(panel, key: str) -> None:
    """Choose a pet the way a user does - the dropdown, not the API."""
    index = panel.pet_keys.index(key)
    panel.pets.setCurrentIndex(index)
    panel.pets.activated.emit(index)


def test_the_dropdown_lists_every_installed_pet(panel):
    assert panel.pet_keys == ["fox", "otter"]
    assert [panel.pets.itemText(i) for i in range(panel.pets.count())] == [
        "Fox", "Otter"
    ]
    assert [panel.pets.itemData(i) for i in range(panel.pets.count())] == [
        "fox", "otter"
    ]


def test_each_entry_shows_that_animal(panel):
    """The names alone do not tell you what a pack looks like."""
    icons = [panel.pets.itemIcon(i) for i in range(panel.pets.count())]
    assert all(not icon.isNull() for icon in icons), "an entry has no picture"
    rendered = [icon.pixmap(22, 22).toImage() for icon in icons]
    assert rendered[0] != rendered[1], "both entries are showing the same animal"


def test_choosing_from_the_dropdown_switches_the_pet(panel):
    pick(panel, "otter")
    assert panel.overlay.pet_key == "otter"
    pick(panel, "fox")
    assert panel.overlay.pet_key == "fox"


def test_the_dropdown_follows_a_change_made_elsewhere(panel):
    """The tray menu can switch pets behind the panel's back."""
    panel.overlay.set_pet("otter")
    panel.refresh()
    assert panel.pets.currentData() == "otter"


def test_syncing_the_dropdown_does_not_switch_the_pet_back(panel):
    """A refresh that echoed its own change would fight the tray menu."""
    swaps = []
    panel.overlay.set_pet("otter")
    panel.pets.activated.connect(swaps.append)
    panel.refresh()
    assert swaps == []
    assert panel.overlay.pet_key == "otter"


def test_the_panel_icon_follows_the_pet(panel):
    pick(panel, "fox")
    fox = panel.icon.pixmap().toImage()
    pick(panel, "otter")
    otter = panel.icon.pixmap().toImage()
    assert not fox.isNull() and not otter.isNull()
    assert fox != otter, "the tab is still showing the old animal"


def test_the_dropdown_draws_its_caret(panel):
    """Qt swallows exceptions raised inside paintEvent, so a broken caret would
    just silently not be there. Render it and look."""
    from lappet.panel import TEXT_DIM
    from PySide6.QtGui import QColor

    panel.pets.resize(panel.pets.sizeHint())
    img = panel.pets.grab().toImage()
    caret = QColor(TEXT_DIM).rgb()
    spans = {}
    for y in range(img.height()):
        xs = [x for x in range(img.width()) if img.pixel(x, y) == caret]
        if xs:
            spans[y] = (min(xs), max(xs))

    assert spans, "no caret drawn on the dropdown"
    assert max(hi for _lo, hi in spans.values()) < img.width() - 1, (
        "the caret runs off the edge of the widget, so its shape cannot be read"
    )

    # A centred taper: each step starts further right and ends further left
    # than the one above it. Comparing distinct spans, not every pixel row,
    # because a step is two pixels tall.
    steps = [s for i, s in enumerate(spans.values())
             if i == 0 or s != list(spans.values())[i - 1]]
    assert len(steps) >= 3, f"caret is not stepped, just a block: {steps}"
    assert all(a[0] < b[0] for a, b in zip(steps, steps[1:])), (
        f"caret's left edge does not move in: {steps}"
    )
    assert all(a[1] > b[1] for a, b in zip(steps, steps[1:])), (
        f"caret's right edge does not move in - it widens: {steps}"
    )


def test_minimising_hides_the_dropdown_too(panel):
    panel.show()
    panel.buttons["collapse"].click()
    assert not panel.pets.isVisible()
    panel.buttons["collapse"].click()
    assert panel.pets.isVisible()


# ----------------------------------------------------------------- the gate --
@pytest.fixture
def shopfront(qapp, shop):
    """An overlay and panel over the free/paid asset folder, with the payment
    prompt captured rather than shown - a modal dialog would hang the run."""
    o = PetOverlay(shop, rng=random.Random(5))
    o._timer.stop()
    o._topmost_timer.stop()
    asked: list[str] = []
    o.offer_to_sell = asked.append          # type: ignore[method-assign]
    p = ControlPanel(o)
    yield o, p, asked
    p._refresh_timer.stop()
    p.close()
    p.deleteLater()
    o.close()
    o.deleteLater()


def test_picking_a_paid_pet_asks_for_payment_instead_of_switching(shopfront):
    overlay, panel, asked = shopfront
    overlay.set_pet("cascaw")
    pick(panel, "shiba")
    assert asked == ["shiba"], "no prompt when a locked pet was chosen"
    assert overlay.pet_key == "cascaw", "a locked pet was worn anyway"


def test_the_dropdown_snaps_back_after_a_refused_swap(shopfront):
    """Left showing a pet that is not on screen, it reads as one that failed."""
    overlay, panel, _asked = shopfront
    overlay.set_pet("cascaw")
    pick(panel, "shiba")
    assert panel.pets.currentData() == "cascaw"


def test_the_dropdown_clears_itself_when_no_pet_is_worn(shopfront):
    """Before a pack is chosen there is nothing on screen to name, and a box
    left reading "Shiba" looks like a Shiba that failed to load."""
    overlay, panel, _asked = shopfront
    assert overlay.pet_key is None
    pick(panel, "shiba")
    assert panel.pets.currentIndex() == -1


def test_the_dropdown_puts_the_price_on_the_locked_entry(shopfront):
    _overlay, panel, _asked = shopfront
    texts = [panel.pets.itemText(i) for i in range(panel.pets.count())]
    assert texts == ["Cascaw", f"Shiba — {store.price('shiba')}"]


def test_paying_for_it_lets_it_be_worn(shopfront):
    overlay, panel, asked = shopfront
    overlay.set_pet("cascaw")
    store.unlock(overlay.asset_dir, "shiba")
    assert overlay.choose_pet("shiba")
    assert overlay.pet_key == "shiba"
    assert asked == [], "asked for payment for a pack already bought"


def test_the_menu_gates_the_paid_pets_too(shopfront):
    """Someone running with --no-panel must not get in round the back."""
    overlay, _panel, asked = shopfront
    overlay.set_pet("cascaw")
    menu = overlay.build_menu()
    submenu = next(m for m in menu.findChildren(type(menu)) if m.title() == "Be a...")
    assert [a.text() for a in submenu.actions()] == [
        "Cascaw", f"Shiba — {store.price('shiba')}"
    ]
    next(a for a in submenu.actions() if a.text().startswith("Shiba")).trigger()
    assert asked == ["shiba"]
    assert overlay.pet_key == "cascaw"
    menu.deleteLater()


def test_with_no_packs_there_is_no_dropdown_and_no_stray_divider(tmp_path, qapp):
    from lappet import assets as asset_mod

    asset_mod.ensure_assets(tmp_path)
    bare = PetOverlay(tmp_path, rng=random.Random(2))
    bare._timer.stop()
    bare._topmost_timer.stop()
    p = ControlPanel(bare)
    try:
        assert p.pets is None
        assert p.pet_keys == []
        assert len(p._seps) == 4, "an empty group should not leave a separator"
    finally:
        p._refresh_timer.stop()
        p.close()
        p.deleteLater()
        bare.close()
        bare.deleteLater()

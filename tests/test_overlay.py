"""Integration checks against a real (offscreen) overlay widget."""

from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

from lappet import assets, config as C  # noqa: E402
from lappet.behavior import Mode, Toy  # noqa: E402
from lappet.overlay import EAT_DURATION, PetOverlay  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    yield app


@pytest.fixture(scope="module")
def asset_dir(tmp_path_factory):
    return assets.ensure_assets(tmp_path_factory.mktemp("assets"))


@pytest.fixture
def overlay(qapp, asset_dir):
    w = PetOverlay(asset_dir, rng=random.Random(3))
    yield w
    w._timer.stop()
    w._topmost_timer.stop()
    w.close()
    w.deleteLater()


def pump(overlay: PetOverlay, seconds: float, dt: float = 0.05) -> None:
    """Drive the overlay's own tick loop with a deterministic timestep."""
    for _ in range(int(seconds / dt)):
        overlay._last_frame = time.monotonic() - dt
        overlay._tick()
        QApplication.processEvents()


def test_window_covers_the_work_area(overlay):
    geo = QGuiApplication.primaryScreen().availableGeometry()
    assert overlay.geometry() == geo
    assert overlay.testAttribute(Qt.WA_TranslucentBackground)
    assert overlay.windowFlags() & Qt.WindowStaysOnTopHint
    assert overlay.windowFlags() & Qt.FramelessWindowHint


def test_pet_starts_inside_the_work_area(overlay):
    geo = overlay.geometry()
    assert geo.contains(int(overlay.behavior.x), int(overlay.behavior.y))


def test_painting_produces_transparent_pixels_and_a_visible_pet(overlay):
    overlay.toggle_all_toys()
    pump(overlay, 0.2)

    # Through the paint path rather than QWidget.render(): on a platform
    # without click-through the window carries a mask, and render() shifts its
    # output by the mask's origin, so the pixels would be measured in the wrong
    # coordinate space.
    img = _render_to_pixmap(overlay).toImage()

    assert img.pixelColor(2, 2).alpha() == 0, "background must stay transparent"

    x, y = overlay._to_local(*overlay.behavior.pos)
    opaque = sum(
        1
        for dy in range(-30, 31, 3)
        for dx in range(-30, 31, 3)
        if img.valid(int(x + dx), int(y + dy))
        and img.pixelColor(int(x + dx), int(y + dy)).alpha() > 100
    )
    assert opaque > 20, "the pet should be drawn at its own coordinates"


def _render_to_pixmap(overlay) -> QPixmap:
    """Call the paint path directly: exceptions inside a real paintEvent are
    swallowed by Qt, so a crash there would never fail a test."""
    from PySide6.QtGui import QPainter

    pm = QPixmap(overlay.size())
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    try:
        overlay.render_frame(p, 1.0)
    finally:
        p.end()
    return pm


def test_render_frame_survives_every_behaviour_state(overlay):
    """Walk the pet through all its states and paint each one for real."""
    scenarios = {
        Mode.ROAM: lambda: None,
        Mode.PLAY_TOY: lambda: overlay.toggle_all_toys(),
        Mode.TRICK: lambda: overlay.behavior.do_trick("rollover"),
        Mode.SLEEP: lambda: overlay.force_sleep(),
        Mode.SAD: lambda: overlay.make_hungry(),
        Mode.EAT: lambda: overlay.feed(),
    }
    for mode, setup in scenarios.items():
        setup()
        pump(overlay, 1.0)
        _render_to_pixmap(overlay)  # raises if any drawing call is wrong

    # And every trick pose specifically, with the debug HUD on.
    overlay.debug = True
    overlay.wake_up()
    overlay.state.feed()
    overlay.toys.clear()
    overlay.food = None
    for trick in C.TRICKS:
        overlay.behavior.do_trick(trick)
        for _ in range(6):
            pump(overlay, C.TRICK_DURATION[trick] / 6)
            _render_to_pixmap(overlay)
    overlay.debug = False


def test_render_frame_draws_each_emote(overlay):
    """Force each emote onto the pet and paint it."""
    for emote in ("sniff", "bump", "zzz", "heart", "hungry"):
        overlay.behavior._emit(emote, 5.0)
        img = _render_to_pixmap(overlay).toImage()
        x, y = overlay._to_local(*overlay.behavior.pos)
        near = sum(
            1
            for dy in range(-70, 20, 3)
            for dx in range(-10, 70, 3)
            if img.valid(int(x + dx), int(y + dy))
            and img.pixelColor(int(x + dx), int(y + dy)).alpha() > 10
        )
        assert near > 0, f"nothing drawn for emote {emote}"


def test_debug_overlay_paints(overlay):
    overlay.debug = True
    pm = QPixmap(overlay.size())
    pm.fill(Qt.transparent)
    overlay.render(pm)  # must not raise
    assert pm.toImage().pixelColor(30, 30).alpha() > 0


def test_single_click_triggers_a_trick(overlay):
    overlay._click_count = 1
    overlay._resolve_clicks()
    assert overlay.behavior._trick in C.TRICKS
    pump(overlay, 0.1)
    assert overlay.behavior.mode is Mode.TRICK


def test_triple_click_relocates_the_pet(overlay):
    before = overlay.behavior.pos
    overlay._click_count = 3
    overlay._resolve_clicks()
    after = overlay.behavior.pos
    assert after != before
    assert overlay.geometry().contains(int(after[0]), int(after[1]))
    assert overlay.behavior._trick is None, "teleporting cancels any trick"


def test_clicks_are_gathered_into_a_burst(overlay):
    geo = overlay.geometry()
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    pos = QPoint(int(overlay.behavior.x), int(overlay.behavior.y))
    for _ in range(3):
        overlay.mousePressEvent(_press(pos))
    assert overlay._click_count == 3
    assert overlay._click_timer.isActive()


def _press(global_pos: QPoint, button=Qt.LeftButton):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(
        QMouseEvent.MouseButtonPress,
        QPointF(global_pos),
        QPointF(global_pos),
        button,
        button,
        Qt.NoModifier,
    )


def test_feeding_spawns_a_bowl_the_pet_runs_to_and_eats(overlay):
    overlay.state.time_since_fed = C.FEED_INTERVAL + 10
    overlay.feed()
    assert overlay.food is not None
    # Put the bowl right next to the pet so the run is short.
    overlay.food.x, overlay.food.y = overlay.behavior.x + 40, overlay.behavior.y

    pump(overlay, 2.0)
    assert overlay.behavior.mode is Mode.EAT

    pump(overlay, EAT_DURATION + 1.0)
    assert overlay.food is None, "the bowl should be emptied"
    assert overlay.state.time_since_fed < 5.0
    assert overlay.state.meals_eaten == 1


def test_feeding_twice_does_not_stack_bowls(overlay):
    overlay.feed()
    first = overlay.food
    overlay.feed()
    assert overlay.food is first


def test_feeding_wakes_a_sleeping_pet(overlay):
    overlay.force_sleep()
    pump(overlay, 20.0)
    assert overlay.state.sleeping
    overlay.feed()
    assert not overlay.state.sleeping


def test_toys_toggle_on_and_off(overlay):
    assert overlay.toys == {}
    overlay.toggle_toy("ball")
    assert "ball" in overlay.toys
    overlay.toggle_toy("bone")
    assert set(overlay.toys) == {"ball", "bone"}
    overlay.toggle_toy("ball")
    assert set(overlay.toys) == {"bone"}
    overlay.toggle_all_toys()
    assert overlay.toys == {}
    overlay.toggle_all_toys()
    assert set(overlay.toys) == {"ball", "bone"}


def test_pet_goes_to_a_toy_that_appears(overlay):
    geo = overlay.geometry()
    overlay.behavior.nudge_to(geo.left() + 80, geo.top() + 80)
    overlay.toys["ball"] = Toy("ball", geo.center().x(), geo.center().y())
    pump(overlay, 25.0)
    assert overlay.behavior.mode is Mode.PLAY_TOY
    dist = (
        (overlay.behavior.x - geo.center().x()) ** 2
        + (overlay.behavior.y - geo.center().y()) ** 2
    ) ** 0.5
    assert dist < C.PLAY_ORBIT * 2


def test_toys_can_be_dragged(overlay):
    geo = overlay.geometry()
    overlay.toys["bone"] = Toy("bone", geo.center().x(), geo.center().y())
    start = QPoint(int(geo.center().x()), int(geo.center().y()))
    overlay.mousePressEvent(_press(start))
    assert overlay._drag is not None and overlay._drag[0] == "bone"

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent

    target = QPointF(start.x() + 120, start.y() + 60)
    overlay.mouseMoveEvent(
        QMouseEvent(
            QMouseEvent.MouseMove, target, target, Qt.NoButton, Qt.LeftButton, Qt.NoModifier
        )
    )
    assert abs(overlay.toys["bone"].x - target.x()) < 2
    overlay.mouseReleaseEvent(_press(start))
    assert overlay._drag is None


def test_dragged_toys_are_clamped_to_the_screen(overlay):
    geo = overlay.geometry()
    overlay.toys["ball"] = Toy("ball", geo.center().x(), geo.center().y())
    overlay._drag = ("ball", 0.0, 0.0)

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QMouseEvent

    far = QPointF(geo.right() + 500, geo.bottom() + 500)
    overlay.mouseMoveEvent(
        QMouseEvent(QMouseEvent.MouseMove, far, far, Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    )
    assert overlay.toys["ball"].x <= geo.right()
    assert overlay.toys["ball"].y <= geo.bottom()


def test_hotspots_track_the_pet_and_props(overlay):
    overlay.toggle_toy("ball")
    spots = overlay._hotspots()
    assert len(spots) == 2
    assert spots[0].contains(*overlay.behavior.pos)
    ball = overlay.toys["ball"]
    assert any(r.contains(ball.x, ball.y) for r in spots[1:])


def test_cursor_outside_hotspots_makes_the_window_click_through(overlay):
    """Clicks land on the pet and fall through everywhere else.

    Windows does this by toggling WS_EX_TRANSPARENT as the pointer moves;
    everywhere else the window is shaped to the hotspots instead. Same
    behaviour, two mechanisms, so the assertion follows whichever is live.
    """
    from lappet import platform_support as plat

    geo = overlay.geometry()
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    far = QPoint(geo.left() + 3, geo.top() + 3)
    on_pet = QPoint(int(overlay.behavior.x), int(overlay.behavior.y))

    if plat.IS_WINDOWS:
        overlay._update_interactivity(far)
        # _click_through stores "is interactive"; True means input is captured.
        assert overlay._click_through is False
        overlay._update_interactivity(on_pet)
        assert overlay._click_through is True
    else:
        overlay._update_interactivity(far)
        mask = overlay._mask_region
        local_pet = QPoint(*(int(v) for v in overlay._to_local(*overlay.behavior.pos)))
        assert mask.contains(local_pet), "the pet must stay clickable"
        assert not mask.contains(QPoint(3, 3)), "the far corner must fall through"


def test_menu_builds_in_every_state(overlay):
    for setup in (
        lambda: None,
        lambda: overlay.toggle_all_toys(),
        lambda: overlay.force_sleep(),
        lambda: overlay.make_hungry(),
        lambda: overlay.feed(),
    ):
        setup()
        pump(overlay, 0.1)
        menu = overlay.build_menu()
        labels = [a.text() for a in menu.actions()]
        assert any("Feed" in label for label in labels)
        assert any("Quit" in label for label in labels)
        overlay.populate_menu(menu)  # refilling must not duplicate
        assert len(menu.actions()) == len(labels)
        menu.deleteLater()


def test_menu_survives_without_the_caller_holding_a_reference(overlay):
    """An unparented QMenu has its actions deleted the moment Python drops
    it, which used to make build_menu() unusable as a one-liner."""
    labels = [a.text() for a in overlay.build_menu().actions()]
    assert any("Quit" in label for label in labels)


def test_repeated_menus_do_not_pile_up(overlay):
    before = len(overlay.findChildren(QMenu))
    for _ in range(6):
        menu = overlay.build_menu()
        menu.deleteLater()
    QApplication.processEvents()
    # DeferredDelete is not flushed by processEvents alone.
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    after = len(overlay.findChildren(QMenu))
    assert after <= before + 1, f"menus leaked: {before} -> {after}"


def test_quit_action_emits_the_quit_signal(overlay):
    fired = []
    overlay.quit_requested.connect(lambda: fired.append(True))
    menu = overlay.build_menu()
    quit_actions = [a for a in menu.actions() if "Quit" in a.text()]
    assert quit_actions, "no quit entry in the menu"
    quit_actions[0].trigger()
    assert fired == [True]


def test_sad_pet_parks_above_the_taskbar(overlay):
    geo = overlay.geometry()
    overlay.make_hungry()
    overlay.behavior.nudge_to(geo.left() + 100, geo.top() + 100)
    pump(overlay, 60.0)
    assert overlay.behavior.mode is Mode.SAD
    assert overlay.behavior.x > geo.left() + geo.width() * 0.85
    assert overlay.behavior.y > geo.top() + geo.height() * 0.85
    # The work area excludes the taskbar, so staying inside it is enough.
    assert overlay.behavior.y + C.PET_SIZE / 2 <= geo.bottom() + 1


def test_low_energy_nap_runs_the_full_fifteen_minutes(overlay):
    overlay.time_scale = 20.0  # 1 tick-second = 20 simulated seconds
    overlay.behavior.nudge_to(*overlay.behavior._sleep_spot())
    overlay.force_sleep()

    pump(overlay, 5.0)  # ~100 simulated seconds in
    assert overlay.state.sleeping
    assert overlay.behavior.mode is Mode.SLEEP
    geo = overlay.geometry()
    assert overlay.behavior.x < geo.left() + C.PET_SIZE
    assert abs(overlay.behavior.y - geo.center().y()) < C.PET_SIZE

    pump(overlay, 35.0)  # ~800 simulated seconds: still short of 15 minutes
    assert overlay.state.sleeping, "the pet woke up early"
    assert overlay.state.sleep_remaining > 0

    pump(overlay, 10.0)  # past the 900-second alarm
    assert not overlay.state.sleeping
    # Woke up refreshed (it has drained a little again since the alarm).
    assert overlay.state.energy > C.ENERGY_WAKE_VALUE * 0.9
    assert not overlay.state.needs_sleep
    assert overlay.behavior.mode is not Mode.SLEEP


def test_status_signal_fires(overlay):
    seen = []
    overlay.status_changed.connect(seen.append)
    overlay.time_scale = 600.0
    pump(overlay, 1.0)
    assert seen and isinstance(seen[-1], str)


def test_long_run_is_stable(overlay):
    """A few simulated hours with everything switched on should not blow up."""
    overlay.time_scale = 400.0
    overlay.toggle_all_toys()
    pump(overlay, 30.0, dt=0.05)
    geo = overlay.geometry()
    assert geo.contains(int(overlay.behavior.x), int(overlay.behavior.y))
    assert 0.0 <= overlay.state.energy <= C.ENERGY_MAX


# ------------------------------------------- the platform-independent path ---
# Everything above runs the Windows branch on a Windows machine. These force
# the portable one, which shapes the window with a mask instead of toggling
# WS_EX_TRANSPARENT, and would otherwise only ever be exercised in CI.
@pytest.fixture
def portable(overlay, monkeypatch):
    from lappet import platform_support as plat

    monkeypatch.setattr(plat, "IS_WINDOWS", False)
    overlay._mask_region = None
    return overlay


def _mask_after_a_tick(overlay):
    from PySide6.QtCore import QPoint

    overlay._update_interactivity(QPoint(1, 1))
    return overlay._mask_region


def test_the_mask_keeps_the_pet_and_its_toys_clickable(portable):
    from PySide6.QtCore import QPoint

    portable.toggle_all_toys()
    mask = _mask_after_a_tick(portable)
    for x, y in [portable.behavior.pos] + [(t.x, t.y) for t in portable.toys.values()]:
        local = QPoint(*(int(v) for v in portable._to_local(x, y)))
        assert mask.contains(local)


def test_the_mask_lets_the_debug_hud_through(portable):
    """A mask clips painting as well as input, so a HUD outside it is simply
    invisible - which is how it behaved before this was noticed."""
    portable.debug = False
    without = _mask_after_a_tick(portable)
    hud = portable._debug_rect().toAlignedRect()
    assert not without.intersects(hud), "nothing should be reserved for a hidden HUD"

    portable.debug = True
    with_hud = _mask_after_a_tick(portable)
    assert with_hud.contains(hud), "the HUD would be clipped away"


def test_the_hud_box_is_sized_for_the_lines_it_actually_draws(portable):
    """_debug_rect has to guess the height before the text exists. If the two
    drift apart the mask crops the HUD, so the paint path asserts on it."""
    portable.debug = True
    portable._update_interactivity(QPoint(1, 1))
    _render_to_pixmap(portable)  # would raise if DEBUG_LINES were wrong


def test_an_open_menu_makes_the_whole_window_solid(portable):
    portable._menu_open = True
    mask = _mask_after_a_tick(portable)
    assert mask.boundingRect() == portable.rect()

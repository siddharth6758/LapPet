"""The top control panel, driven offscreen against a real overlay."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lappet import assets, config as C  # noqa: E402
from lappet.overlay import PetOverlay  # noqa: E402
from lappet.panel import ControlPanel  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication(sys.argv[:1])


@pytest.fixture(scope="module")
def asset_dir(tmp_path_factory):
    return assets.ensure_assets(tmp_path_factory.mktemp("assets"))


@pytest.fixture
def panel(qapp, asset_dir):
    overlay = PetOverlay(asset_dir, rng=random.Random(11))
    overlay._timer.stop()
    overlay._topmost_timer.stop()
    p = ControlPanel(overlay)
    yield p
    p._refresh_timer.stop()
    p.close()
    p.deleteLater()
    overlay.close()
    overlay.deleteLater()


# --------------------------------------------------------------- structure --
def test_panel_offers_every_context_menu_action(panel):
    """The panel exists so the menu is not the only way in - it must not
    quietly offer less."""
    menu_labels = " ".join(a.text().lower() for a in panel.overlay.build_menu().actions())
    assert "feed" in menu_labels  # sanity: the menu really does list these

    for key in ("feed", "nap", "ball", "bone", "move", "debug", "quit", "collapse"):
        assert key in panel.buttons, f"panel has no {key} button"
    for trick in C.TRICKS:
        assert f"trick_{trick}" in panel.buttons, f"no button for the {trick} trick"


def test_panel_sits_at_the_top_of_the_work_area(panel):
    geo = QGuiApplication.primaryScreen().availableGeometry()
    assert panel.y() == geo.y(), "panel should be flush with the top"
    assert panel.width() <= geo.width()
    # Horizontally centred, within a pixel of rounding.
    expected = geo.x() + (geo.width() - panel.width()) // 2
    assert abs(panel.x() - expected) <= 1


def test_panel_never_takes_keyboard_focus(panel):
    """Typing must keep going to whatever the user was working in."""
    assert panel.testAttribute(Qt.WA_ShowWithoutActivating)
    assert panel.windowFlags() & Qt.WindowStaysOnTopHint
    for key, button in panel.buttons.items():
        assert button.focusPolicy() == Qt.NoFocus, f"{key} can steal focus"


# ------------------------------------------------------------------ actions --
def test_feed_button_puts_out_a_bowl(panel):
    assert panel.overlay.food is None
    panel.buttons["feed"].click()
    assert panel.overlay.food is not None


def test_feed_button_disables_itself_while_a_bowl_is_out(panel):
    panel.buttons["feed"].click()
    panel.refresh()
    assert not panel.buttons["feed"].isEnabled()
    panel.overlay.food = None
    panel.refresh()
    assert panel.buttons["feed"].isEnabled()


def test_toy_buttons_toggle_and_reflect_state(panel):
    panel.buttons["ball"].click()
    assert "ball" in panel.overlay.toys
    panel.refresh()
    assert panel.buttons["ball"].isChecked()

    panel.buttons["ball"].click()
    assert "ball" not in panel.overlay.toys
    panel.refresh()
    assert not panel.buttons["ball"].isChecked()


def test_toy_buttons_track_changes_made_elsewhere(panel):
    """The menu and hotkeys can change toys behind the panel's back."""
    panel.overlay.toggle_all_toys()
    panel.refresh()
    assert panel.buttons["ball"].isChecked()
    assert panel.buttons["bone"].isChecked()


@pytest.mark.parametrize("trick", sorted(C.TRICKS))
def test_each_trick_button_plays_its_trick(panel, trick):
    panel.overlay.behavior._trick = None
    panel.buttons[f"trick_{trick}"].click()
    assert panel.overlay.behavior._trick == trick


def test_move_button_relocates_the_pet(panel):
    before = panel.overlay.behavior.pos
    panel.buttons["move"].click()
    assert panel.overlay.behavior.pos != before


def test_nap_button_toggles_between_nap_and_wake(panel):
    panel.buttons["nap"].click()
    assert panel.overlay.state.needs_sleep
    panel.overlay.state.start_sleep()
    panel.refresh()
    assert panel.buttons["nap"].text() == "Wake"

    panel.buttons["nap"].click()
    assert not panel.overlay.state.sleeping
    panel.refresh()
    assert panel.buttons["nap"].text() == "Nap"


def test_debug_button_toggles_the_hud(panel):
    assert not panel.overlay.debug
    panel.buttons["debug"].click()
    assert panel.overlay.debug
    panel.buttons["debug"].click()
    assert not panel.overlay.debug


def test_quit_button_emits_the_quit_signal(panel):
    fired = []
    panel.overlay.quit_requested.connect(lambda: fired.append(True))
    panel.buttons["quit"].click()
    assert fired == [True]


# ------------------------------------------------------------------ vitals --
def test_meters_track_the_pet(panel):
    st = panel.overlay.state
    st.energy = C.ENERGY_MAX
    st.time_since_fed = 0.0
    panel.refresh()
    assert panel.energy.value == pytest.approx(1.0)
    assert panel.hunger.value == pytest.approx(0.0)

    st.energy = C.ENERGY_MAX * 0.25
    st.time_since_fed = C.FEED_INTERVAL
    panel.refresh()
    assert panel.energy.value == pytest.approx(0.25)
    assert panel.hunger.value == pytest.approx(1.0)


def test_hunger_meter_stays_full_rather_than_overflowing(panel):
    panel.overlay.state.time_since_fed = C.SAD_AFTER * 3
    panel.refresh()
    assert panel.hunger.value == pytest.approx(1.0)


def test_status_text_follows_the_mood(panel):
    panel.overlay.state.time_since_fed = C.SAD_AFTER + 1
    panel.refresh()
    assert panel.status.text() == "Sad"
    panel.overlay.state.feed()
    panel.refresh()
    assert panel.status.text() != "Sad"


def test_meter_clamps_out_of_range_values(panel):
    panel.energy.set_value(-5.0)
    assert panel.energy.value == 0.0
    panel.energy.set_value(9.0)
    assert panel.energy.value == 1.0


# ---------------------------------------------------------------- collapse --
def test_collapsing_hides_the_actions_and_shrinks_the_panel(panel):
    panel.show()
    full_width = panel.width()

    panel.buttons["collapse"].click()
    assert panel.collapsed
    assert not panel.buttons["feed"].isVisible()
    assert not panel.buttons["trick_jump"].isVisible()
    assert panel.buttons["quit"].isVisible(), "quit must stay reachable"
    assert panel.buttons["collapse"].text() == "▾"
    assert panel.width() < full_width

    panel.buttons["collapse"].click()
    assert not panel.collapsed
    assert panel.buttons["feed"].isVisible()
    assert panel.buttons["collapse"].text() == "▴"
    assert panel.width() == full_width


def test_minimised_panel_still_shows_the_pet_and_frees_the_screen(panel):
    """The tab has to stay recognisable, and shrink the strip the pet avoids."""
    panel.show()
    full_reserved = panel.reserved_height()

    panel.buttons["collapse"].click()
    assert panel.icon.isVisible(), "the tab should still be identifiable"
    assert not panel._vitals.isVisible()
    assert panel.reserved_height() <= full_reserved


# ------------------------------------------------------------------- fading --
def _finish_fade(panel):
    """Jump the running fade to its end instead of waiting out the animation."""
    panel._fade.setCurrentTime(panel._fade.duration())


@pytest.fixture
def idle_panel(panel, monkeypatch):
    """A shown panel with the pointer somewhere else.

    Offscreen the cursor reads as (0, 0), which is genuinely on the bar, so
    without this the panel would correctly refuse to ever fade.
    """
    monkeypatch.setattr(ControlPanel, "_under_cursor", lambda self: False)
    panel.show()
    panel.wake()
    return panel


def test_panel_fades_when_left_alone(idle_panel):
    assert not idle_panel.faded
    assert idle_panel.windowOpacity() == pytest.approx(1.0)

    idle_panel._idle_timer.timeout.emit()  # as if the countdown had run out
    assert idle_panel.faded
    _finish_fade(idle_panel)
    # Qt stores window opacity as a byte, so the readback is only 1/255 exact.
    assert idle_panel.windowOpacity() == pytest.approx(C.PANEL_FADE_OPACITY, abs=1 / 255)


def test_the_countdown_matches_the_configured_delay(panel):
    assert panel._idle_timer.interval() == int(C.PANEL_FADE_AFTER * 1000)
    assert panel._idle_timer.isSingleShot()


def test_a_faded_panel_is_still_visible(idle_panel):
    """Translucent, not gone - the pet's vitals should still be readable."""
    idle_panel._idle_timer.timeout.emit()
    _finish_fade(idle_panel)
    assert idle_panel.isVisible()
    assert idle_panel.windowOpacity() > 0.15


def test_touching_the_panel_brings_it_straight_back(idle_panel):
    idle_panel._idle_timer.timeout.emit()
    _finish_fade(idle_panel)
    assert idle_panel.faded

    idle_panel.buttons["feed"].click()
    assert not idle_panel.faded
    _finish_fade(idle_panel)
    assert idle_panel.windowOpacity() == pytest.approx(1.0)


def test_waking_restarts_the_countdown(panel):
    panel.show()
    panel._idle_timer.stop()
    panel.wake()
    assert panel._idle_timer.isActive()


def test_hovering_holds_the_fade_off(panel, monkeypatch):
    """A pointer parked on the bar should keep it solid, not fade it out."""
    panel.show()
    monkeypatch.setattr(ControlPanel, "_under_cursor", lambda self: True)
    panel._idle_timer.timeout.emit()
    assert not panel.faded
    assert panel._idle_timer.isActive(), "the countdown should have restarted"


def test_a_repeated_wake_does_not_restart_the_fade_animation(idle_panel):
    """`refresh` wakes four times a second while hovered; that must not stall
    a fade-in part-way through."""
    idle_panel._idle_timer.timeout.emit()
    _finish_fade(idle_panel)

    idle_panel.wake()
    halfway = idle_panel._fade.duration() // 2
    idle_panel._fade.setCurrentTime(halfway)
    midway = idle_panel.windowOpacity()

    idle_panel.wake()
    assert idle_panel._fade.state() == idle_panel._fade.State.Running
    assert idle_panel.windowOpacity() == pytest.approx(midway)
    # Restarting would rewind the clock, so the fade would keep taking another
    # full duration for as long as the pointer stayed put.
    assert idle_panel._fade.currentTime() == halfway
    _finish_fade(idle_panel)
    assert idle_panel.windowOpacity() == pytest.approx(1.0)


def test_minimising_wakes_the_panel(idle_panel):
    idle_panel._idle_timer.timeout.emit()
    _finish_fade(idle_panel)
    idle_panel.buttons["collapse"].click()
    assert not idle_panel.faded


def test_collapsed_panel_stays_at_the_top_edge(panel):
    panel.show()
    geo = QGuiApplication.primaryScreen().availableGeometry()
    panel.buttons["collapse"].click()
    assert panel.y() == geo.y()


# ------------------------------------------------------- reserved top strip --
def test_panel_reports_a_reserved_height(panel):
    panel.show()
    assert panel.reserved_height() > panel.height() - 1
    panel.hide()
    assert panel.reserved_height() == 0


def test_reserving_the_top_keeps_the_pet_below_the_panel(panel):
    overlay = panel.overlay
    geo = overlay.geometry()
    overlay.set_top_reserved(80)

    bx, by, bw, bh = overlay._bounds()
    assert by == geo.y() + 80
    assert bh == geo.height() - 80

    # Drive the pet for a while; it must never wander up into the strip.
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    half = overlay.pet_size / 2
    for _ in range(60 * 60):
        overlay.behavior.update(1 / 60, _world(overlay))
        assert overlay.behavior.y - half >= geo.y() + 80 - C.EDGE_MARGIN - 1


def _world(overlay):
    from lappet.behavior import World

    return World(bounds=overlay._bounds(), cursor=(10.0, 10.0), idle_seconds=0.0)


def test_reserved_strip_is_capped_so_the_pet_always_has_room(panel):
    overlay = panel.overlay
    overlay.set_top_reserved(100000)
    _bx, _by, _bw, bh = overlay._bounds()
    assert bh > overlay.geometry().height() * 0.5


def test_zero_reservation_restores_the_full_area(panel):
    overlay = panel.overlay
    overlay.set_top_reserved(80)
    overlay.set_top_reserved(0)
    _bx, by, _bw, bh = overlay._bounds()
    assert by == overlay.geometry().y()
    assert bh == overlay.geometry().height()

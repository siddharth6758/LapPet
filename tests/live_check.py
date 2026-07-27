"""Windows-only, on-screen verification of things pytest cannot see.

The pytest suite runs on Qt's ``offscreen`` backend, where there is no real
window for the OS to hit-test. This script opens the actual overlay and asks
Windows itself the questions that matter:

* does a click on an empty part of the overlay land on the window *behind* it?
* does a click on the pet land on the overlay?
* is the window really topmost?
* does the Ctrl+Alt+F global hotkey reach the app?

Run it directly (it briefly moves the mouse pointer and restores it):

    python tests/live_check.py

Exits 0 when every check passes.
"""

from __future__ import annotations

import atexit
import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform != "win32":
    print("live_check.py only applies to Windows; nothing to verify here.")
    raise SystemExit(0)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QCursor, QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lappet import assets, store  # noqa: E402
from lappet.overlay import PetOverlay  # noqa: E402

user32 = ctypes.windll.user32

GA_ROOT = 2
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
WS_EX_TOPMOST = 0x8
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL, VK_MENU, VK_F = 0x11, 0x12, 0x46


INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("pad", ctypes.c_byte * 32)]

    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send_key(vk: int, up: bool = False) -> None:
    evt = INPUT(type=INPUT_KEYBOARD)
    evt.ki = KEYBDINPUT(
        wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if up else 0, time=0, dwExtraInfo=None
    )
    user32.SendInput(1, ctypes.byref(evt), ctypes.sizeof(INPUT))


def send_click() -> None:
    """A real left click at the current pointer position."""
    for flag in (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP):
        evt = INPUT(type=INPUT_MOUSE)
        evt.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flag, time=0,
                            dwExtraInfo=None)
        user32.SendInput(1, ctypes.byref(evt), ctypes.sizeof(INPUT))


def root_window_at(x: float, y: float) -> int:
    """The top-level window Windows would deliver a click at (x, y) to."""
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    return user32.GetAncestor(hwnd, GA_ROOT) if hwnd else 0


def exstyle(hwnd: int) -> int:
    return user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)


def visible_point_on_pet(overlay) -> tuple[int, int]:
    """A screen point where the pet is actually drawn.

    Aiming at the pet's logical centre is not good enough: a sprite pack may
    leave that pixel transparent (the husky sits low in its frame), and a
    layered window hit-tests the painted pixels, so the click would correctly
    fall through to whatever is behind. Find the middle of the opaque pixels
    instead.
    """
    from lappet import animation

    v = overlay.behavior.visual()
    name = animation.sprite_name(v.pose, v.frame)
    pm = overlay.sprites.pixmap(name, overlay.pet_size, overlay.devicePixelRatioF())
    img = pm.toImage()
    xs = [
        (x, y)
        for y in range(0, img.height(), 2)
        for x in range(0, img.width(), 2)
        if img.pixelColor(x, y).alpha() > 200
    ]
    if not xs:
        return int(overlay.behavior.x), int(overlay.behavior.y)
    mx = sorted(p[0] for p in xs)[len(xs) // 2]
    my = sorted(p[1] for p in xs)[len(xs) // 2]
    dx = (mx / img.width() - 0.5) * overlay.pet_size * v.facing
    dy = (my / img.height() - 0.5) * overlay.pet_size + v.bob
    return int(overlay.behavior.x + dx), int(overlay.behavior.y + dy)


results: list[tuple[str, bool]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {label} {detail}")


def guarded(step):
    """Run a step, turning a crash into a visible failure.

    Without this a step that raises just drops its checks off the end of the
    run, and the tally quietly shrinks instead of saying anything went wrong.
    """

    def run():
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - this is the reporting layer
            check(f"step {step.__name__} crashed", False, f"({exc!r})")

    return run


app = QApplication(sys.argv[:1])
app.setQuitOnLastWindowClosed(False)

asset_dir = assets.ensure_assets(Path(__file__).resolve().parent.parent / "assets")
overlay = PetOverlay(asset_dir, debug=True)
overlay.show()

geo = overlay.geometry()
hwnd = int(overlay.winId())
original_cursor = QCursor.pos()
empty_spot = (geo.left() + 5, geo.top() + 5)


def step_setup():
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    overlay.toggle_all_toys()


def step_park_cursor():
    QCursor.setPos(*empty_spot)


def step_check_clickthrough():
    hit = root_window_at(*empty_spot)
    check("empty overlay area is click-through", hit != hwnd, f"(hit {hit:#x})")
    check("WS_EX_TRANSPARENT set when idle", bool(exstyle(hwnd) & WS_EX_TRANSPARENT))
    check("window is topmost", bool(exstyle(hwnd) & WS_EX_TOPMOST))


def step_cursor_onto_pet():
    # Freeze the pet: while the user is idle it orbits the cursor, so a moving
    # target would drift out from under the pointer before we hit-test it.
    overlay._timer.stop()
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    # A translucent window is layered, so Windows hit-tests the *painted*
    # pixels. Without a repaint the window still shows the pet's old frame and
    # the click falls straight through the transparent pixels.
    overlay.repaint()
    QCursor.setPos(*visible_point_on_pet(overlay))
    overlay._update_interactivity(QCursor.pos())
    app.processEvents()


def step_check_pet_clickable():
    hit = root_window_at(*visible_point_on_pet(overlay))
    check("pet itself receives clicks", hit == hwnd, f"(hit {hit:#x})")
    check(
        "WS_EX_TRANSPARENT cleared over pet",
        not (exstyle(hwnd) & WS_EX_TRANSPARENT),
    )
    overlay._timer.start(16)


def step_check_toy_clickable():
    ball = overlay.toys.get("ball")
    if ball is None:
        check("toys are hit-testable", False, "(no ball on screen)")
        return
    QCursor.setPos(int(ball.x), int(ball.y))
    overlay._update_interactivity(QCursor.pos())
    app.processEvents()
    hit = root_window_at(ball.x, ball.y)
    check("toys are hit-testable (draggable)", hit == hwnd, f"(hit {hit:#x})")


def step_send_hotkey():
    QCursor.setPos(*empty_spot)
    overlay.food = None
    send_key(VK_CONTROL)
    send_key(VK_MENU)
    send_key(VK_F)
    send_key(VK_F, True)
    send_key(VK_MENU, True)
    send_key(VK_CONTROL, True)


def step_check_hotkey():
    check("Ctrl+Alt+F global hotkey spawned food", overlay.food is not None)


def _pin_pet_under_cursor():
    """Park the pet and the pointer on the same spot and keep them there.

    The tick loop is stopped so the pet cannot wander (or, while the user is
    idle, orbit away from the cursor) between aiming and clicking.
    """
    overlay._timer.stop()
    overlay.food = None
    overlay.toys.clear()
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    overlay.repaint()  # see note in step_cursor_onto_pet
    QCursor.setPos(*visible_point_on_pet(overlay))
    overlay._update_interactivity(QCursor.pos())
    app.processEvents()


def click_pet(times: int) -> int:
    """Click the pet, confirming each press actually reached the window.

    A synthetic click can be swallowed if it arrives while the window is
    mid-way through toggling its click-through style, which made this check
    flaky on a loaded machine. Re-aim and retry rather than assuming.
    """
    landed = 0
    for _ in range(times):
        for _attempt in range(3):
            before = overlay._click_count
            QCursor.setPos(*visible_point_on_pet(overlay))
            overlay._update_interactivity(QCursor.pos())
            app.processEvents()
            send_click()
            for _ in range(30):  # up to ~150 ms, exits as soon as it lands
                app.processEvents()
                if overlay._click_count > before:
                    break
                time.sleep(0.005)
            if overlay._click_count > before:
                landed += 1
                break
    return landed


def step_single_click():
    _pin_pet_under_cursor()
    overlay.behavior._trick = None
    overlay._click_count = 0
    check("a single click reaches the pet", click_pet(1) == 1)


def step_check_single_click():
    trick = overlay.behavior._trick
    check(
        "single click on the pet performs a trick",
        trick in ("bark", "rollover", "sit", "jump", "spin"),
        f"(trick={trick})",
    )


def step_triple_click():
    _pin_pet_under_cursor()
    globals()["_pos_before_triple"] = overlay.behavior.pos
    overlay._click_count = 0
    landed = click_pet(3)
    check("three clicks register as a burst", landed == 3, f"({landed}/3 landed)")


def step_check_triple_click():
    before = globals().get("_pos_before_triple")
    after = overlay.behavior.pos
    moved = ((after[0] - before[0]) ** 2 + (after[1] - before[1]) ** 2) ** 0.5
    check("triple click teleports the pet away", moved > 150, f"(moved {moved:.0f}px)")
    overlay._timer.start(16)


def step_check_menu():
    menu = overlay.build_menu(overlay)
    check("context menu is populated", len(menu.actions()) > 5,
          f"({len(menu.actions())} actions)")
    menu.deleteLater()


# ---------------------------------------------------------------- the panel --
def screen_pixel(x: int, y: int) -> tuple[int, int, int]:
    """What is actually on the glass at (x, y), composited by Windows.

    ``setWindowOpacity`` on a per-pixel-alpha window is a request to the
    compositor, and there is no API to read the result back - the window is
    layered by ``UpdateLayeredWindow``, so GetLayeredWindowAttributes always
    fails on it. Reading the screen is the only honest check.
    """
    shot = QGuiApplication.primaryScreen().grabWindow(0, x, y, 1, 1).toImage()
    c = shot.pixelColor(0, 0)
    return c.red(), c.green(), c.blue()


def panel_probe_point() -> tuple[int, int]:
    """A spot on the bar's own background, clear of its buttons."""
    return panel.x() + 3, panel.y() + panel.height() // 2


def step_show_panel():
    from lappet.panel import ControlPanel

    globals()["panel"] = ControlPanel(overlay)
    panel.show()
    QCursor.setPos(*empty_spot)  # well clear of the bar
    panel.wake()
    app.processEvents()


def step_check_panel_solid():
    check("panel starts fully opaque", panel.windowOpacity() > 0.99,
          f"(opacity {panel.windowOpacity():.2f})")
    check("panel sits above everything", bool(exstyle(int(panel.winId())) & WS_EX_TOPMOST))
    globals()["_panel_solid_px"] = screen_pixel(*panel_probe_point())


def step_fade_panel():
    panel._idle_timer.timeout.emit()  # stand in for the 10 second wait
    panel._fade.setCurrentTime(panel._fade.duration())
    app.processEvents()


def step_check_panel_faded():
    faded = screen_pixel(*panel_probe_point())
    drift = sum(abs(a - b) for a, b in zip(faded, _panel_solid_px))
    check("the fade shows up on screen, not just in Qt", drift > 12,
          f"(rgb {_panel_solid_px} -> {faded})")
    hit = root_window_at(panel.x() + panel.width() // 2, panel.y() + 4)
    check("a faded panel is still clickable", hit == int(panel.winId()), f"(hit {hit:#x})")


def step_minimise_panel():
    globals()["_panel_width"] = panel.width()
    panel.buttons["collapse"].click()
    app.processEvents()


def step_check_panel_minimised():
    check("minimising shrinks the bar", panel.width() < _panel_width,
          f"({_panel_width} -> {panel.width()}px)")
    # The decision, not the frame: the fade back to full takes ~450 ms, and
    # racing it here only measures how busy the machine is.
    check("minimising wakes it back up", not panel.faded,
          f"(heading for {panel._target_opacity:.2f})")
    check("quit stays reachable on the tab", panel.buttons["quit"].isVisible())
    panel.buttons["collapse"].click()
    app.processEvents()
    check("restoring brings the bar back", panel.width() == _panel_width,
          f"({panel.width()}px)")


def _borrow_pack(key: str) -> None:
    """Unlock a paid pack until the script exits, then put things back."""
    licence = store.licence_path(asset_dir)
    before = licence.read_bytes() if licence.exists() else None
    store.unlock(asset_dir, key)

    def give_it_back() -> None:
        if before is None:
            licence.unlink(missing_ok=True)
        else:
            licence.write_bytes(before)

    atexit.register(give_it_back)


def step_check_pet_gate():
    """A paid pet has to ask for payment rather than just being worn.

    The prompt is a modal dialog, so it is captured instead of shown - this
    script has nobody to click it. The licence file is put back afterwards:
    running the checks must not quietly hand over a pack.
    """
    locked = [c for c in overlay.pet_choices() if c.locked]
    check("a paid pack is listed with its price", bool(locked),
          f"({', '.join(c.offer() for c in locked)})" if locked else "(none here)")
    if not locked:
        return

    was = overlay.pet_key
    asked: list[str] = []
    real, overlay.offer_to_sell = overlay.offer_to_sell, asked.append
    try:
        panel.pets.setCurrentIndex(panel.pet_keys.index(locked[0].key))
        panel.pets.activated.emit(panel.pets.currentIndex())
        app.processEvents()
    finally:
        overlay.offer_to_sell = real
    check("picking a paid pet asks for payment", asked == [locked[0].key], f"({asked})")
    check("a paid pet is not worn without paying", overlay.pet_key == was,
          f"(wearing {overlay.pet_key})")
    check("the dropdown snaps back to the pet on screen",
          panel.pets.currentData() == was, f"(showing {panel.pets.currentData()})")


def step_check_pet_switch():
    choices = overlay.pet_choices()
    check("sprite packs are installed", len(choices) >= 2,
          f"({', '.join(c.key for c in choices)})")
    if len(choices) < 2:
        return
    if len([c for c in choices if not c.locked]) < 2:
        # Only the free pet is unlocked here, so buy one for the duration of
        # the run and hand it back, or there is no swap left to exercise.
        _borrow_pack(next(c.key for c in choices if c.locked))
        choices = overlay.pet_choices()
    first, second = choices[0], choices[1]
    overlay.set_pet(first.key)
    panel.refresh()
    overlay.repaint()
    was = (overlay.pet_key, overlay.pet_size)
    # Drive the real dropdown, including the signal picking an entry emits.
    panel.pets.setCurrentIndex(panel.pet_keys.index(second.key))
    panel.pets.activated.emit(panel.pets.currentIndex())
    overlay.repaint()
    check(
        f"the panel swaps the pet ({first.key} -> {second.key})",
        overlay.pet_key == second.key and overlay.pet_size != was[1],
        f"({was[1]}px -> {overlay.pet_size}px)",
    )
    # Same dance as step_cursor_onto_pet: the overlay is click-through unless
    # the pointer is over the pet, and a layered window hit-tests the pixels it
    # last painted - so the new animal has to be on screen before the test.
    overlay._timer.stop()
    overlay.behavior.nudge_to(geo.center().x(), geo.center().y())
    overlay.repaint()
    QCursor.setPos(*visible_point_on_pet(overlay))
    overlay._update_interactivity(QCursor.pos())
    app.processEvents()


def step_check_new_pet_is_solid():
    hit = root_window_at(*visible_point_on_pet(overlay))
    check("the new pet is drawn and still clickable", hit == hwnd, f"(hit {hit:#x})")
    overlay._timer.start(16)


def finish():
    if "panel" in globals():
        panel._refresh_timer.stop()
        panel.close()
    QCursor.setPos(original_cursor)
    passed = sum(1 for _, ok in results if ok)
    print(f"\n{passed}/{len(results)} live checks passed")
    app.exit(0 if passed == len(results) else 1)


schedule = [
    (400, step_setup),
    (400, step_park_cursor),
    (400, step_check_clickthrough),
    (300, step_cursor_onto_pet),
    (400, step_check_pet_clickable),
    (400, step_check_toy_clickable),
    (300, step_send_hotkey),
    (600, step_check_hotkey),
    # Allow for click retries (~450 ms worst case) plus the 400 ms window the
    # app waits before deciding whether a burst was a single or triple click.
    (300, step_single_click),
    (1200, step_check_single_click),
    (300, step_triple_click),
    (1200, step_check_triple_click),
    (200, step_check_menu),
    (300, step_show_panel),
    (500, step_check_panel_solid),
    (200, step_fade_panel),
    (500, step_check_panel_faded),
    (300, step_minimise_panel),
    (500, step_check_panel_minimised),
    (400, step_check_pet_gate),
    (400, step_check_pet_switch),
    (400, step_check_new_pet_is_solid),
    (400, finish),
]

delay = 600
for wait, fn in schedule:
    delay += wait
    QTimer.singleShot(delay, fn if fn is finish else guarded(fn))

sys.exit(app.exec())

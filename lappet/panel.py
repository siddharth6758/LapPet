"""A control bar docked to the top of the screen.

Everything the right-click menu offers is here as a button, so the pet can be
driven without hunting for it first. The bar is its own always-on-top window,
so it stays clickable while the pet overlay underneath remains click-through.
"""

from __future__ import annotations

from PySide6.QtCore import QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

# Qt's "no maximum" sentinel. PySide6 does not re-export the C++ constant.
QWIDGETSIZE_MAX = (1 << 24) - 1

from . import animation
from . import config as C
from . import platform_support as plat
from . import store

# Palette, picked to sit with the pet's own colours.
BG = "#1E2130"
BG_EDGE = "#333A52"
TEXT = "#D7DCE8"
TEXT_DIM = "#8A93AB"
BTN = "#2A2F42"
BTN_HOVER = "#3B4260"
ACCENT = "#F5A65B"
ACCENT_TEXT = "#241A0E"
DANGER = "#C4565B"

STYLE = f"""
QWidget#panelRoot {{
    background: {BG};
    border: 2px solid {BG_EDGE};
    border-top: none;
    border-bottom-left-radius: 10px;
    border-bottom-right-radius: 10px;
}}
QLabel {{ color: {TEXT}; font-size: 11px; }}
QLabel#status {{ color: {TEXT}; font-weight: bold; }}
QLabel#detail {{ color: {TEXT_DIM}; font-size: 10px; }}
QLabel#sep {{ color: {BG_EDGE}; font-size: 15px; }}
QPushButton {{
    background: {BTN};
    color: {TEXT};
    border: 1px solid {BG_EDGE};
    border-radius: 5px;
    padding: 4px 9px;
    font-size: 11px;
}}
QPushButton:hover {{ background: {BTN_HOVER}; }}
QPushButton:pressed {{ background: {ACCENT}; color: {ACCENT_TEXT}; }}
QPushButton:checked {{
    background: {ACCENT};
    color: {ACCENT_TEXT};
    border: 1px solid {ACCENT};
    font-weight: bold;
}}
QPushButton:disabled {{ color: #5A6178; background: #23273606; }}
QPushButton#quit:hover {{ background: {DANGER}; color: white; }}
QComboBox {{
    background: {BTN};
    color: {TEXT};
    border: 1px solid {BG_EDGE};
    border-radius: 5px;
    padding: 2px 6px;
    font-size: 11px;
    min-width: 82px;
}}
QComboBox:hover {{ background: {BTN_HOVER}; }}
/* The arrow is painted in PetSelect.paintEvent, not here: Qt's ::down-arrow
   only takes an image, and the CSS border-triangle trick renders as a box. */
QComboBox::drop-down {{ border: none; width: 14px; }}
QComboBox::down-arrow {{ image: none; }}
QComboBox QAbstractItemView {{
    background: {BG};
    color: {TEXT};
    border: 1px solid {BG_EDGE};
    outline: none;
    padding: 3px;
    selection-background-color: {ACCENT};
    selection-color: {ACCENT_TEXT};
}}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 4px; }}
"""


class Meter(QWidget):
    """A chunky two-tone bar for energy and hunger."""

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.value = 1.0
        self.color = QColor(color)
        self.setFixedSize(54, 8)

    def set_value(self, value: float) -> None:
        value = max(0.0, min(1.0, value))
        if abs(value - self.value) > 0.005:
            self.value = value
            self.update()

    def paintEvent(self, event) -> None:  # noqa: D102
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BTN))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 3, 3)
        if self.value > 0:
            p.setBrush(self.color)
            w = max(3.0, self.width() * self.value)
            p.drawRoundedRect(QRectF(0, 0, w, self.height()), 3, 3)
        p.end()


class PetSelect(QComboBox):
    """The pet dropdown, with a caret drawn to match the pixel art.

    Qt's ``::down-arrow`` stylesheet property only accepts an image, and the
    usual CSS border-triangle renders as a plain box - so the caret is stepped
    out of square blocks here instead, on the same grid as the sprites.
    """

    def paintEvent(self, event) -> None:  # noqa: D102
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TEXT_DIM))
        block = 2
        x = self.width() - 13
        y = self.height() // 2 - block
        for step in range(3):
            p.drawRect(
                x + step * block, y + step * block,
                (3 - step) * 2 * block, block,
            )
        p.end()


class ControlPanel(QWidget):
    """The top bar. Reports its own height so the pet can avoid running under it."""

    height_changed = Signal(int)

    def __init__(self, overlay, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.overlay = overlay
        self.buttons: dict[str, QPushButton] = {}
        self.collapsed = False
        self._target_opacity = 1.0

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setStyleSheet(STYLE)

        self._build()
        self._reposition()

        # The bar fades out when it is left alone, so it stops competing with
        # whatever the user is actually looking at.
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(int(C.PANEL_FADE_SECONDS * 1000))
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.setInterval(int(C.PANEL_FADE_AFTER * 1000))
        self._idle_timer.timeout.connect(self._fade_out)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self.refresh)
        self._refresh_timer.start(250)
        self.refresh()
        self.wake()

        for screen in QGuiApplication.screens():
            screen.availableGeometryChanged.connect(lambda *_: self._reposition())

    # -------------------------------------------------------------- layout --
    def _button(self, key: str, text: str, tip: str, slot, checkable=False) -> QPushButton:
        b = QPushButton(text, self)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)  # never steal the keyboard
        b.clicked.connect(slot)
        b.clicked.connect(lambda *_: self.wake())
        self.buttons[key] = b
        return b

    def _separator(self) -> QLabel:
        sep = QLabel("|", self)
        sep.setObjectName("sep")
        return sep

    def _build(self) -> None:
        root = QFrame(self)
        root.setObjectName("panelRoot")
        self._root = root

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(root)

        row = QHBoxLayout(root)
        row.setContentsMargins(10, 6, 10, 7)
        row.setSpacing(6)

        # --- identity + vitals -------------------------------------------
        self.icon = QLabel(self)
        self.icon.setFixedSize(28, 28)
        self.icon.setScaledContents(True)
        row.addWidget(self.icon)

        vitals = QWidget(self)
        vcol = QHBoxLayout(vitals)
        vcol.setContentsMargins(0, 0, 0, 0)
        vcol.setSpacing(6)

        self.status = QLabel("...", self)
        self.status.setObjectName("status")
        self.status.setMinimumWidth(96)
        vcol.addWidget(self.status)

        self.energy = Meter("#79C7A0", self)
        self.energy.setToolTip("Energy")
        self.hunger = Meter("#E2A05A", self)
        self.hunger.setToolTip("Hunger: full bar means a meal is due")
        bars = QWidget(self)
        bcol = QHBoxLayout(bars)
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(4)
        bcol.addWidget(QLabel("E", self))
        bcol.addWidget(self.energy)
        bcol.addWidget(QLabel("H", self))
        bcol.addWidget(self.hunger)
        vcol.addWidget(bars)
        self._vitals = vitals
        row.addWidget(vitals)

        self._seps: list[QLabel] = []
        groups = (self._pets(), self._care(), self._toys(), self._tricks(), self._extras())
        for widget_group in groups:
            if not widget_group:
                continue  # no separator for a group with nothing in it
            sep = self._separator()
            self._seps.append(sep)
            row.addWidget(sep)
            for w in widget_group:
                row.addWidget(w)

        row.addStretch(1)

        # --- window controls ---------------------------------------------
        collapse = self._button(
            "collapse", "▴", "Minimise the panel", self.toggle_collapsed
        )
        collapse.setFixedWidth(26)
        row.addWidget(collapse)
        quit_btn = self._button("quit", "×", "Quit LapPet", self.overlay.quit_requested.emit)
        quit_btn.setObjectName("quit")
        quit_btn.setFixedWidth(26)
        row.addWidget(quit_btn)

        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def _pets(self) -> list[QWidget]:
        """A dropdown of the installed sprite packs; nothing if there are none.

        A dropdown rather than a button each: the pets are mutually exclusive
        and the list grows with whatever is dropped into ``assets/packs``, so a
        row of buttons would push the rest of the bar off a narrow screen.
        """
        choices = self.overlay.pet_choices()
        self.pet_keys = [c.key for c in choices]
        if not choices:
            self.pets = None
            return []

        box = PetSelect(self)
        box.setToolTip("Which animal to be")
        box.setCursor(Qt.PointingHandCursor)
        box.setFocusPolicy(Qt.NoFocus)
        box.setIconSize(QSize(20, 20))
        for choice in choices:
            pixmap = self.overlay.pet_icon(choice.key)
            box.addItem(QIcon(pixmap) if pixmap else QIcon(), choice.offer(), choice.key)
            if choice.locked:
                box.setItemData(
                    box.count() - 1,
                    f"{choice.label} is a paid pet — {store.price(choice.key)}",
                    Qt.ToolTipRole,
                )
        box.activated.connect(self._choose_pet)
        self.pets = box
        return [box]

    def _choose_pet(self, index: int) -> None:
        if not self.overlay.choose_pet(self.pets.itemData(index)):
            # Refused: a paid pet, or the one already on screen. Either way the
            # box has to go back to whatever is actually out there, or it sits
            # naming a pet that is not, which reads as one that failed to load.
            self._show_pet(self.overlay.pet_key)
        self.icon.clear()  # the cached tab icon is the old animal
        self.refresh()
        self.wake()

    def _show_pet(self, key: str | None) -> None:
        """Point the dropdown at `key` without re-firing the swap.

        The pet may have been changed from the tray menu, or not changed at
        all; echoing either back would be a pointless second swap.
        """
        index = self.pet_keys.index(key) if key in self.pet_keys else -1
        if index == self.pets.currentIndex():
            return
        blocked = self.pets.blockSignals(True)
        self.pets.setCurrentIndex(index)
        self.pets.blockSignals(blocked)

    def _care(self) -> list[QWidget]:
        return [
            self._button("feed", "Feed", "Put out a bowl (Ctrl+Alt+F)", self.overlay.feed),
            self._button("nap", "Nap", "Send the pet for a 15 minute nap", self._toggle_nap),
        ]

    def _toys(self) -> list[QWidget]:
        return [
            self._button("ball", "Ball", "Toggle the ball (Ctrl+Alt+T for both)",
                         lambda: self.overlay.toggle_toy("ball"), checkable=True),
            self._button("bone", "Bone", "Toggle the bone",
                         lambda: self.overlay.toggle_toy("bone"), checkable=True),
        ]

    def _tricks(self) -> list[QWidget]:
        labels = {"bark": "Bark", "rollover": "Roll", "sit": "Sit",
                  "jump": "Jump", "spin": "Spin"}
        return [
            self._button(f"trick_{t}", labels[t], f"Make the pet {labels[t].lower()}",
                         lambda _c=False, t=t: self.overlay.behavior.do_trick(t))
            for t in C.TRICKS
        ]

    def _extras(self) -> list[QWidget]:
        return [
            self._button("move", "Move", "Send the pet somewhere else",
                         self.overlay.behavior.teleport_away),
            self._button("debug", "Debug", "Show the state overlay",
                         self._toggle_debug, checkable=True),
        ]

    # ------------------------------------------------------------- actions --
    def _toggle_nap(self) -> None:
        if self.overlay.state.sleeping:
            self.overlay.wake_up()
        else:
            self.overlay.force_sleep()

    def _toggle_debug(self, checked: bool) -> None:
        self.overlay.debug = checked

    def toggle_collapsed(self) -> None:
        """Minimise the bar down to a small tab, or restore it.

        Quit stays on the tab: the minimised bar is meant to be forgettable,
        and hunting for a way out of a forgotten window is not a nice surprise.
        """
        self.collapsed = not self.collapsed
        hidden_keys = (
            {"feed", "nap", "ball", "bone", "move", "debug"}
            | {f"trick_{t}" for t in C.TRICKS}
        )
        for key, button in self.buttons.items():
            if key in hidden_keys:
                button.setVisible(not self.collapsed)
        if self.pets is not None:
            self.pets.setVisible(not self.collapsed)
        self._vitals.setVisible(not self.collapsed)
        for sep in self._seps:
            sep.setVisible(not self.collapsed)
        self.buttons["collapse"].setText("▾" if self.collapsed else "▴")
        self.buttons["collapse"].setToolTip(
            "Restore the panel" if self.collapsed else "Minimise the panel"
        )
        self.adjustSize()
        self._reposition()
        self.wake()

    # --------------------------------------------------------------- fading --
    def wake(self) -> None:
        """Bring the bar back to full strength and restart the idle countdown."""
        self._fade_to(1.0)
        self._idle_timer.start()

    def _fade_out(self) -> None:
        if self._under_cursor():
            self.wake()  # still being used - give it another full interval
            return
        self._fade_to(C.PANEL_FADE_OPACITY)

    def _fade_to(self, target: float) -> None:
        """Animate towards `target`, ignoring a repeat of where we are headed.

        `refresh` calls `wake` four times a second while the cursor is over the
        bar, and restarting the animation each time would freeze it part-way.
        """
        if abs(self._target_opacity - target) < 1e-3:
            return
        self._target_opacity = target
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(target)
        self._fade.start()

    @property
    def faded(self) -> bool:
        return self._target_opacity < 1.0

    def _under_cursor(self) -> bool:
        """Is the pointer on the bar?

        Polled rather than driven by enter/leave events: the bar is wall-to-wall
        child widgets, and each one entered and left would otherwise have to
        forward the news to the parent itself.
        """
        return self.isVisible() and self.frameGeometry().contains(QCursor.pos())

    def enterEvent(self, event) -> None:  # noqa: D102
        super().enterEvent(event)
        self.wake()

    def mousePressEvent(self, event) -> None:  # noqa: D102
        super().mousePressEvent(event)
        self.wake()

    # -------------------------------------------------------------- state --
    def refresh(self) -> None:
        if self._under_cursor():
            self.wake()

        st = self.overlay.state
        self.status.setText(st.mood.value.title())
        self.status.setToolTip(st.status_line())
        self.energy.set_value(st.energy / C.ENERGY_MAX)
        self.hunger.set_value(st.hunger_fraction)

        self.buttons["feed"].setEnabled(self.overlay.food is None)
        self.buttons["nap"].setText("Wake" if st.sleeping else "Nap")
        self.buttons["ball"].setChecked("ball" in self.overlay.toys)
        self.buttons["bone"].setChecked("bone" in self.overlay.toys)
        self.buttons["debug"].setChecked(self.overlay.debug)

        if self.pets is not None:
            self._show_pet(self.overlay.pet_key)

        if self.icon.pixmap() is None or self.icon.pixmap().isNull():
            pm = self.overlay.sprites.pixmap(
                self._icon_name(), 28, self.devicePixelRatioF()
            )
            if pm is not None:
                self.icon.setPixmap(pm)

    def _icon_name(self) -> str:
        return animation.sprite_name("idle", 0)

    # ----------------------------------------------------------- placement --
    def _reposition(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()

        # Drop the previous width constraint first, or sizeHint() would still
        # report the old width and the panel could never shrink when collapsed.
        self.setMinimumWidth(0)
        self.setMaximumWidth(QWIDGETSIZE_MAX)
        self.adjustSize()

        w = min(self.sizeHint().width(), geo.width())
        self.setFixedWidth(w)
        self.move(geo.x() + (geo.width() - w) // 2, geo.y())
        self.height_changed.emit(self.height())

    def reserved_height(self) -> int:
        """How much of the top of the screen the pet should keep clear of."""
        return self.height() + 4 if self.isVisible() else 0

    def showEvent(self, event) -> None:  # noqa: D102
        super().showEvent(event)
        hwnd = int(self.winId())
        plat.make_noactivate(hwnd)
        plat.bump_topmost(hwnd)
        self._reposition()
        self.wake()

    def icon_for_tray(self) -> QIcon:
        pm: QPixmap | None = self.overlay.sprites.pixmap(self._icon_name(), 64, 1.0)
        return QIcon(pm) if pm is not None else QIcon()

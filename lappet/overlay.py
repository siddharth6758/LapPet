"""The transparent, always-on-top overlay that the pet lives in.

The window spans the primary screen's *work area* (so "bottom right" really
means just above the taskbar). It is click-through everywhere except the few
pixels occupied by the pet, the toys and the food bowl.
"""

from __future__ import annotations

import math
import random
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import QMenu, QMessageBox, QWidget

from . import animation
from . import config as C
from . import petpacks
from . import platform_support as plat
from . import sprites
from . import store
from .behavior import Behavior, Mode, Toy, World
from .state import PetState

EAT_DURATION = 2.5
HOTKEY_FEED = 1
HOTKEY_TOYS = 2

# Rows in the debug HUD. Needed to size its box before the text is built, so
# the window mask can be told to let it through; asserted against the real
# count when it is painted.
DEBUG_LINES = 6


class PetOverlay(QWidget):
    """Renders the pet and turns raw mouse input into pet interactions."""

    quit_requested = Signal()
    status_changed = Signal(str)

    def __init__(
        self,
        asset_dir: Path,
        time_scale: float = 1.0,
        debug: bool = False,
        rng: random.Random | None = None,
    ) -> None:
        super().__init__(None)
        self.rng = rng or random.Random()
        self.time_scale = max(0.01, time_scale)
        self.debug = debug

        self.setWindowTitle("LapPet")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_AlwaysStackOnTop, True)
        self.setMouseTracking(True)

        self.asset_dir = asset_dir
        self.pet_key: str | None = None
        # The pack directory is searched first and the asset root second, so a
        # pack only has to supply the animal - the props are shared.
        self.sprites = sprites.SpriteCache(asset_dir, fallback=asset_dir)
        self.state = PetState()

        self.pet_size = self._measure_pet_size()
        self._top_reserved = 0

        self._apply_screen_geometry()
        self.behavior = Behavior(self.state, self._bounds(), rng=self.rng)
        self.behavior.pet_size = float(self.pet_size)

        self.toys: dict[str, Toy] = {}
        self.food: Toy | None = None

        self._drag: tuple[str, float, float] | None = None
        self._click_count = 0
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(int(C.MULTI_CLICK_WINDOW * 1000))
        self._click_timer.timeout.connect(self._resolve_clicks)

        self._menu_open = False
        self._click_through = None  # tri-state: unknown / True / False
        self._mask_region: QRegion | None = None
        self._fallback_cursor = QCursor.pos()
        self._fallback_idle_since = time.monotonic()
        self._last_frame = time.monotonic()
        self._fps = 0.0
        self._last_status = ""

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._timer.start(max(1, int(1000 / C.FPS)))

        self._topmost_timer = QTimer(self)
        self._topmost_timer.timeout.connect(self._reassert_topmost)
        self._topmost_timer.start(3000)

        for screen in QGuiApplication.screens():
            screen.availableGeometryChanged.connect(self._on_screen_changed)

    def _measure_pet_size(self) -> int:
        """Render the pet at a whole multiple of whatever art is installed.

        The built-in 32px frames come out at 96. A dropped-in sprite pack with,
        say, 60px frames renders at 120 rather than being squeezed into 96 and
        losing its crisp edges.
        """
        art = self.sprites.art_size(animation.sprite_name("idle", 0))
        if art <= 0:
            return C.PET_SIZE
        return art * max(1, round(C.PET_TARGET_SIZE / art))

    # ---------------------------------------------------------- sprite pack --
    def set_pet(self, key: str | None) -> bool:
        """Swap which animal is on screen. Everything else carries on.

        Mood, energy, hunger and position all belong to the pet rather than to
        its artwork, so none of them are reset - the new pet picks up exactly
        where the old one left off.
        """
        key = petpacks.resolve_key(self.asset_dir, key)
        if key == self.pet_key:
            return False
        directory = (
            petpacks.pack_dir(self.asset_dir, key) if key else self.asset_dir
        )
        self.pet_key = key
        self.sprites.set_dir(directory)
        self.pet_size = self._measure_pet_size()
        self.behavior.pet_size = float(self.pet_size)
        self._mask_region = None  # the hitbox is sized from the pet
        self.update()
        return True

    def choose_pet(self, key: str) -> bool:
        """Wear a pet, or ask to be paid for it. What a click on one means.

        :meth:`set_pet` is the plain swap and refuses a locked pack silently,
        because it is also what the command line and the startup path go
        through. This is the version with a person in front of it.
        """
        if store.is_unlocked(self.asset_dir, key):
            return self.set_pet(key)
        self.offer_to_sell(key)
        return False

    def offer_to_sell(self, key: str) -> None:
        """Explain that this one is paid for, and where to go and pay."""
        label = next(
            (c.label for c in self.pet_choices() if c.key == key), key.title()
        )
        box = QMessageBox(self)
        box.setWindowTitle("LapPet")
        box.setIcon(QMessageBox.Information)
        box.setText(f"{label} is a paid pet.")
        box.setInformativeText(
            f"{label} costs {store.price(key)}. Buying it unlocks the pack for "
            f"this computer; the free pet carries on working either way."
        )
        buy = box.addButton("Buy…", QMessageBox.AcceptRole)
        box.addButton("Not now", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is buy:
            QDesktopServices.openUrl(QUrl(store.BUY_URL))

    def pet_choices(self) -> list[petpacks.PetChoice]:
        return petpacks.installed(self.asset_dir)

    def pet_icon(self, key: str, size: int = 22) -> QPixmap | None:
        """One pack's idle frame, for listing the pets to choose between.

        Loaded through its own cache so asking does not disturb the artwork the
        pet on screen is currently drawn from.
        """
        cache = sprites.SpriteCache(
            petpacks.pack_dir(self.asset_dir, key), fallback=self.asset_dir
        )
        return cache.pixmap(animation.sprite_name("idle", 0), size, 1.0)

    # ------------------------------------------------------------ geometry --
    def _apply_screen_geometry(self) -> None:
        screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        self.setGeometry(geo)
        self._geo = geo

    def _bounds(self) -> tuple[float, float, float, float]:
        """The area the pet may roam, minus anything reserved at the top."""
        g = self._geo
        top = min(self._top_reserved, g.height() * 0.4)
        return (
            float(g.x()),
            float(g.y() + top),
            float(g.width()),
            float(g.height() - top),
        )

    def set_top_reserved(self, pixels: int) -> None:
        """Keep the pet out from under the control panel."""
        pixels = max(0, int(pixels))
        if pixels != self._top_reserved:
            self._top_reserved = pixels
            self.behavior.set_bounds(self._bounds())

    def _on_screen_changed(self, *_args) -> None:
        self._apply_screen_geometry()
        self.behavior.set_bounds(self._bounds())
        for toy in self.toys.values():
            toy.x = min(max(toy.x, self._geo.left() + 30), self._geo.right() - 30)
            toy.y = min(max(toy.y, self._geo.top() + 30), self._geo.bottom() - 30)

    def _to_local(self, gx: float, gy: float) -> tuple[float, float]:
        return gx - self._geo.x(), gy - self._geo.y()

    # -------------------------------------------------------- native hooks --
    def showEvent(self, event) -> None:  # noqa: D102
        super().showEvent(event)
        hwnd = int(self.winId())
        plat.make_noactivate(hwnd)
        plat.bump_topmost(hwnd)
        plat.register_hotkey(hwnd, HOTKEY_FEED, plat.FEED_HOTKEY_MODS, plat.VK_F)
        plat.register_hotkey(hwnd, HOTKEY_TOYS, plat.FEED_HOTKEY_MODS, plat.VK_T)

    def closeEvent(self, event) -> None:  # noqa: D102
        hwnd = int(self.winId())
        plat.unregister_hotkey(hwnd, HOTKEY_FEED)
        plat.unregister_hotkey(hwnd, HOTKEY_TOYS)
        super().closeEvent(event)

    def nativeEvent(self, event_type, message):  # noqa: D102
        hotkey = plat.hotkey_id_from_message(int(message))
        if hotkey == HOTKEY_FEED:
            self.feed()
            return True, 0
        if hotkey == HOTKEY_TOYS:
            self.toggle_all_toys()
            return True, 0
        return super().nativeEvent(event_type, message)

    def _reassert_topmost(self) -> None:
        plat.bump_topmost(int(self.winId()))

    # ------------------------------------------------------------ main loop --
    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.1, now - self._last_frame)  # clamp after a stall
        self._last_frame = now
        if dt <= 0:
            return
        self._fps = self._fps * 0.9 + (1.0 / dt) * 0.1

        cursor = QCursor.pos()
        world = World(
            bounds=self._bounds(),
            cursor=(float(cursor.x()), float(cursor.y())),
            idle_seconds=self._idle_seconds(cursor),
            toys=list(self.toys.values()),
            food=self.food,
        )

        activity = self.behavior.update(dt, world)
        self.state.tick(dt * self.time_scale, activity)

        if self.food is not None and self.behavior.mode is Mode.EAT:
            if self.behavior.eat_progress >= EAT_DURATION:
                self.food = None
                self.state.feed()
                self.behavior.do_trick("jump")

        self._update_interactivity(cursor)
        self._emit_status()
        self.update()

    def _idle_seconds(self, cursor: QPoint) -> float:
        system = plat.system_idle_seconds()
        if system is not None:
            return system
        # Portable fallback: watch the cursor ourselves.
        if cursor != self._fallback_cursor:
            self._fallback_cursor = cursor
            self._fallback_idle_since = time.monotonic()
        return time.monotonic() - self._fallback_idle_since

    def _emit_status(self) -> None:
        line = self.state.status_line()
        if line != self._last_status:
            self._last_status = line
            self.status_changed.emit(line)

    # ------------------------------------------------------- hit  regions --
    def _pet_rect(self) -> QRectF:
        x, y = self.behavior.pos
        s = self.pet_size + C.HITBOX_PAD * 2
        return QRectF(x - s / 2, y - s / 2, s, s)

    def _prop_rect(self, toy: Toy, size: int) -> QRectF:
        s = size + C.HITBOX_PAD * 2
        return QRectF(toy.x - s / 2, toy.y - s / 2, s, s)

    def _hotspots(self) -> list[QRectF]:
        spots = [self._pet_rect()]
        spots += [self._prop_rect(t, C.TOY_SIZE) for t in self.toys.values()]
        if self.food is not None:
            spots.append(self._prop_rect(self.food, C.FOOD_SIZE))
        return spots

    def _update_interactivity(self, cursor: QPoint) -> None:
        """Keep the window click-through except where something is clickable."""
        interactive = self._menu_open or self._drag is not None
        if not interactive:
            cx, cy = float(cursor.x()), float(cursor.y())
            interactive = any(r.contains(cx, cy) for r in self._hotspots())

        if plat.IS_WINDOWS:
            if interactive is not self._click_through:
                plat.set_click_through(int(self.winId()), not interactive)
                self._click_through = interactive
            return

        # Portable fallback: shape the window so only hotspots receive input.
        # A mask clips painting as well as input, so anything that has to stay
        # visible must be in it even though nothing there is clickable.
        region = QRegion()
        for r in self._hotspots():
            local = r.translated(-self._geo.x(), -self._geo.y()).toAlignedRect()
            region = region.united(QRegion(local.adjusted(-24, -40, 24, 12)))
        if self.debug:
            region = region.united(QRegion(self._debug_rect().toAlignedRect()))
        if self._menu_open:
            region = QRegion(self.rect())
        if self._mask_region is None or region != self._mask_region:
            self.setMask(region)
            self._mask_region = region

    # ----------------------------------------------------------- rendering --
    def paintEvent(self, event) -> None:  # noqa: D102
        p = QPainter(self)
        try:
            self.render_frame(p, self.devicePixelRatioF())
        finally:
            p.end()

    def render_frame(self, p: QPainter, dpr: float = 1.0) -> None:
        """Draw one frame. Split out of paintEvent so tests can call it and
        actually see exceptions — Qt swallows anything raised inside a
        paintEvent override."""
        p.setRenderHint(QPainter.Antialiasing, True)
        # Never smooth the sprites: the art is already upscaled by a whole
        # number and interpolating it here would undo the pixelation.
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)

        for name, toy in self.toys.items():
            self._paint_prop(p, dpr, name, toy.x, toy.y, C.TOY_SIZE)

        if self.food is not None:
            self._paint_prop(p, dpr, "food", self.food.x, self.food.y, C.FOOD_SIZE)

        self._paint_pet(p, dpr)

        if self.debug:
            self._paint_debug(p)

    def _paint_prop(
        self, p: QPainter, dpr: float, name: str, gx: float, gy: float, size: int
    ) -> None:
        grid = self.sprites.scale_for(name, size, dpr)
        lx, ly = self._to_local(gx, gy)
        lx, ly = sprites.snap(lx, grid), sprites.snap(ly, grid)
        sprites.draw_shadow(p, lx, ly + size * 0.42, size, 0, grid)
        sprites.draw_centered(p, self.sprites.pixmap(name, size, dpr), lx, ly, size)

    def _paint_pet(self, p: QPainter, dpr: float) -> None:
        v = self.behavior.visual()
        name = animation.sprite_name(v.pose, v.frame)
        grid = self.sprites.scale_for(name, self.pet_size, dpr)

        # Snap to the art's pixel grid so the sprite never lands on a half
        # pixel, which would make the upscaled blocks shimmer as it moves.
        lx, ly = self._to_local(*self.behavior.pos)
        lx, ly = sprites.snap(lx, grid), sprites.snap(ly, grid)
        bob = sprites.snap(v.bob, grid)

        sprites.draw_shadow(
            p, lx, ly + self.pet_size * 0.40, self.pet_size * 0.8, -bob, grid
        )

        p.save()
        p.translate(lx, ly + bob)
        p.scale(v.facing, 1)  # whole-number mirror only; never rotate or squash
        sprites.draw_centered(
            p, self.sprites.pixmap(name, self.pet_size, dpr), 0, 0, self.pet_size
        )
        p.restore()

        if v.emote:
            sprites.draw_emote(
                p, v.emote, lx + 8 * grid, ly + bob - self.pet_size * 0.45,
                time.monotonic(), grid,
            )

        if self.state.is_hungry and not self.state.sleeping and self.food is None:
            self._paint_hunger_pip(p, lx, ly, grid)

    def _paint_hunger_pip(self, p: QPainter, lx: float, ly: float, grid: int) -> None:
        """Small bowl icon so the user knows a meal is due."""
        size = C.PIP_SIZE
        y = sprites.snap(ly - self.pet_size * 0.62, grid)
        p.setOpacity(0.55 + 0.45 * abs(math.sin(time.monotonic() * 2.0)))
        sprites.draw_centered(p, self.sprites.pixmap("food", size, 1.0), lx, y, size)
        p.setOpacity(1.0)

    def _debug_rect(self) -> QRectF:
        """Where the HUD sits, in local coordinates.

        Shared with the window mask: on platforms without click-through the
        window is shaped to the hotspots, and a mask clips painting as well as
        input, so the HUD has to be let through explicitly or it never appears.
        """
        top = 10 + self._top_reserved
        return QRectF(10, top, 340, 18 * DEBUG_LINES + 14)

    def _paint_debug(self, p: QPainter) -> None:
        lines = [
            f"fps {self._fps:4.1f}   scale x{self.time_scale:g}",
            f"mode {self.behavior.mode.value}  pose {self.behavior.visual().pose}",
            f"pos ({self.behavior.x:.0f}, {self.behavior.y:.0f})",
            self.state.status_line(),
            f"toys {list(self.toys)}  food {'yes' if self.food else 'no'}",
            f"click-through {self._click_through is False}",
        ]
        assert len(lines) == DEBUG_LINES, "DEBUG_LINES is out of step with the HUD"
        p.setFont(QFont("Consolas", 10))
        # Sit below anything reserved at the top, so the control panel does not
        # cover the HUD on a narrow screen.
        box = self._debug_rect()
        top = box.y()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(box, 8, 8)
        p.setPen(QColor(180, 240, 200))
        for i, line in enumerate(lines):
            p.drawText(
                QRectF(20, top + 8 + i * 18, 320, 18),
                Qt.AlignLeft | Qt.AlignVCenter,
                line,
            )

    # --------------------------------------------------------- mouse input --
    def _prop_at(self, gx: float, gy: float) -> str | None:
        for name, toy in self.toys.items():
            if self._prop_rect(toy, C.TOY_SIZE).contains(gx, gy):
                return name
        return None

    def mousePressEvent(self, event) -> None:  # noqa: D102
        g = event.globalPosition()
        gx, gy = g.x(), g.y()

        if event.button() == Qt.RightButton:
            self._show_menu(QPoint(int(gx), int(gy)))
            event.accept()
            return

        if event.button() != Qt.LeftButton:
            event.ignore()
            return

        name = self._prop_at(gx, gy)
        if name is not None:
            toy = self.toys[name]
            self._drag = (name, gx - toy.x, gy - toy.y)
            event.accept()
            return

        if self._pet_rect().contains(gx, gy):
            self._click_count += 1
            self._click_timer.start()
            event.accept()
            return
        event.ignore()

    def mouseMoveEvent(self, event) -> None:  # noqa: D102
        if self._drag is None:
            return
        name, ox, oy = self._drag
        toy = self.toys.get(name)
        if toy is None:
            self._drag = None
            return
        g = event.globalPosition()
        toy.x = min(max(g.x() - ox, self._geo.left() + 20.0), self._geo.right() - 20.0)
        toy.y = min(max(g.y() - oy, self._geo.top() + 20.0), self._geo.bottom() - 20.0)
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: D102
        if self._drag is not None:
            self._drag = None
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        """Qt swallows the second press of a double click — count it manually."""
        if event.button() == Qt.LeftButton and self._pet_rect().contains(
            event.globalPosition().x(), event.globalPosition().y()
        ):
            self._click_count += 1
            self._click_timer.start()
            event.accept()

    def _resolve_clicks(self) -> None:
        count, self._click_count = self._click_count, 0
        if count >= C.TRIPLE_CLICK_COUNT:
            self.behavior.teleport_away()
        elif count > 0:
            self.behavior.do_trick()

    # ------------------------------------------------------------- actions --
    def feed(self) -> None:
        """Drop a bowl of food; the pet runs over and eats it."""
        if self.food is not None:
            return
        self.state.wake()
        px, py = self.behavior.pos
        for _ in range(24):
            x = self.rng.uniform(self._geo.left() + 60, self._geo.right() - 60)
            y = self.rng.uniform(self._geo.top() + 60, self._geo.bottom() - 60)
            if math.dist((x, y), (px, py)) > 120:
                break
        self.food = Toy("food", x, y)

    def toggle_toy(self, kind: str) -> None:
        if kind in self.toys:
            del self.toys[kind]
            return
        px, py = self.behavior.pos
        for _ in range(24):
            x = self.rng.uniform(self._geo.left() + 60, self._geo.right() - 60)
            y = self.rng.uniform(self._geo.top() + 60, self._geo.bottom() - 60)
            if math.dist((x, y), (px, py)) > 140:
                break
        self.toys[kind] = Toy(kind, x, y)

    def toggle_all_toys(self) -> None:
        if self.toys:
            self.toys.clear()
        else:
            self.toggle_toy("ball")
            self.toggle_toy("bone")

    def force_sleep(self) -> None:
        self.state.energy = min(self.state.energy, C.ENERGY_SLEEP_THRESHOLD - 1)

    def wake_up(self) -> None:
        self.state.sleeping = False
        self.state.sleep_remaining = 0.0
        self.state.energy = max(self.state.energy, C.ENERGY_WAKE_VALUE)

    def make_hungry(self) -> None:
        """Debug helper: jump the clock to the sad threshold."""
        self.state.time_since_fed = C.SAD_AFTER

    # ---------------------------------------------------------------- menu --
    def build_menu(self, parent: QWidget | None = None) -> QMenu:
        # Default to parenting on the overlay: an unparented QMenu is owned by
        # Python alone, so a caller that does not hold on to it has its actions
        # deleted out from under it straight away.
        menu = QMenu(parent if parent is not None else self)
        self.populate_menu(menu)
        return menu

    def populate_menu(self, menu: QMenu) -> None:
        """Fill (or refill) a menu with the current interaction options."""
        for child in menu.findChildren(QMenu):
            child.deleteLater()
        menu.clear()

        header = menu.addAction(self.state.status_line())
        header.setEnabled(False)
        menu.addSeparator()

        feed = menu.addAction("Feed  (Ctrl+Alt+F)")
        feed.triggered.connect(self.feed)
        feed.setEnabled(self.food is None)

        toys = menu.addMenu("Toys  (Ctrl+Alt+T)")
        for kind, label in (("ball", "Ball"), ("bone", "Bone")):
            act = QAction(label, toys)
            act.setCheckable(True)
            act.setChecked(kind in self.toys)
            act.triggered.connect(lambda _checked, k=kind: self.toggle_toy(k))
            toys.addAction(act)

        tricks = menu.addMenu("Do a trick")
        group = QActionGroup(tricks)
        for trick in C.TRICKS:
            act = QAction(trick.replace("rollover", "roll over").title(), group)
            act.triggered.connect(lambda _c, t=trick: self.behavior.do_trick(t))
            tricks.addAction(act)

        choices = self.pet_choices()
        if len(choices) > 1:
            pets = menu.addMenu("Be a...")
            pet_group = QActionGroup(pets)
            for choice in choices:
                act = QAction(choice.offer(), pet_group)
                act.setCheckable(True)
                act.setChecked(choice.key == self.pet_key)
                act.triggered.connect(lambda _c, k=choice.key: self.choose_pet(k))
                pets.addAction(act)

        menu.addSeparator()
        menu.addAction("Move somewhere else").triggered.connect(
            self.behavior.teleport_away
        )
        if self.state.sleeping:
            menu.addAction("Wake up").triggered.connect(self.wake_up)
        else:
            menu.addAction("Nap now (15 min)").triggered.connect(self.force_sleep)

        menu.addSeparator()
        dbg = QAction("Debug overlay", menu)
        dbg.setCheckable(True)
        dbg.setChecked(self.debug)
        dbg.triggered.connect(self._toggle_debug)
        menu.addAction(dbg)

        menu.addSeparator()
        menu.addAction("Quit LapPet").triggered.connect(self.quit_requested.emit)

    def _toggle_debug(self, checked: bool) -> None:
        self.debug = checked

    def _show_menu(self, at: QPoint) -> None:
        self._menu_open = True
        menu = self.build_menu(self)
        try:
            menu.exec(at)
        finally:
            self._menu_open = False
            # Parented to the overlay, so it must be dropped explicitly or one
            # menu would pile up per right-click for the life of the app.
            menu.deleteLater()

    def icon(self) -> QIcon:
        pm = self.sprites.pixmap("pet_idle_0", 64, 1.0)
        return QIcon(pm) if pm is not None else QIcon()

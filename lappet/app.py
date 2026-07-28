"""Application wiring: assets, overlay window, tray icon, CLI."""

from __future__ import annotations

import argparse
import os
import random
import shutil
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import assets, config as C, store
from .overlay import PetOverlay
from .panel import ControlPanel

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def is_frozen() -> bool:
    """True when running from a PyInstaller build rather than the source tree."""
    return getattr(sys, "frozen", False)


def user_data_dir() -> Path:
    """Somewhere writable to keep artwork when running as an executable."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    if not base:
        base = str(Path.home() / ".local" / "share")
    return Path(base) / "LapPet"


def default_asset_dir() -> Path:
    """Where the artwork lives.

    From source that is simply ``./assets``. A frozen build cannot rely on its
    bundle staying around - PyInstaller unpacks to a temporary folder that is
    wiped on exit - so the artwork is seeded into the user's data directory on
    first run and edited there afterwards.
    """
    if not is_frozen():
        return PROJECT_ROOT / "assets"

    target = user_data_dir() / "assets"
    bundled = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)) / "assets"
    if bundled.is_dir():
        # rglob, so the sprite packs under assets/packs/ come across too.
        for src in bundled.rglob("*.png"):
            dst = target / src.relative_to(bundled)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
    target.mkdir(parents=True, exist_ok=True)
    return target


DEFAULT_ASSET_DIR = default_asset_dir()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="lappet", description="A little desktop pet that lives on your screen."
    )
    p.add_argument(
        "--assets",
        type=Path,
        default=DEFAULT_ASSET_DIR,
        help="folder holding the pet/toy artwork (default: ./assets)",
    )
    p.add_argument(
        "--time-scale",
        type=float,
        default=1.0,
        help="speed up hunger/energy/sleep clocks; 60 turns an hour into a minute",
    )
    p.add_argument(
        "--pet",
        default=None,
        help="which sprite pack to start with, e.g. cascaw",
    )
    p.add_argument(
        "--unlock",
        metavar="PACK",
        action="append",
        default=[],
        help="record a paid pack as bought, e.g. --unlock shiba (repeatable)",
    )
    p.add_argument("--debug", action="store_true", help="show the state overlay")
    p.add_argument("--seed", type=int, default=None, help="seed the behaviour RNG")
    p.add_argument(
        "--no-tray", action="store_true", help="skip the system tray icon"
    )
    p.add_argument(
        "--no-panel", action="store_true", help="hide the top control panel"
    )
    p.add_argument(
        "--start-toys", action="store_true", help="put the ball and bone out at launch"
    )
    p.add_argument(
        "--exit-after",
        type=float,
        default=None,
        help="quit after N seconds (used by the smoke tests)",
    )
    return p.parse_args(argv)


def apply_unlocks(asset_dir: Path, keys: list[str]) -> None:
    """Record packs bought elsewhere, then carry on and start normally."""
    for key in keys:
        if not store.is_paid(key):
            print(f"{key} is not a paid pack — nothing to unlock.", file=sys.stderr)
        elif store.unlock(asset_dir, key):
            print(f"Unlocked {key}.", file=sys.stderr)
        else:
            print(f"{key} was already unlocked.", file=sys.stderr)


def build_tray(overlay: PetOverlay, app: QApplication) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    tray = QSystemTrayIcon(overlay.icon(), app)
    tray.setToolTip(C.TRAY_TOOLTIP)

    menu = QMenu()
    menu.aboutToShow.connect(lambda: overlay.populate_menu(menu))
    overlay.populate_menu(menu)
    tray.setContextMenu(menu)

    overlay.status_changed.connect(lambda s: tray.setToolTip(f"{C.TRAY_TOOLTIP} — {s}"))
    tray.activated.connect(
        lambda reason: overlay.feed()
        if reason == QSystemTrayIcon.DoubleClick
        else None
    )
    tray.show()
    # Keep a reference alive on the app so the menu is not garbage collected.
    app._lappet_tray_menu = menu  # type: ignore[attr-defined]
    return tray


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    app = QApplication(sys.argv[:1])
    app.setApplicationName("LapPet")
    app.setQuitOnLastWindowClosed(False)

    asset_dir = assets.ensure_assets(args.assets)
    apply_unlocks(asset_dir, args.unlock)
    rng = random.Random(args.seed)

    overlay = PetOverlay(
        asset_dir, time_scale=args.time_scale, debug=args.debug, rng=rng
    )
    overlay.quit_requested.connect(app.quit)
    if args.pet and not store.is_unlocked(asset_dir, args.pet):
        print(
            f"{args.pet} is a paid pack ({store.price(args.pet)}) and is not "
            f"unlocked here — starting on the free pet instead.",
            file=sys.stderr,
        )
    overlay.set_pet(args.pet)
    overlay.show()

    panel = None
    if not args.no_panel:
        panel = ControlPanel(overlay)
        # Reserve the strip the panel occupies so the pet never hides under it.
        panel.height_changed.connect(overlay.set_top_reserved)
        panel.show()
        overlay.set_top_reserved(panel.reserved_height())
        app._lappet_panel = panel  # type: ignore[attr-defined]

    if args.start_toys:
        overlay.toggle_all_toys()

    tray = None
    if not args.no_tray:
        tray = build_tray(overlay, app)
    if tray is None and not args.no_tray:
        print(
            "No system tray available — right-click the pet for the menu.",
            file=sys.stderr,
        )

    # Ctrl+C in the launching terminal should still close the app. Qt's event
    # loop blocks Python, so an idle timer is needed to let signals through.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    heartbeat = QTimer(app)
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(250)

    if args.exit_after:
        QTimer.singleShot(int(args.exit_after * 1000), app.quit)

    code = app.exec()
    if panel is not None:
        panel.close()
    return code

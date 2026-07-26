"""Build a standalone LapPet executable with PyInstaller.

    python tools/build_exe.py              # both: folder + portable single file
    python tools/build_exe.py --folder     # folder build only (fast to start)
    python tools/build_exe.py --onefile    # portable single file only

Two builds, because they fail in opposite ways:

* ``dist/LapPet/LapPet.exe`` starts fast, but it is *not* a standalone file -
  it loads Python and Qt out of the ``_internal`` folder next to it. Copy the
  .exe on its own and Windows pops "failed to load the Python DLL", because
  there is nothing beside it to load. Move the whole folder, or make a
  shortcut to the .exe.
* ``dist/LapPet-Portable.exe`` really is one file and runs from anywhere, at
  the cost of unpacking ~100 MB of Qt to a temp directory on every launch.

The artwork in ``assets/`` is bundled into both. On first run the executable
copies it into ``%LOCALAPPDATA%\\LapPet\\assets`` so the files stay editable and
survive the temporary bundle being cleaned up.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

APP_NAME = "LapPet"
# Named apart from the folder build so it is obvious which one you can carry
# off on its own - that is exactly what people get wrong.
PORTABLE_NAME = "LapPet-Portable"
ICON = ROOT / "assets" / "source" / "lappet.ico"

# Qt ships a great deal this app never touches. Dropping it roughly halves the
# build without changing behaviour.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQuick", "PySide6.QtQml", "PySide6.Qt3DCore", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtMultimedia", "PySide6.QtNetwork",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtPdf", "PySide6.QtOpenGL",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSerialPort",
    "tkinter", "unittest", "pydoc", "pytest", "numpy",
]


def make_icon(dest: Path) -> Path | None:
    """Render the pet's idle frame into a multi-size .ico for the exe."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication, QImage, QIcon, QPixmap
    from PySide6.QtCore import Qt

    from lappet import assets, petpacks
    from lappet.animation import sprite_name

    if QGuiApplication.instance() is None:
        QGuiApplication(sys.argv[:1])  # QImage scaling needs a Qt app
    # Whichever pet the app will start with, so the taskbar matches the screen.
    art = ROOT / "assets"
    default = petpacks.default_key(art)
    src = assets.resolve(
        petpacks.pack_dir(art, default) if default else art, sprite_name("idle", 0)
    )
    if src is None:
        print("  no idle frame found; building without an icon")
        return None

    img = QImage(str(src))
    if img.isNull():
        return None

    dest.parent.mkdir(parents=True, exist_ok=True)
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        scaled = img.scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
        icon.addPixmap(QPixmap.fromImage(scaled))
    # Qt writes .ico from the largest pixmap; 256 keeps it crisp everywhere.
    big = QPixmap.fromImage(img.scaled(256, 256, Qt.KeepAspectRatio, Qt.FastTransformation))
    if not big.save(str(dest), "ICO"):
        print("  could not write the icon; building without one")
        return None
    print(f"  icon: {dest.name}")
    return dest


def build(onefile: bool, clean: bool) -> int:
    name = PORTABLE_NAME if onefile else APP_NAME
    print(f"building {name} ({'onefile' if onefile else 'folder'})")
    icon = make_icon(ICON)

    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed",                      # no console window
        "--name", name,
        "--add-data", f"{ROOT / 'assets'}{sep}assets",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
    ]
    if onefile:
        cmd.append("--onefile")
    if clean:
        cmd.append("--clean")
    if icon is not None:
        cmd += ["--icon", str(icon)]
    for module in EXCLUDES:
        cmd += ["--exclude-module", module]
    cmd.append(str(ROOT / "main.py"))

    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        return result.returncode

    dist = ROOT / "dist"
    exe = dist / f"{name}.exe" if onefile else dist / name / f"{name}.exe"
    if sys.platform != "win32":
        exe = exe.with_suffix("")
    if not exe.exists():
        print(f"build reported success but {exe} is missing")
        return 1

    size_mb = (
        exe.stat().st_size / 1e6
        if onefile
        else sum(f.stat().st_size for f in exe.parent.rglob("*") if f.is_file()) / 1e6
    )
    print(f"built: {exe}")
    print(f"size:  {size_mb:.0f} MB")
    if not onefile:
        print("       keep the whole folder together - the .exe alone will not run")
    return 0


def write_readme(dist: Path) -> None:
    """A note in dist/, because that is where someone hunting the .exe looks."""
    (dist / "READ ME FIRST.txt").write_text(
        "LapPet - which file do I run?\n"
        "=============================\n\n"
        f"{PORTABLE_NAME}.exe\n"
        "    One self-contained file. Copy it anywhere - Desktop, a USB stick -\n"
        "    and double-click it. Takes a few seconds to start each time,\n"
        "    because it unpacks itself first.\n\n"
        f"{APP_NAME}\\{APP_NAME}.exe\n"
        "    Starts instantly, but it is NOT a standalone file: it loads Python\n"
        f"    and Qt from the _internal folder beside it. Copying just the .exe\n"
        "    somewhere else gives you 'failed to load the Python DLL'.\n"
        f"    Move the whole {APP_NAME} folder, or right-click the .exe and\n"
        "    'Send to > Desktop (create shortcut)'.\n\n"
        "Both are the same app. To quit: right-click the pet, or the tray icon,\n"
        "and choose Quit LapPet.\n",
        encoding="utf-8",
    )


def builds_for(folder: bool, onefile: bool) -> list[bool]:
    """Which builds to run, as onefile flags. Neither flag means both."""
    if not folder and not onefile:
        return [False, True]
    return [f for f, wanted in ((False, folder), (True, onefile)) if wanted]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--onefile", action="store_true",
                    help="only the portable single file (slower to start)")
    ap.add_argument("--folder", action="store_true",
                    help="only the folder build (fast to start)")
    ap.add_argument("--clean", action="store_true",
                    help="discard PyInstaller's caches first")
    args = ap.parse_args(argv)

    if shutil.which("pyinstaller") is None and importlib.util.find_spec(
        "PyInstaller"
    ) is None:
        print("PyInstaller is not installed. Run: pip install pyinstaller")
        return 1

    wanted = builds_for(args.folder, args.onefile)
    for onefile in wanted:
        code = build(onefile, args.clean)
        if code:
            return code
        print()

    if len(wanted) > 1:
        write_readme(ROOT / "dist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

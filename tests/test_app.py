"""CLI wiring and the asset paths a frozen build depends on."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from lappet import app as A  # noqa: E402


# ------------------------------------------------------------------- args ---
def test_defaults():
    args = A.parse_args([])
    assert args.time_scale == 1.0
    assert args.debug is False
    assert args.no_panel is False
    assert args.no_tray is False
    assert args.assets == A.DEFAULT_ASSET_DIR


def test_flags_parse():
    args = A.parse_args(
        ["--debug", "--no-panel", "--no-tray", "--time-scale", "60",
         "--start-toys", "--seed", "3", "--exit-after", "2"]
    )
    assert args.debug and args.no_panel and args.no_tray and args.start_toys
    assert args.time_scale == 60.0
    assert args.seed == 3
    assert args.exit_after == 2.0


def test_assets_flag_overrides_the_default(tmp_path):
    assert A.parse_args(["--assets", str(tmp_path)]).assets == tmp_path


# ------------------------------------------------------------ asset paths ---
def test_running_from_source_uses_the_project_folder(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert A.is_frozen() is False
    assert A.default_asset_dir() == A.PROJECT_ROOT / "assets"


def test_user_data_dir_follows_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert A.user_data_dir() == tmp_path / "LapPet"


def test_user_data_dir_falls_back_when_unset(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert A.user_data_dir().name == "LapPet"
    assert A.user_data_dir().is_absolute()


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Pretend to be a PyInstaller build with a bundled assets folder."""
    bundle = tmp_path / "bundle"
    (bundle / "assets").mkdir(parents=True)
    for name in ("pet_idle_0.png", "ball.png"):
        (bundle / "assets" / name).write_bytes(b"bundled-" + name.encode())

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    return tmp_path


def test_frozen_build_seeds_artwork_into_a_writable_folder(frozen):
    """The bundle is unpacked to a temp dir that is wiped on exit, so the
    artwork has to be copied somewhere it can live and be edited."""
    assert A.is_frozen() is True
    target = A.default_asset_dir()

    assert target == frozen / "appdata" / "LapPet" / "assets"
    assert target.is_dir()
    assert (target / "pet_idle_0.png").read_bytes() == b"bundled-pet_idle_0.png"
    assert (target / "ball.png").exists()
    # Nothing outside the user's data directory is touched.
    assert str(target).startswith(str(frozen / "appdata"))


def test_frozen_build_does_not_overwrite_edited_artwork(frozen):
    target = A.default_asset_dir()
    custom = target / "pet_idle_0.png"
    custom.write_bytes(b"my own drawing")

    A.default_asset_dir()  # a later launch

    assert custom.read_bytes() == b"my own drawing", "user art was clobbered"


def test_frozen_build_restores_a_deleted_frame(frozen):
    target = A.default_asset_dir()
    (target / "ball.png").unlink()
    A.default_asset_dir()
    assert (target / "ball.png").exists()


def test_frozen_build_copes_with_no_bundled_assets(monkeypatch, tmp_path):
    """A build without the data folder must still start; the app regenerates
    its own artwork into the empty directory."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "empty"), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))

    target = A.default_asset_dir()
    assert target == tmp_path / "appdata" / "LapPet" / "assets"

    from lappet import assets

    assets.ensure_assets(target)
    assert assets.resolve(target, "pet_idle_0") is not None


# ------------------------------------------------------------ the packager ---
def _build_exe():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import build_exe

    return build_exe


def test_no_flags_builds_both_kinds():
    """Folder-only was the old default, and handing someone a lone .exe out of
    it fails with 'could not load the Python DLL' - so both ship."""
    assert _build_exe().builds_for(folder=False, onefile=False) == [False, True]


def test_either_flag_narrows_the_build():
    build_exe = _build_exe()
    assert build_exe.builds_for(folder=True, onefile=False) == [False]
    assert build_exe.builds_for(folder=False, onefile=True) == [True]
    assert build_exe.builds_for(folder=True, onefile=True) == [False, True]


def test_the_portable_build_is_named_apart_from_the_folder_one():
    """Same name for both is how the two get mixed up in the first place."""
    build_exe = _build_exe()
    assert build_exe.PORTABLE_NAME != build_exe.APP_NAME


def test_the_dist_note_names_both_files_and_the_dll_error(tmp_path):
    build_exe = _build_exe()
    build_exe.write_readme(tmp_path)
    note = (tmp_path / "READ ME FIRST.txt").read_text(encoding="utf-8")
    assert f"{build_exe.PORTABLE_NAME}.exe" in note
    assert f"{build_exe.APP_NAME}.exe" in note
    assert "Python DLL" in note, "the note should name the error people hit"

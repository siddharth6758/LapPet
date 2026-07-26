"""Which pets are available, and where their frames live.

A pet pack is nothing but a folder of ``pet_<pose>_<n>.png`` files under
``assets/packs/``. The props — ball, bone, bowl — stay in ``assets/`` and are
shared, so switching pets swaps the animal and nothing else.

Deliberately Qt-free, so the app can ask what is installed before there is a
window to draw it in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .animation import sprite_name

PACKS_DIR = "packs"

# The order here is the order the panel offers them in.
LABELS: dict[str, str] = {
    "dog": "Dog",
    "cat": "Cat",
    "parrot": "Parrot",
}


@dataclass(frozen=True)
class PetChoice:
    key: str
    label: str
    directory: Path


def pack_dir(assets: Path, key: str) -> Path:
    return assets / PACKS_DIR / key


def is_installed(assets: Path, key: str) -> bool:
    """A pack counts as installed once its first idle frame is on disk."""
    return (pack_dir(assets, key) / f"{sprite_name('idle', 0)}.png").exists()


def installed(assets: Path) -> list[PetChoice]:
    """Every pack present, in the order the panel should list them.

    Anything found under ``packs/`` that is not in :data:`LABELS` is still
    offered, titled from its folder name — dropping a folder of frames in
    should be enough to add a pet.
    """
    known = [k for k in LABELS if is_installed(assets, k)]
    extra = sorted(
        p.name
        for p in (assets / PACKS_DIR).glob("*")
        if p.is_dir() and p.name not in LABELS and is_installed(assets, p.name)
    )
    return [
        PetChoice(key, LABELS.get(key, key.replace("_", " ").title()),
                  pack_dir(assets, key))
        for key in known + extra
    ]


def default_key(assets: Path) -> str | None:
    """The pet to start with, or None to use the loose art in ``assets/``."""
    choices = installed(assets)
    return choices[0].key if choices else None


def resolve_key(assets: Path, key: str | None) -> str | None:
    """Fall back to the default rather than showing nothing at all."""
    if key and is_installed(assets, key):
        return key
    return default_key(assets)

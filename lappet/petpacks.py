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

from . import store
from .animation import sprite_name

PACKS_DIR = "packs"

# The order here is the order the panel offers them in: the free pet first, so
# a fresh copy opens on something it can actually use.
LABELS: dict[str, str] = {
    "cascaw": "Cascaw",
    "dog": "Dog",
    "husky": "Husky",
    "shiba": "Shiba",
    "tabby": "Tabby",
}


@dataclass(frozen=True)
class PetChoice:
    key: str
    label: str
    directory: Path
    paid: bool = False
    unlocked: bool = True

    @property
    def locked(self) -> bool:
        return self.paid and not self.unlocked

    def offer(self) -> str:
        """How to name it in a menu: locked pets carry their price."""
        return f"{self.label} — {store.price(self.key)}" if self.locked else self.label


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
    unlocked = store.owned(assets)
    return [
        PetChoice(
            key,
            LABELS.get(key, key.replace("_", " ").title()),
            pack_dir(assets, key),
            paid=store.is_paid(key),
            unlocked=not store.is_paid(key) or key in unlocked,
        )
        for key in known + extra
    ]


def available(assets: Path) -> list[PetChoice]:
    """The packs that can actually be worn, in listing order."""
    return [c for c in installed(assets) if not c.locked]


def default_key(assets: Path) -> str | None:
    """The pet to start with, or None to use the loose art in ``assets/``."""
    choices = available(assets)
    return choices[0].key if choices else None


def resolve_key(assets: Path, key: str | None) -> str | None:
    """Fall back to the default rather than showing nothing at all.

    A pack that is installed but not paid for falls back too: the frames are
    right there on disk, so nothing stops it being drawn except this.
    """
    if key and is_installed(assets, key) and store.is_unlocked(assets, key):
        return key
    return default_key(assets)

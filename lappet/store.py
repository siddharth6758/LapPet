"""Which packs are sold, and which of them this copy has been paid for.

The app ships one free pet and lists the rest whether or not they have been
bought — a locked pack is shown with its price rather than hidden, because a
pet you cannot see is a pet nobody buys. Picking one asks for payment instead
of switching to it.

The gate is deliberately shallow. Anyone with a text editor can add a key to
the licence file, and the art of a locked pack is sitting in ``assets/packs/``
where they can copy it. That is the trade for staying open source: the code is
MIT and readable, so a lock that could not be picked would have to live on a
server, and LapPet does not have one. What this does is keep an honest person
honest and keep the packs worth putting a price on out of the repository.

Deliberately Qt-free, so what is unlocked can be settled before there is a
window to draw it in.
"""

from __future__ import annotations

import json
from pathlib import Path

# The packs sold separately, and what they cost. Anything not listed here is
# free — including whatever anyone drops into assets/packs/ themselves.
PRICES: dict[str, str] = {
    "dog": "$2.99",
    "husky": "$2.99",
    "shiba": "$2.99",
    "tabby": "$2.99",
}

# Where "Buy" sends people. Replace with a real checkout before selling
# anything: nothing here takes payment, and nothing here verifies one.
BUY_URL = "https://github.com/siddharth6758/LapPet#pets"

LICENCE_FILE = "lappet-licence.json"


def is_paid(key: str) -> bool:
    return key in PRICES


def price(key: str) -> str | None:
    return PRICES.get(key)


def licence_path(assets: Path) -> Path:
    """Beside the asset folder, so it survives the artwork being regenerated.

    From source that puts it in the project root; in a frozen build the asset
    folder is already under the user's data directory, so it lands there.
    """
    return assets.parent / LICENCE_FILE


def owned(assets: Path) -> set[str]:
    """The paid packs this copy has been unlocked for.

    A missing or unreadable file means nothing is unlocked. It is not worth
    refusing to start over, and a corrupt licence should fail closed.
    """
    try:
        data = json.loads(licence_path(assets).read_text("utf-8"))
        return {str(key) for key in data["packs"]}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def is_unlocked(assets: Path, key: str) -> bool:
    return not is_paid(key) or key in owned(assets)


def unlock(assets: Path, key: str) -> bool:
    """Record a pack as paid for. False if it was already, or is not for sale."""
    if not is_paid(key):
        return False
    have = owned(assets)
    if key in have:
        return False
    path = licence_path(assets)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"packs": sorted(have | {key})}, indent=2) + "\n", "utf-8"
    )
    return True

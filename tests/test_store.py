"""Which packs are sold, and whether this copy has been paid for them."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lappet import store  # noqa: E402


def assets(tmp_path: Path) -> Path:
    directory = tmp_path / "assets"
    directory.mkdir()
    return directory


def test_a_pack_nobody_sells_needs_no_licence(tmp_path):
    """Everything not in the price list is free, including a folder someone
    drops in themselves."""
    a = assets(tmp_path)
    assert not store.is_paid("cascaw")
    assert not store.is_paid("red_panda")
    assert store.is_unlocked(a, "cascaw")
    assert store.price("cascaw") is None


def test_a_paid_pack_starts_locked_and_priced(tmp_path):
    a = assets(tmp_path)
    assert store.is_paid("shiba")
    assert not store.is_unlocked(a, "shiba")
    assert store.price("shiba")


def test_unlocking_sticks(tmp_path):
    a = assets(tmp_path)
    assert store.unlock(a, "shiba")
    assert store.is_unlocked(a, "shiba")
    assert store.owned(a) == {"shiba"}
    assert not store.is_unlocked(a, "tabby"), "one purchase unlocked the lot"


def test_unlocking_twice_is_not_a_second_purchase(tmp_path):
    a = assets(tmp_path)
    assert store.unlock(a, "shiba")
    assert not store.unlock(a, "shiba")
    assert store.owned(a) == {"shiba"}


def test_unlocking_keeps_what_was_already_bought(tmp_path):
    a = assets(tmp_path)
    store.unlock(a, "shiba")
    store.unlock(a, "tabby")
    assert store.owned(a) == {"shiba", "tabby"}


def test_a_free_pack_cannot_be_bought(tmp_path):
    a = assets(tmp_path)
    assert not store.unlock(a, "cascaw")
    assert not store.licence_path(a).exists(), "wrote a licence for a free pack"


def test_the_licence_sits_beside_the_artwork_not_inside_it(tmp_path):
    """Regenerating or deleting assets/ must not throw the purchases away."""
    a = assets(tmp_path)
    store.unlock(a, "shiba")
    assert store.licence_path(a).parent == tmp_path
    assert not list(a.iterdir()), "the licence landed in the asset folder"


def test_a_damaged_licence_locks_rather_than_crashes(tmp_path):
    """Fail closed, but still start: refusing to open over a bad file would
    make one stray byte look like the app is broken."""
    a = assets(tmp_path)
    store.licence_path(a).write_text("{not json at all", "utf-8")
    assert store.owned(a) == set()
    assert not store.is_unlocked(a, "shiba")


def test_a_licence_missing_its_list_is_ignored(tmp_path):
    a = assets(tmp_path)
    store.licence_path(a).write_text(json.dumps({"version": 2}), "utf-8")
    assert store.owned(a) == set()


def test_every_priced_pack_has_a_price(tmp_path):
    assert all(store.price(key) for key in store.PRICES)

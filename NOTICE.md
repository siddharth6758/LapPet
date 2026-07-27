# What is licensed how

LapPet is two different kinds of thing in one repository, and they are not
under the same licence. This file is the map.

## The code — MIT

Everything in `lappet/`, `tools/`, `tests/`, plus `main.py` and the launcher
scripts, is MIT (see [LICENSE](LICENSE)). Fork it, ship it, sell it, embed it
in something else. Keep the copyright notice and you are fine.

## The bundled artwork — CC0, and not ours

The one pack in `assets/packs/` was **derived from a public-domain sprite sheet
by another artist**. It is free, it will stay free, and it is not ours to
charge for:

| Pack | Original | Artist | Licence |
| --- | --- | --- | --- |
| `dog` | [Dog](https://opengameart.org/content/dog-3) | rmazanek | CC0 1.0 |

The frames on disk are transformations of that sheet — mirrored, recoloured,
with leg rows folded away — not new drawings. The source sheet is kept in
`assets/source/` so anyone can rebuild the pack from scratch:

```bash
python tools/import_spritesheet.py --all
```

CC0 asks for nothing in return, including attribution. The credits are here
because the work is theirs.

The placeholder art generated into `assets/*.png` on first launch *is* ours,
and is MIT along with the code that draws it.

## Add-on packs — whatever their author says

A pack is just a folder of PNGs (see
[docs/making-a-pack.md](docs/making-a-pack.md)), so packs can be distributed
separately from this repository under any terms their artist likes, including
commercial ones. A pack you install into `assets/packs/` is governed by the
`LICENSE` that came with it, not by this repository's.

The packs sold for LapPet are of that kind. They are original artwork rather
than derivatives of anyone's CC0 sheet, they are not in this repository, and
each carries its own `LICENSE`. The app has no idea which is which — it lists
whatever folders it finds.

Nothing in the app checks or enforces those terms. That is deliberate: a
licence check inside MIT-licensed source is one `git revert` away from gone,
so it would cost honest users something and dishonest ones nothing.

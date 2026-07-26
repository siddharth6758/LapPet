# What is licensed how

LapPet is two different kinds of thing in one repository, and they are not
under the same licence. This file is the map.

## The code — MIT

Everything in `lappet/`, `tools/`, `tests/`, plus `main.py` and the launcher
scripts, is MIT (see [LICENSE](LICENSE)). Fork it, ship it, sell it, embed it
in something else. Keep the copyright notice and you are fine.

## The bundled artwork — CC0, and not ours

The three packs in `assets/packs/` were **derived from public-domain sprite
sheets by other artists**. They are free, they will stay free, and they are
not ours to charge for:

| Pack | Original | Artist | Licence |
| --- | --- | --- | --- |
| `dog` | [Dog](https://opengameart.org/content/dog-3) | rmazanek | CC0 1.0 |
| `cat` | [Cat sprites](https://opengameart.org/content/cat-sprites) | Shepardskin | CC0 1.0 |
| `parrot` | [Bird](https://opengameart.org/content/bird-2) | rmazanek | CC0 1.0 |

The frames on disk are transformations of those sheets — mirrored, recoloured,
with leg rows folded away — not new drawings. The source sheets are kept in
`assets/source/` so anyone can rebuild the packs from scratch:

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
licence that came with it, not by this repository's.

Nothing in the app checks or enforces those terms. That is deliberate: a
licence check inside MIT-licensed source is one `git revert` away from gone,
so it would cost honest users something and dishonest ones nothing.

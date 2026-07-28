# What is licensed how

LapPet is two different kinds of thing in one repository, and they are not
under the same licence. This file is the map.

## The code — MIT

Everything in `lappet/`, `tools/`, `tests/`, plus `main.py` and the launcher
scripts, is MIT (see [LICENSE](LICENSE)). Fork it, ship it, sell it, embed it
in something else. Keep the copyright notice and you are fine.

## The bundled pet — MIT, and ours

One pack is committed here: **`cascaw`**, the parrot. It is original artwork
and it is MIT, exactly like the code. It is the pet a fresh clone opens on, and
nothing in the app asks anyone to pay for it.

The placeholder art generated into `assets/*.png` on first launch is ours too,
and is likewise MIT along with the code that draws it.

## The paid packs — whatever their author says

A pack is just a folder of PNGs (see
[docs/making-a-pack.md](docs/making-a-pack.md)), so packs can be distributed
separately from this repository under any terms their artist likes, including
commercial ones. A pack you install into `assets/packs/` is governed by the
`LICENSE` that came with it, not by this repository's.

`lappet/store.py` lists which pack names the app treats as paid, and what they
cost. Those folders are **not in this repository**; each ships with its own
`LICENSE`. The app itself has no idea which is which — it lists whatever
folders it finds and consults that one list.

### One of them is public domain underneath

The `dog` pack is derived from a public-domain sprite sheet by another artist:

| Pack | Original | Artist | Licence |
| --- | --- | --- | --- |
| `dog` | [Dog](https://opengameart.org/content/dog-3) | rmazanek | CC0 1.0 |

The frames are transformations of that sheet — mirrored, recoloured, with leg
rows folded away — not new drawings. The sheet is kept in `assets/source/` and
the pack rebuilds from it in one command:

```bash
python tools/import_spritesheet.py --all
```

Which means the price on `dog` buys the finished pack, not exclusive rights to
the drawing: CC0 gives those rights to everybody and they cannot be taken back.
Anyone who would rather run the importer themselves is free to. CC0 asks for
nothing in return, including attribution; the credit is here because the work
is rmazanek's.

## About the lock

The gate in `lappet/store.py` is a courtesy, not a defence. It is one JSON file
on disk, read by MIT-licensed source anybody can edit, and the frames of a pack
you have not paid for are sitting in `assets/packs/` if you installed one. That
is the honest trade for being open source: a lock that could not be picked would
have to live on a server, and LapPet does not have one.

What actually keeps the paid packs paid is that they are not published here.

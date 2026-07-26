# Sprite packs

The pet artwork in `assets/packs/` was derived from third-party sprite sheets.

## Dog — `assets/packs/dog/`

- **Source:** <https://opengameart.org/content/dog-3>
- **File:** `dog_medium.png` (60x38 cells)
- **Author:** rmazanek
- **Licence:** CC0 1.0 (public domain)

Rows in the original sheet:

| Row | Animation |
| --- | --- |
| 0 | bark |
| 1 | walk |
| 2 | run |
| 3 | sit transition |
| 4 | idle sit |
| 5 | idle stand |

## Cat — `assets/packs/cat/`

- **Source:** <https://opengameart.org/content/cat-sprites>
- **File:** `cat_sprite.zip` (20x17 cells)
- **Author:** Shepardskin
- **Licence:** CC0 1.0 (public domain)

Rows in the original sheet:

| Row | Animation |
| --- | --- |
| 0 | standing / sitting poses |
| 1 | walk |
| 2 | run |

## Parrot — `assets/packs/parrot/`

- **Source:** <https://opengameart.org/content/bird-2>
- **File:** `bird_v001_blue_and_yellow.png` (48x32 cells)
- **Author:** rmazanek
- **Licence:** CC0 1.0 (public domain)

Rows in the original sheet:

| Row | Animation |
| --- | --- |
| 0 | death |
| 1 | idle hop |
| 2 | idle stand |
| 3 | peck |
| 4 | hop |
| 5 | take off |
| 6 | fly |
| 7 | land |

CC0 places these works in the public domain, so no attribution is required —
this note is here because crediting the artists is the decent thing to do.

LapPet needs twelve animations and none of these sheets provides that many, so
the rest are derived by mirroring, folding away leg rows, closing eyes and
recolouring. See `tools/import_spritesheet.py`.

To go back to the built-in artwork:

    python tools/import_spritesheet.py --restore

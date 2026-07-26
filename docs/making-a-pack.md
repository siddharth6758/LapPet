# Making a sprite pack

A pack is a folder of PNGs. That is the whole format — there is no manifest, no
registration step and no code to change. Drop a folder into `assets/packs/` and
it appears in the panel's dropdown on the next launch, titled from the folder
name (`red_panda` becomes "Red Panda").

## Where packs live

| Running | Put packs in |
| --- | --- |
| From source | `assets/packs/<name>/` |
| The built .exe | `%LOCALAPPDATA%\LapPet\assets\packs\<name>\` |

The executable copies its bundled artwork into that folder on first run and
never overwrites it afterwards, so packs you add survive upgrades.

## What a pack must contain

Fifty-two PNGs, named `pet_<pose>_<frame>.png` and numbered from zero:

| Pose | Frames | What it is |
| --- | --- | --- |
| `idle` | 4 | Standing about, the default |
| `walk` | 6 | Ambling |
| `run` | 5 | Chasing a toy or the cursor |
| `sniff` | 4 | Nose down at imaginary desktop clutter |
| `sit` | 4 | Sitting |
| `eat` | 4 | Head down at the bowl |
| `sleep` | 4 | Lying down, eyes shut |
| `sad` | 2 | Two hours unfed, sulking |
| `bark` | 4 | The noisy trick |
| `roll` | 6 | Rolling over |
| `jump` | 5 | Jumping |
| `spin` | 4 | Turning on the spot |

A pack does **not** need `ball.png`, `bone.png` or `food.png` — the props live
in `assets/` and are shared by every pet.

## Rules the art has to follow

- **Square frames, transparent background.** Every frame in a pack must be the
  same size. 32×32 and 48×48 are good; anything works.
- **Face right.** LapPet mirrors the sprite in code to walk left. Art drawn
  facing left makes the pet moon-walk — travelling right while looking left.
- **Consistent placement.** Feet at the same height in every frame, body in the
  same place. The pet's position is the centre of the frame, so a drawing that
  shifts inside its box makes the pet jitter as it animates.
- **No anti-aliasing.** Frames are upscaled by a whole number with
  nearest-neighbour. Soft edges get magnified into mush.
- **Keep `sleep` flat and low**, resting on the same ground line as `idle`, or
  the shadow will drift away from the pet.

Check your work with the same tests the bundled packs pass:

```bash
python -m pytest tests/test_petpacks.py -q
```

## Two ways to build one

### From a sprite sheet

If you have a sheet, `tools/import_spritesheet.py` will slice it and *derive*
the poses the sheet does not have, using operations that are lossless on pixel
art — mirroring, deleting leg rows, recolouring. None of the three bundled
sheets supplied more than five of the twelve animations.

Add a `Pack` to that file describing the cell size and which cell feeds each
pose frame, then:

```bash
python tools/import_spritesheet.py <name>
```

It handles the awkward cases: `faces_left` mirrors a sheet drawn the wrong way,
`matte` drops a flat background colour from a sheet saved without an alpha
channel, `ragged` finds frames by looking for gaps when they are not on a grid,
and `member` reads the sheet straight out of a zip.

### By hand

Draw the 52 frames in Aseprite, Piskel, LibreSprite or anything else, export
them with the names above, and put them in a folder. Nothing else is needed.

If you only want to draw a few, borrow the importer's trick: several poses are
just other poses transformed. `roll` is `idle` mirrored vertically — a side-on
animal upside down is exactly one on its back. `spin` is `idle` alternating
mirrored horizontally. `sad` is `sit` desaturated and tinted cold blue.

## Licensing your pack

Packs are distributed separately from this repository and carry whatever
licence you give them, including a commercial one. Put a `LICENSE` file in the
folder and it travels with the art.

If you are selling a pack, note that **you need to own the drawings**. Art
derived from someone else's CC0 sheet is public domain and cannot be made
exclusive — anyone can fetch the original for free. And a purely AI-generated
image may not be copyrightable at all in some jurisdictions, so if a generator
was part of your process, make sure the frames that ship are substantially your
own redrawing rather than its raw output.

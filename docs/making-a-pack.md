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

## Three ways to build one

### From a single drawing

If you can draw the animal once but not animate it, this does the rest:

```bash
python tools/animate_sprite.py my_dog.png --name shiba
```

One square PNG of a side-on animal facing right, and it writes all 52 frames.

**A big generated render works too.** Image generators do not draw pixel art,
they draw a picture *of* pixel art: a 2048x2048 render where every "pixel" is a
50-pixel block, on a flat background because they cannot do transparency.
Anything larger than a sprite is handed to `tools/pixelate.py` first, which
keys the backdrop out, crops to the drawing, measures the grid it was really
drawn on, snaps the colours back to the ones the original used, and squares it
up with the feet on the ground line. Run that tool on its own to see or tune
the result:

```bash
python tools/pixelate.py render.png -o sprite.png
```

The grid is measured rather than assumed: each candidate size is squeezed out
of the render and blown back up, and the coarsest one that still reproduces the
original is the answer. A finer grid always fits better, so picking the lowest
error alone would just return the finest size on offer.

It works by finding the legs rather than being told where they are: scanning up
from the bottom, the rows where the silhouette breaks into separate vertical
runs are legs, and the first unbroken row above them is the belly. Those leg
columns can then be swung back and forth — pivoting at the hip, so they stay
attached — under a body that bobs, which is what a walk cycle is. The rest
follows from the same handful of moves:

| Pose | How |
| --- | --- |
| `idle` | The body rises and falls a pixel |
| `walk`, `run`, `jump` | Legs swung out of phase, alternate legs paired diagonally, under a bobbing body |
| `sit` | The back end sheared down, head left up |
| `sniff`, `eat` | The other way round: head down, tail up |
| `sleep` | Leg rows deleted, body settled on the floor, eyes painted shut |
| `sad` | The sitting pose, desaturated and tinted cold blue |
| `roll` | Mirrored vertically — a side-on animal upside down is one on its back |
| `spin` | Alternately mirrored horizontally |
| `bark` | A recoil: the body rocks back and up, then returns |

Useful flags:

- `--matte '#ff00ff'` — for a PNG with a flat background colour instead of an
  alpha channel, which is what image generators hand you. Draw on magenta and
  key it out.
- `--eye '#1b15fe'` — the colour to paint shut for sleeping. It guesses (the
  rare, enclosed colour sitting down on the face rather than crowning it) and
  prints what it picked; override when it picks a nose or an ear tip.
- `--no-eye` — leave the eyes open.

It will not match an animator. It gives you a pet that walks, sits, sleeps,
rolls over and spins, from one drawing — and every frame is made by moving
pixels the original already had, so the palette and pixel grid survive intact.

### From a sprite sheet

If you have a sheet, `tools/import_spritesheet.py` will slice it and *derive*
the poses the sheet does not have, using operations that are lossless on pixel
art — mirroring, deleting leg rows, closing eyes, recolouring. The sheet the
`dog` pack is built from supplies five of the twelve animations; the importer
derives the rest.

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

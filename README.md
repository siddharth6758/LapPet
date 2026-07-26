# LapPet

A little **pixel-art** pet that lives on your desktop — a dog, a cat or a
parrot, swapped with one click. It runs around on a fully transparent,
always-on-top overlay, plays with the cursor when you go idle, chases toys,
gets hungry, and naps when it runs out of energy. Everywhere the pet *isn't*,
your clicks pass straight through to whatever is underneath.

Every pose is a real animation — a walk cycle, a gallop, a rollover, a spin
that turns the animal all the way around — upscaled by a whole number with
nearest-neighbour so it stays crisply blocky.

Three sprite packs ship with it, all imported from CC0 sheets, plus built-in
32×32 artwork generated on first run. See [Sprite packs](#sprite-packs).

Built with **Python + PySide6 (Qt 6)**. No native extensions to compile — the
only OS-specific bits are a handful of `ctypes` calls to `user32.dll`, and each
one falls back to a portable path on other platforms.

![the dog, the cat and the parrot](docs/pets.png)

<sub>The idle frame of each pack, upscaled with nearest-neighbour — scaling the
originals in HTML instead would leave a browser to smooth them, which is the
one thing this project is trying not to do.</sub>

---

## Running it

### As an executable (no Python needed)

```bash
pip install pyinstaller
python tools/build_exe.py        # both of the below
```

That writes two builds, which fail in opposite ways — pick deliberately:

| | Starts in | Portable? |
| --- | --- | --- |
| `dist/LapPet-Portable.exe` | ~4.4 s | **Yes.** One self-contained file. Copy it anywhere and double-click |
| `dist/LapPet/LapPet.exe` | ~0.9 s | **No.** Loads Python and Qt from the `_internal` folder beside it |

The folder build is the nicer one to actually live with, but copying just its
`.exe` somewhere — the Desktop, say — gives you **"failed to load the Python
DLL"**, because there is nothing next to it to load. Move the whole `LapPet`
folder, or right-click the `.exe` → *Send to* → *Desktop (create shortcut)*.
If you would rather not think about it, use the portable one.

Add `--folder` or `--onefile` to build only one of them.

The artwork is bundled into both and copied to `%LOCALAPPDATA%\LapPet\assets`
on first run, so you can still edit or replace frames and they survive
upgrades. Delete that folder to get the built-in art back.

> The very first launch of a freshly built exe can take ten seconds or so while
> Windows Defender scans the new binary.

### From source

```bash
pip install -r requirements.txt
python main.py
```

On Windows, double-click **`run.bat`** to start it without a console window.
**`run-debug.bat`** starts it with the state HUD and a 60x clock.

Nothing else is needed: the placeholder artwork is written into `assets/` on
first launch.

### Command-line flags

| Flag | What it does |
| --- | --- |
| `--debug` | Show a HUD with mode, pose, energy, hunger and FPS |
| `--time-scale N` | Speed up the hunger/energy/sleep clocks. `--time-scale 60` turns one hour into one minute — the easiest way to see the sad and sleep states |
| `--start-toys` | Put the ball and bone out at launch |
| `--seed N` | Seed the behaviour RNG for reproducible wandering |
| `--assets DIR` | Load artwork from somewhere other than `./assets` |
| `--no-tray` | Skip the system tray icon |
| `--no-panel` | Hide the top control panel |
| `--pet KEY` | Start as `dog`, `cat` or `parrot` (default: dog) |
| `--exit-after N` | Quit after N seconds (used by the tests) |

To quit: right-click the pet (or the tray icon) and choose **Quit LapPet**, or
press Ctrl+C in the launching terminal.

---

## The control panel

A bar docks to the top of the screen with everything on it, so you never have
to hunt for the pet to give it an instruction:

```
🐕  Happy  E ▓▓▓▓▓░  H ▓░░░░░ │ [🐕 Dog ▾] │ Feed  Nap │ Ball  Bone │ Bark Roll Sit Jump Spin │ Move  Debug │ ▴  ×
```

- **Status and meters** — mood at a glance, with energy (**E**) and hunger
  (**H**) bars. A full hunger bar means a meal is due. Hover for the exact
  numbers.
- **The pet dropdown** swaps which animal is on screen — one entry per sprite
  pack found in `assets/packs/`, each showing that animal's idle frame so you
  can see what you are picking. Only the artwork changes; mood, energy, hunger
  and position all carry straight over.
- **Feed** greys out while a bowl is already on the floor; **Nap** turns into
  **Wake** while the pet is asleep; **Ball** and **Bone** light up while that
  toy is out — including when you toggled it from the tray or a hotkey.
- **▴** minimises the bar down to a small tab — just the pet's face, the
  restore arrow and **×**. Click **▾** to bring it back.

After ten seconds untouched the bar fades to a third of its opacity so it stops
competing with whatever is behind it. Move the pointer onto it, or press any of
its buttons, and it comes straight back. It stays clickable while faded. Tune
`PANEL_FADE_AFTER`, `PANEL_FADE_OPACITY` and `PANEL_FADE_SECONDS` in
`lappet/config.py`.

The pet keeps out from under the panel: the strip it occupies is removed from
the roaming area, and given back when the bar is minimised.

The panel never takes keyboard focus, so it will not interrupt what you are
typing. The right-click menu and tray icon still work exactly as before — the
panel is an addition, not a replacement. Start with `--no-panel` to leave it
off.

---

## Interacting with it

| You do | It does |
| --- | --- |
| **Single-click** the pet | One of five random tricks: bark, roll over, sit, jump, spin |
| **Triple-click** the pet | Teleports to a different third of the screen, out of your way |
| **Right-click** the pet | Context menu: feed, toys, tricks, nap, which animal to be, quit |
| **Ctrl+Alt+F** (global) | Feed — drops a bowl the pet runs over and eats |
| **Ctrl+Alt+T** (global) | Toggle both toys on/off |
| **Drag** a toy | Move it; the pet follows and plays around it |
| **Double-click** the tray icon | Feed |
| Go idle for 10s | The pet comes and plays around your cursor |

Clicks only register on the pet's *drawn* pixels — the transparent space around
it stays click-through, so the overlay never gets in your way.

---

## What the pet does on its own

**Roaming.** It wanders between waypoints, most of which sit on the perimeter
of the screen, so it spends its time running the screen boundaries rather than
sitting in the middle of your work. It stops now and then to sniff or bump into
imaginary things on the desktop (a puff of dust or a `!` appears). Detecting
*real* desktop icons would need heavy shell integration, so this is the
simulated version the brief allowed for.

**Cursor play.** After 10 seconds with no keyboard or mouse input, the pet runs
to your cursor and circles it. Any real input sends it back to roaming. Idle
time comes from `GetLastInputInfo`, so typing counts as activity too; other
platforms fall back to watching the pointer.

**Hunger.** It wants feeding once an hour. Past that it's *hungry* and a small
bowl icon blinks over its head. At **two hours** unfed it turns blue-grey, walks
to the **bottom-right corner just above the taskbar**, and sits there quietly
until you feed it.

**Energy and sleep.** Energy drains as it moves — fastest when playing. Below
15% it walks to the **middle of the left edge** and sleeps for **exactly 15
minutes**, then wakes up refreshed.

**Toys.** A ball and a bone. Toggle them from the menu or with Ctrl+Alt+T; the
pet runs to the nearest one and plays around it.

### Which behaviour wins

When several urges fire at once, this is the order:

1. **Eating** — if there's food out, nothing else matters
2. **Finishing a nap** — a 15-minute nap is never cut short
3. **Sulking** — a starving pet sits in the corner rather than napping the
   neglect off; sulking is the signal asking you for food
4. **Going to sleep** — when energy is low
5. **Tricks** → **toys** → **cursor play** → **roaming**

---

## The animations

Twelve animations, 52 frames in total. Looping poses run at a fixed frame rate;
trick animations are stretched over the trick's duration so they always finish
exactly when it does.

| Pose | Frames | Plays when |
| --- | --- | --- |
| `idle` | 4 | Standing still — breathing, tail wag, occasional blink |
| `walk` | 6 | Ambling: legs swinging opposite through mid positions |
| `run` | 5 | Chasing something: a gallop that leaves the ground |
| `sniff` | 4 | Nose down, investigating something on the desktop |
| `sit` | 4 | Sitting, tail wagging |
| `eat` | 4 | Head down at the bowl, chomping |
| `sad` | 2 | Two hours unfed — colour drained out, slow breathing |
| `sleep` | 4 | Lying down, breathing, ear twitching |
| `bark` | 4 | **Trick:** mouth opens and shuts three times |
| `roll` | 6 | **Trick:** tips over, all four paws in the air, back up |
| `jump` | 5 | **Trick:** crouch, launch, tuck, land, recover |
| `spin` | 4 | **Trick:** turns all the way around, twice |

The pet is drawn facing right and mirrored in code when it runs left, so there
is no separate left-facing artwork.

Frame counts live in `lappet/animation.py` and are the single source of truth:
the built-in artwork and every sprite pack are checked against them at import
time, so the two cannot drift apart silently.

---

## Sprite packs

Three pets ship with LapPet. Each is a folder of frames under `assets/packs/`,
built from a public-domain sprite sheet by `tools/import_spritesheet.py`:

```bash
python tools/import_spritesheet.py --list       # what's available
python tools/import_spritesheet.py --all        # (re)build every pack
python tools/import_spritesheet.py cat          # just the one
python tools/import_spritesheet.py --restore    # back to the built-in art
```

| Pack | Source | Sheet | Licence |
| --- | --- | --- | --- |
| **dog** | [Dog by rmazanek](https://opengameart.org/content/dog-3) | `dog_medium.png`, 60×38 cells | CC0 1.0 |
| **cat** | [Cat sprites by Shepardskin](https://opengameart.org/content/cat-sprites) | `cat_sprite.zip`, 20×17 cells | CC0 1.0 |
| **parrot** | [Bird by rmazanek](https://opengameart.org/content/bird-2) | `bird_v001_blue_and_yellow.png`, 48×32 cells | CC0 1.0 |

CC0 is public domain, so no attribution is required; the credits are here
because it is the decent thing to do. The sheets live in `assets/source/` and
the import writes `assets/source/CREDITS.md` alongside the frames.

Switch between them with the panel's pet dropdown, or start on one with
`--pet cat`. Only `assets/packs/<name>/` holds the animal; the
ball, bone and bowl stay in `assets/` and are shared, so a pack never has to
ship props.

### Deriving the missing animations

No sheet supplies all twelve animations LapPet needs — the dog sheet has five,
the cat's has three rows of poses. The rest are **derived** using operations
that are lossless on pixel art, never rotation or rescaling, which would blur
it:

| Pose | Derived how |
| --- | --- |
| `sniff` | A head-down or crouching pose held while the sniff puff plays beside it |
| `eat` | A head-down frame alternating with a head-up one; the chomp is the behaviour layer's bob |
| `sleep` | The standing animal with its leg rows **deleted** and the body dropped onto the floor, eyes painted shut. In side view a lying animal's legs are folded underneath anyway, so removing whole pixel rows gives a real lying pose without rescaling. The parrot needs no tuck — its idle cycle already settles onto its belly |
| `sad` | The sitting pose, desaturated and tinted cold blue |
| `roll` | Standing, **vertically mirrored** — a side-on animal upside down is exactly one on its back |
| `jump` | The gallop or the take-off; the arc itself comes from the behaviour layer |
| `spin` | Standing frames alternating **horizontally mirrored**, so it turns on the spot |
| `bark` | The liveliest head-up frames the sheet has — a yowl for the cat, a squawk for the parrot |

Two details the importer handles so the packs do not have to be redrawn:

- **Facing.** LapPet draws its pet facing right and mirrors it in code to walk
  left. The dog and cat sheets are drawn facing *left*, so their packs set
  `faces_left` and every cell is mirrored on import. Without it the pet
  moon-walks: travelling right while looking left.
- **Ragged sheets.** The cat's frames are hand-packed at whatever width each
  needs rather than on a grid, and the sheet has an opaque backdrop instead of
  an alpha channel. `ragged` finds each frame by looking for gaps and aligns
  them on the nose, and `matte` names the colour to drop.

### Adding your own pack

Add a `Pack` to `tools/import_spritesheet.py` describing the cell size and
which sheet cell feeds each pose frame. Tests assert every pack covers all
twelve poses with the frame counts the app expects, that every cell it names
really exists on the sheet, that the frames face right, and that the sleep pose
lies down with its eyes shut — so a mismatch fails loudly rather than rendering
a blank pet.

Or skip the importer entirely: drop a folder of `pet_<pose>_<n>.png` files into
`assets/packs/`, and it joins the dropdown, titled from the folder name.

If you can draw the animal once but not animate it, `tools/animate_sprite.py`
turns a single standing sprite into all 52 frames — it finds the legs by
looking for where the silhouette splits, then swings them from the hip under a
bobbing body. Hand it a big generated render and `tools/pixelate.py` puts it
back on its own pixel grid first. See
[docs/making-a-pack.md](docs/making-a-pack.md).

The on-screen size adapts to whatever art is installed: LapPet picks the whole
number scale that lands nearest `PET_TARGET_SIZE` (96 px). The 20 px cat frames
render at 5× = 100, the 48 px parrot at 2× = 96, the 60 px dog at 2× = 120.
Nothing is ever scaled by a fraction.

---

## Replacing the placeholder art

All artwork lives in `assets/` as small PNGs, written there on first launch and
**never overwritten afterwards** — so just edit or replace the files. (To swap
in a whole sheet at once, see [Sprite packs](#sprite-packs) instead.) Frames
are named `pet_<pose>_<n>.png`, numbered from zero:

```
assets/
  ball.png   bone.png   food.png       shared by every pet
  pet_idle_0.png  pet_idle_1.png  …    the fallback pet
  packs/
    dog/    pet_idle_0.png  pet_walk_0.png  …
    cat/    pet_idle_0.png  …
    parrot/ pet_idle_0.png  …
```

The pack folder is searched first and `assets/` second, so editing
`assets/packs/cat/pet_idle_0.png` changes the cat and nothing else, while
editing `assets/ball.png` changes the ball for all of them.

Three ways to swap in your own:

1. **Edit a frame** in any pixel editor (Aseprite, Piskel, even MS Paint) and
   save over it.
2. **Replace the whole set** with same-named PNGs of your own.
3. **Use SVG instead.** If a `.png` is missing, a `.svg` with the same basename
   is rendered in its place — so deleting `pet_idle_0.png` and adding
   `pet_idle_0.svg` works. SVGs are drawn smoothly rather than pixelated.

Guidelines for replacements:

- **Square, transparent background.** The built-in pet frames are 32×32 and
  props 16×16. Other sizes work — the pet is upscaled by whatever whole number
  lands nearest 96 px, and non-square art would be stretched, so pad it to a
  square rather than cropping tight.
- **Draw facing right.** Left is handled by mirroring.
- **Keep the feet near the bottom** of the canvas so the ground shadow lines up,
  and keep a frame's silhouette consistent with its neighbours or the animation
  will jitter.
- The shadow, the emote bubbles (`z`, `!`, hearts) and the hunger pip are drawn
  in code, not loaded from files.

To start over from the built-in art, delete a file and relaunch — anything
missing is regenerated. Deleting the whole `assets/` folder rebuilds every
image (and `--restore` removes just the imported pet frames, leaving the props
alone). Note that a deleted pack folder is *not* regenerated — rebuild it with
`python tools/import_spritesheet.py --all`.

### Changing the pixel size

`lappet/config.py` holds `PET_TARGET_SIZE` (96 px) for the pet and
`PIXEL_SCALE` (3) for the props. Raise either for a chunkier, larger pet.

---

## Tuning behaviour

Everything adjustable is in **`lappet/config.py`**: feed interval, sad
threshold, idle delay, nap length, energy drain rates, walk/run speeds, trick
durations, how strongly roaming prefers the screen edges, the multi-click
window, and the pixel scale. Times are in seconds (`HOUR` and `MINUTE` helpers
are provided).

Animation timing lives in **`lappet/animation.py`** (frames per second per
pose), and the artwork itself is defined in **`lappet/petart.py`** as a list of
`Pose` objects per animation — adding a frame is one more entry in that list
plus bumping the count in `animation.py`. A test enforces that the two agree.

---

## Layout

```
main.py                 entry point
lappet/
  config.py             all tunable constants
  state.py              vitals: hunger, energy, sleep       (no Qt)
  behavior.py           the brain: modes, steering, poses   (no Qt)
  pixels.py             pixel canvas + PNG writer           (no Qt)
  petart.py             the artwork: a Pose list per animation (no Qt)
  animation.py          frame counts and timing             (no Qt)
  assets.py             writes the frames to disk, finds them again
  sprites.py            nearest-neighbour rasterising and drawing
  petpacks.py           which pets are installed, and where          (no Qt)
  overlay.py            the transparent window, input, menu
  panel.py              the top control bar
  platform_support.py   ctypes: idle time, click-through, hotkeys
  app.py                CLI, tray icon, asset paths, wiring
tools/
  import_spritesheet.py convert an external sheet into a frame set
  animate_sprite.py     build a whole pack from one standing sprite
  pixelate.py           recover true pixel art from a big render
  build_exe.py          package a standalone executable
assets/
  packs/<name>/         one folder of frames per pet
  source/               the original sheets + CREDITS.md
tests/
  test_state.py         vitals and timing
  test_behavior.py      the decision tree, movement, pose selection
  test_pixels.py        canvas primitives, PNG encoding, the artwork
  test_animation.py     frame sequencing for loops and tricks
  test_render.py        assets rasterise, and stay pixelated
  test_import_pack.py   the sheet importer and its pack definitions
  test_panel.py         every control bar button, its fade and minimise
  test_petpacks.py      finding, switching and sizing the sprite packs
  test_animate_sprite.py  leg finding, gaits and postures from one drawing
  test_pixelate.py      keying, grid recovery and framing a render
  test_app.py           CLI flags and the frozen build's asset paths
  test_overlay.py       the real widget, offscreen
  live_check.py         on-screen OS-level checks (Windows, manual)
```

Everything from `config.py` down to `animation.py` imports no Qt at all, which
is what lets the simulation *and the artwork* be generated and tested
headlessly, at whatever timestep the test wants.

---

## Tests

```bash
pip install pytest
set QT_QPA_PLATFORM=offscreen        # PowerShell: $env:QT_QPA_PLATFORM='offscreen'
python -m pytest tests -q
```

439 tests covering the vitals, the behaviour tree, every animation frame, the
PNG encoder, frame sequencing, the sheet importer, every control-panel button,
switching sprite packs, the frozen build's asset paths, and the real overlay
widget driven offscreen at a fixed timestep. Among other things they assert
that the upscale introduces no new colours (i.e. that the art really is
pixelated and not smoothed), that every pack's frames face right (a sheet drawn
the other way makes the pet moon-walk), and that every pack's sleeping pose is
flatter and lower than its standing one while still resting on the same ground
line.

Some things can't be seen offscreen — whether Windows actually routes a click
through the overlay, or whether a global hotkey arrives. Those live in a
separate script that opens the real window and asks the OS directly:

```bash
python tests/live_check.py
```

It briefly moves the pointer (and puts it back), sends a real Ctrl+Alt+F and
real mouse clicks, and checks the results with `WindowFromPoint`. It also
grabs pixels off the screen to confirm the panel's fade is really being
composited rather than only set in Qt. Exits 0 when all 23 checks pass.

---

## Platform notes

Developed and verified on **Windows 10** (Python 3.12, PySide6 6.11).

The Windows-specific pieces are click-through toggling (`WS_EX_TRANSPARENT`),
focus-stealing prevention (`WS_EX_NOACTIVATE`), topmost re-assertion, global
hotkeys (`RegisterHotKey`), and true idle detection (`GetLastInputInfo`).

On macOS and Linux the app still runs: idle detection falls back to watching
the pointer, and click-through is done by shaping the window with a mask
instead. A mask clips painting as well as input, so anything that has to
stay visible — the pet, its toys, the debug HUD — is added to it explicitly. The global hotkeys are Windows-only — use the right-click menu or the
tray icon there.

The pet lives on the **primary screen's work area**, which is how "bottom-right
just above the taskbar" stays correct whatever your taskbar size. It follows
resolution and work-area changes automatically.

---

## Licence

Two different things live in this repository and they are not under the same
licence. [`NOTICE.md`](NOTICE.md) has the full map; the short version:

- **The code is [MIT](LICENSE).** Everything in `lappet/`, `tools/`, `tests/`,
  `main.py` and the launchers. Fork it, ship it, sell it.
- **The three bundled packs are public domain and are not ours.** They are
  derived from CC0 sheets by [rmazanek](https://opengameart.org/content/dog-3)
  and [Shepardskin](https://opengameart.org/content/cat-sprites). They are
  free, they stay free, and the source sheets are in `assets/source/` so you
  can rebuild them yourself.
- **Add-on packs carry their own licence.** A pack is a folder of PNGs, so it
  can be distributed separately under any terms, commercial ones included. See
  [docs/making-a-pack.md](docs/making-a-pack.md).

Nothing in the app checks a licence. A check inside MIT-licensed source is one
`git revert` away from gone, so it would cost honest users something and
dishonest ones nothing.

---

## Contributing

Bug reports, packs and patches are all welcome — see
[CONTRIBUTING.md](CONTRIBUTING.md). The short version: keep the simulation
Qt-free, and break your code deliberately to check the test you wrote actually
fails.

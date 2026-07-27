# LapPet

A little **pixel-art pet** that lives on your desktop. It roams around on a
fully transparent, always-on-top overlay, plays with your cursor when you go
idle, chases toys, gets hungry, and naps when it runs out of energy. Everywhere
the pet *isn't*, your clicks pass straight through to whatever is underneath.

Built with **Python + PySide6 (Qt 6)**. Nothing to compile.

![the dog: running, sitting, sulking, asleep](docs/pets.png)

---

## Running it

### As an executable (no Python needed)

```bash
pip install pyinstaller
python tools/build_exe.py
```

That writes two builds:

| | Starts in | Portable? |
| --- | --- | --- |
| `dist/LapPet-Portable.exe` | ~4.4 s | **Yes.** One self-contained file — copy it anywhere and double-click |
| `dist/LapPet/LapPet.exe` | ~0.9 s | **No.** Loads Python and Qt from the `_internal` folder beside it |

The folder build is nicer to live with, but copying just its `.exe` somewhere
gives you *"failed to load the Python DLL"* — move the whole folder, or make a
shortcut. If you would rather not think about it, use the portable one.

### From source

```bash
pip install -r requirements.txt
python main.py
```

On Windows, double-click **`run.bat`** to start it without a console window.

### Useful flags

| Flag | What it does |
| --- | --- |
| `--pet KEY` | Which animal to start as |
| `--time-scale N` | Speed up the hunger/energy/sleep clocks — `60` turns an hour into a minute |
| `--debug` | Show a HUD with mode, pose, energy, hunger and FPS |
| `--no-panel` | Hide the top control bar |
| `--no-tray` | Skip the system tray icon |

To quit: right-click the pet (or the tray icon) and choose **Quit LapPet**.

---

## Using it

A bar docks to the top of the screen with everything on it, so you never have
to hunt for the pet to give it an instruction — which animal to be, feeding,
toys, tricks, and a debug toggle, with mood and vitals at a glance.

After ten seconds untouched the bar fades so it stops competing with whatever
is behind it, and comes straight back when you touch it. **▴** minimises it to
a small tab.

| You do | It does |
| --- | --- |
| **Single-click** the pet | One of five random tricks |
| **Triple-click** the pet | Teleports somewhere else, out of your way |
| **Right-click** the pet | The same options as the bar |
| **Ctrl+Alt+F** (global) | Feed — drops a bowl the pet runs over and eats |
| **Ctrl+Alt+T** (global) | Toggle the toys |
| **Drag** a toy | Move it; the pet follows and plays around it |
| Go idle for 10s | The pet comes and plays around your cursor |

Clicks only register on the pet's *drawn* pixels, so the overlay never gets in
your way.

---

## What the pet does on its own

**Roaming.** It wanders between waypoints, most of them around the edge of the
screen, so it spends its time running the boundaries rather than sitting in the
middle of your work. It stops now and then to sniff at imaginary desktop
clutter.

**Cursor play.** After 10 seconds with no keyboard or mouse input it comes over
and circles your pointer. Any real input sends it back to roaming.

**Hunger.** It wants feeding once an hour. At **two hours** unfed it turns
blue-grey, walks to the bottom-right corner just above the taskbar, and sits
there quietly until you feed it.

**Energy and sleep.** Energy drains as it moves, fastest when playing. Below
15% it walks to the middle of the left edge and sleeps for **exactly 15
minutes**.

**Toys.** A ball and a bone. The pet runs to the nearest one and plays around
it.

---

## Pets

The dog ships with LapPet and is free. Pick a pet from the bar's dropdown, or
start on one with `--pet dog`.

A pet is just a folder of PNGs under `assets/packs/`, so a new one can be added
by dropping a folder in — it appears in the dropdown on the next launch, no
code change and no restart of anything else. The format is written up in
[docs/making-a-pack.md](docs/making-a-pack.md), along with the tools that build
a pack for you.

Add-on packs are distributed separately and carry their own licence.

---

## Licence

The **code is [MIT](LICENSE)**. The artwork is not under the same terms, so
[`NOTICE.md`](NOTICE.md) is the map. In short: the `dog` pack is derived from a
public-domain sheet by [rmazanek](https://opengameart.org/content/dog-3) and is
free to use; add-on packs carry whatever licence their author gives them.

---

## Contributing

Bug reports, packs and patches are all welcome — see
[CONTRIBUTING.md](CONTRIBUTING.md).

```bash
python -m pytest tests -q      # 439 tests, offscreen
python tests/live_check.py     # 23 on-screen checks (Windows only)
```

The simulation is deliberately Qt-free: `config`, `state`, `behavior`,
`pixels`, `petart`, `animation` and `petpacks` import no Qt at all, which is
what lets the brain — and the artwork — be generated and tested headlessly at
any timestep. Please keep it that way.

Developed on **Windows 10** (Python 3.12, PySide6 6.11). It runs on macOS and
Linux too, though the global hotkeys are Windows-only.

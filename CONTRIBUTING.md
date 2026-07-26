# Contributing

## Getting set up

```bash
pip install -r requirements.txt pytest
python main.py --debug --time-scale 60
```

`--time-scale 60` turns an hour of hunger into a minute, which is the only
sane way to see the sad and sleep states without waiting all afternoon.

## Running the tests

```bash
python -m pytest tests -q
```

They run on Qt's `offscreen` backend, so no window appears and they work in CI.

Some things cannot be seen offscreen — whether Windows really routes a click
through the overlay, whether a global hotkey arrives, whether the panel's fade
is actually being composited. Those live in a separate script that opens the
real window and asks the OS:

```bash
python tests/live_check.py     # Windows only; briefly moves the pointer
```

Run it before sending anything that touches the overlay, the panel or the
platform layer. It exits non-zero if a check fails.

## What the tests are for

They are meant to fail when the code is wrong, which is a higher bar than
covering the lines. Two habits worth keeping:

- **Break the code and watch the test fail.** A test that passes against a
  deliberately broken version is not testing anything. Several tests here were
  rewritten after they survived a mutation they should have caught.
- **Test what a user would notice**, not what the function happens to return.
  `test_switching_pet_keeps_the_pet_the_same_pet` exists because swapping the
  artwork should not reset the pet's mood.

Qt **swallows exceptions raised inside `paintEvent`**. A crash there is silent
and the widget simply does not draw. Anything that paints should be exercised
by a test that renders it and reads the pixels back — that is why
`overlay.render_frame()` is split out from `paintEvent`, and why the dropdown's
caret has a test.

## House style

- Keep the simulation Qt-free. `config`, `state`, `behavior`, `pixels`,
  `petart`, `animation` and `petpacks` import no Qt at all, which is what lets
  the brain — and the artwork — be generated and tested headlessly at any
  timestep. Please keep it that way.
- Comment the *why*. The what is in the code.
- New tunables go in `lappet/config.py`, not inline.

## Artwork

New pets are welcome, but they belong in their own pack rather than in this
repository — see [docs/making-a-pack.md](making-a-pack.md). Anything added
here has to be public domain or licensed compatibly; see
[NOTICE.md](../NOTICE.md).

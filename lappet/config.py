"""Tunable constants for LapPet.

Every duration is in seconds of *simulated* time. The simulation clock can be
sped up with ``--time-scale`` so the hour-scale mechanics (feeding, sleeping)
can be exercised in a few seconds during testing.
"""

from __future__ import annotations

# ---------------------------------------------------------------- timings ---
MINUTE = 60.0
HOUR = 60.0 * MINUTE

FEED_INTERVAL = 1 * HOUR        # pet wants a meal this often
SAD_AFTER = 2 * HOUR            # unfed this long -> sad state
IDLE_BEFORE_CURSOR_PLAY = 10.0  # user idle this long -> chase the cursor
SLEEP_DURATION = 15 * MINUTE    # exact nap length

# Energy is a 0..100 pool.
ENERGY_MAX = 100.0
ENERGY_START = 85.0
ENERGY_DRAIN_IDLE = ENERGY_MAX / (3.0 * HOUR)   # doing nothing
ENERGY_DRAIN_MOVING = ENERGY_MAX / (1.5 * HOUR)  # running about
ENERGY_DRAIN_PLAYING = ENERGY_MAX / (1.0 * HOUR)  # chasing toys/cursor
ENERGY_SLEEP_THRESHOLD = 15.0   # below this the pet must nap
ENERGY_WAKE_VALUE = 95.0        # energy after a full nap
FEED_ENERGY_BONUS = 8.0         # a meal perks the pet up a little

# How long each one-shot trick plays for.
TRICK_DURATION = {
    "bark": 1.4,
    "rollover": 1.8,
    "sit": 2.2,
    "jump": 1.2,
    "spin": 1.6,
}
TRICKS = tuple(TRICK_DURATION)

# --------------------------------------------------------------- movement ---
SPEED_WALK = 90.0     # px/s, ambling along
SPEED_RUN = 210.0     # px/s, chasing something fun
ARRIVE_RADIUS = 18.0  # close enough to a waypoint
SNIFF_CHANCE = 0.35   # odds a roam waypoint turns into a sniff stop
SNIFF_DURATION = (1.2, 2.8)
ROAM_PAUSE = (0.4, 2.0)
EDGE_MARGIN = 8       # keep this far inside the work area
BOUNDARY_BIAS = 0.7   # share of roam waypoints that hug the screen edge

# Distance the pet keeps from the thing it is playing with, and how wide it
# circles around it.
PLAY_ORBIT = 55.0
PLAY_ORBIT_SPEED = 2.2  # radians/s

# Which way the sprite faces follows its horizontal *velocity*, with a
# deadband: below this speed the pet keeps facing the way it already was.
# Circling a toy takes the x-velocity through zero twice a lap, and without a
# deadband the sprite flickers back and forth around each turn. Smoothing the
# velocity instead would turn the pet late, which looks like it is running
# backwards - so the deadband is applied to the instantaneous value.
FACING_TURN_SPEED = 26.0   # px/s needed to turn around
# A single frame faster than this is a snap or a teleport, not travel.
FACING_MAX_SPEED = 4000.0

# ------------------------------------------------------------------ sizes ---
# Source art is 32x32 for the pet and 16x16 for the props. Keeping the on-
# screen sizes at whole multiples of those means the nearest-neighbour upscale
# lands exactly on pixel boundaries, which is what keeps the art crisp.
PET_ART = 32
PROP_ART = 16
PIXEL_SCALE = 3

# Roughly how tall the pet should be on screen. The real size is the nearest
# whole multiple of whatever artwork is actually installed, so a sprite pack
# with a different frame size still renders at a crisp integer scale.
PET_TARGET_SIZE = 96

PET_SIZE = PET_ART * PIXEL_SCALE    # 96, the built-in art's size
TOY_SIZE = PROP_ART * PIXEL_SCALE   # 48
FOOD_SIZE = PROP_ART * PIXEL_SCALE  # 48
PIP_SIZE = PROP_ART * 2             # small hunger indicator over the pet
HITBOX_PAD = 6     # extra pixels around a sprite that still count as a click

# ------------------------------------------------------------------ input ---
MULTI_CLICK_WINDOW = 0.40  # seconds to gather a click burst
TRIPLE_CLICK_COUNT = 3

# ------------------------------------------------------------------ panel ---
PANEL_FADE_AFTER = 10.0    # seconds untouched before the bar goes translucent
PANEL_FADE_OPACITY = 0.35  # how faint it gets
PANEL_FADE_SECONDS = 0.45  # length of the fade itself

# ------------------------------------------------------------------- misc ---
FPS = 60
TRAY_TOOLTIP = "LapPet"

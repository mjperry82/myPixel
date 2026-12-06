"""
Settings for myPixel.py.

config.example.py is the example that is kept in git. To make your own
settings, copy it to config.py and edit that:

    cp config.example.py config.py

config.py is listed in .gitignore, so your changes stay on this Pi and
aren't synced with git. If a new version of config.example.py adds a
setting, copy that setting into your config.py.
"""

import board

LED_PIN = board.D18        # data pin (GPIO18, physical pin 12)
LED_COUNT = 50             # number of LEDs on the string

FADE_STEPS = 8             # steps from off to full brightness (and back down)
FRAME_DELAY = 0.1          # seconds between frames; smaller = faster

# Effects that should run at a different speed from FRAME_DELAY, as
# "effect": seconds between frames. For the waves this is how fast they move
# along the string: 0.05 = 20 LEDs per second, 0.1 = 10 per second.
EFFECT_DELAYS = {
    "wave": 0.05,
    "fullwave": 0.05,
}

TWINKLE_LIGHTS = 5         # "twinkle": how many LEDs are twinkling at a time
TWINKLE_ON_FRAMES = 13     # "twinkle": frames each LED stays on
TWINKLE_OFF_FRAMES = 3     # "twinkle": frames it is off before the next LED
                           # lights (at least 1)
RANDOM_CHANGES = 3         # "random": how many LEDs change color each frame

# What to play, in order, as (effect, cycles) or (effect, cycles, direction).
# direction is "forward" (from LED 0 to the end of the string) or "reverse"
# (from the end back to LED 0); it is "forward" if you leave it out.
# After the last entry, the random effects below are played, then it starts
# again from the top.
#   "wave":     cycles = number of pulses sent down the string. After the
#               last one, it waits for the pulses to travel off the end.
#   "fullwave": cycles = number of times the string fills and empties.
#   "twinkle":  cycles = number of times each twinkling LED blinks on and
#               off (each blink is TWINKLE_ON_FRAMES + TWINKLE_OFF_FRAMES,
#               16 frames with the default settings).
#   "random":   cycles = how long it runs, in 16-frame blocks (16 frames is
#               1.6 seconds with a 0.1 second frame delay). It also fades
#               in at the start and out at the end.
#   "all":      cycles = number of whole-string fades.
# Use None for cycles to run that effect forever, e.g. [("wave", None)].
PLAYLIST = [
    ("wave", 3),
    ("wave", 3, "reverse"),
    ("fullwave", 1),
    ("fullwave", 1, "reverse"),
    ("twinkle", 6),
    ("random", 10),
    ("all", 2),
]

# After each pass through the playlist, this many randomly chosen effects
# are played before the playlist starts again. 0 = playlist only.
RANDOM_EFFECTS = 10

# How the random effects are chosen, one line per effect:
#   (effect, chance, fewest cycles, most cycles, can be reversed)
# chance is the percentage of the time the effect is chosen (they should add
# up to 100). The number of cycles is picked at random between fewest and
# most (including both). An effect that can be reversed runs backwards
# REVERSE_CHANCE of the time.
RANDOM_CHOICES = [
    ("twinkle", 25, 5, 20, False),
    ("random", 25, 5, 20, False),
    ("wave", 25, 4, 10, True),
    ("fullwave", 12.5, 1, 1, True),    # fullwave + all share the last 25%
    ("all", 12.5, 2, 5, False),
]

REVERSE_CHANCE = 0.5       # how often a reversible random effect is reversed

# Colors are written in the order your string expects. Your string seems to
# take (green, red, blue), which is why red is written (0, 255, 0). If you'd
# rather write normal (red, green, blue) values, add pixel_order=neopixel.RGB
# where the string is created in main() in myPixel.py and swap the first two
# numbers in each color below.
red = (0, 255, 0)
green = (255, 0, 0)
blue = (0, 0, 255)
white = (185, 185, 160)
yellow = (127, 255, 0)
orange = (63, 255, 0)

# Two palettes. Each time an effect starts, one of them is chosen (the
# primary about 2 times out of 3), and that run of the effect only uses
# colors from that palette. A color can be in both palettes.
primary_colors = (
    red,
    green,
    white,
)

secondary_colors = (
    red,
    green,
    blue,
    orange,
    yellow,
)

PRIMARY_CHANCE = 2 / 3     # how often the primary palette is used (0 to 1)

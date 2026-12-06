#!/usr/bin/env python3
"""
Light effects for a 50-LED NeoPixel / WS2811 string on a Raspberry Pi.

Effects:

"wave" - a fade that travels down the string. Each LED fades from off up to
    full brightness in 8 steps, then back down to off in 8 steps. LED 0
    starts first, LED 1 starts one frame later, LED 2 one frame after that,
    and so on:

        frame 1:  LED0=step 1
        frame 2:  LED0=step 2  LED1=step 1
        frame 3:  LED0=step 3  LED1=step 2  LED2=step 1
        ...

    Every 16 frames LED 0 starts a new pulse with a new random color, and
    that color follows the pulse down the string.

"fullwave" - one color fills the string. The LEDs fade on one after another
    from the start of the string and stay on. Once they're all on, they fade
    off one after another, again starting from the start of the string. Then
    it repeats with a new color.

"twinkle" - 5 random LEDs at a time, each a random color, blink on and off
    (no fading). When one finishes, a different random LED takes its place.

"random" - every LED on, with LEDs changing to a different random color all
    the time.

"all" - every LED fades in and out together, all the same color, with a new
    random color for each fade.

"wave" and "fullwave" can also run backwards, from the end of the string to
the beginning.

The settings are in config.py (see config.example.py). PLAYLIST there says
which effects to run, for how many cycles each, and in which direction.
main() plays it once, then plays RANDOM_EFFECTS randomly chosen effects (see
RANDOM_CHOICES), and then starts over with the playlist.
Every effect finishes with the string dark, so the switch from one effect to
the next is clean. A color is never picked twice in a row, even across a
switch.

How the code is laid out: EffectState and Twinkle (classes) only hold data.
All the work is done by functions: new_state() creates the data for an
effect, and the step_...() functions draw one frame of each effect.

First time: cp config.example.py config.py   (then edit config.py)
Run with:   sudo python3 myPixel.py          (GPIO18 needs root)
Stop with:  Ctrl+C  (the LEDs are switched off on the way out)
"""

import sys
from dataclasses import dataclass, field
from random import choice, choices, randint, random, randrange
from time import sleep

import neopixel

# ---------------------------------------------------------------------------
# Settings - read from config.py. Change them there, not here.
# ---------------------------------------------------------------------------

try:
    import config
except ModuleNotFoundError as error:
    if error.name != "config":
        raise
    sys.exit("config.py not found. Make one from the example with:\n"
             "    cp config.example.py config.py")

LED_PIN = config.LED_PIN
LED_COUNT = config.LED_COUNT
FADE_STEPS = config.FADE_STEPS
FRAME_DELAY = config.FRAME_DELAY
EFFECT_DELAYS = config.EFFECT_DELAYS
TWINKLE_LIGHTS = config.TWINKLE_LIGHTS
TWINKLE_ON_FRAMES = config.TWINKLE_ON_FRAMES
TWINKLE_OFF_FRAMES = config.TWINKLE_OFF_FRAMES
RANDOM_CHANGES = config.RANDOM_CHANGES
PLAYLIST = config.PLAYLIST
RANDOM_EFFECTS = config.RANDOM_EFFECTS
RANDOM_CHOICES = config.RANDOM_CHOICES
REVERSE_CHANCE = config.REVERSE_CHANCE
primary_colors = config.primary_colors
secondary_colors = config.secondary_colors
PRIMARY_CHANCE = config.PRIMARY_CHANCE

# Directions for playlist entries.
FORWARD = "forward"        # from the start of the string (LED 0) to the end
REVERSE = "reverse"        # from the end of the string back to LED 0


# ---------------------------------------------------------------------------
# How a fade works
# ---------------------------------------------------------------------------
# A fade (one "cycle" of "wave" or "all") is 16 frames long. Each
# frame has a position in it:
#
# Fading up:
#   position: 0    1    2    3    4    5    6    7    8
#   level:    0    1    2    3    4    5    6    7    8
#   (255 ->)  0    31   63   95   127  159  191  223  255
#
# Fading down:
#   position: 9    10   11   12   13   14   15
#   level:    7    6    5    4    3    2    1
#
# After position 15 it goes back to 0 (off) and the next fade starts. The
# "0 at the end" of one fade is the "0 at the start" of the next, so each
# cycle is 16 frames, not 17, and the LED doesn't sit dark for two frames
# between fades.
#
# The brightness of each color channel is  channel * level / 8  (rounded
# down).

CYCLE = 2 * FADE_STEPS     # 16 frames per fade cycle
OFF = (0, 0, 0)


# ---------------------------------------------------------------------------
# Data - these classes only hold values; they have no code of their own
# ---------------------------------------------------------------------------

@dataclass
class Twinkle:
    """One twinkling light in the "twinkle" effect."""
    led: int = -1              # which LED it is on (-1 = none picked yet)
    color: tuple = OFF         # its color at full brightness
    start: int = 0             # frame its current blink started
    blinks: int = 0            # how many blinks it has finished


@dataclass
class EffectState:
    """Everything one effect needs to remember between frames."""
    effect: str                # name of the effect, e.g. "wave"
    count: int                 # number of LEDs
    palette: tuple             # colors to choose from for this run
    cycles: object = None      # how many cycles to run (None = forever)
    reverse: bool = False      # True = run from the end of the string
    frame: int = 0             # goes up by 1 every frame
    done: bool = False         # True once all the cycles have finished
    last_color: object = None  # the most recently picked color
    # Color of cycle 0, cycle 1, ... ("wave", "fullwave", "all")
    cycle_colors: list = field(default_factory=list)
    # The twinkling lights ("twinkle")
    twinkles: list = field(default_factory=list)
    # The current color of each LED ("random")
    led_colors: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers used by the effects
# ---------------------------------------------------------------------------

def fade_level(pos):
    """Turn a cycle position (0-15) into a fade level (0..8..1)."""
    if pos <= FADE_STEPS:
        return pos                 # going up:   0, 1, 2 ... 8
    return CYCLE - pos             # going down: 7, 6 ... 1


def clamp(value, low, high):
    """Keep value between low and high."""
    return max(low, min(value, high))


def scale_color(color, level):
    """Dim a full-brightness color to a level (0 = off, FADE_STEPS = full)."""
    return tuple(channel * level // FADE_STEPS for channel in color)


def choose_palette():
    """Choose the palette for one run of an effect: the primary palette
    PRIMARY_CHANCE of the time (about 2 in 3), otherwise the secondary."""
    if random() < PRIMARY_CHANCE:
        return primary_colors
    return secondary_colors


def next_color(palette, current):
    """Pick a random color from the palette that isn't the current one.

    current can be None (nothing shown yet), which allows any color.
    """
    others = [c for c in palette if c != current]
    if not others:
        # The palette has only one color: it has to repeat.
        others = list(palette)
    return choice(others)


def pick_color(state):
    """Pick a new color, different from the last one picked, and remember
    it as the last one."""
    state.last_color = next_color(state.palette, state.last_color)
    return state.last_color


def color_for(state, cycle):
    """Color of a given cycle, picking new colors as they're needed."""
    while len(state.cycle_colors) <= cycle:
        state.cycle_colors.append(pick_color(state))
    return state.cycle_colors[cycle]


def set_led(pixels, state, i, color):
    """Set LED i, counting from the end of the string when reversed."""
    if state.reverse:
        i = state.count - 1 - i
    pixels[i] = color


# ---------------------------------------------------------------------------
# Effects - each step_...() function draws one frame of its effect.
# state.frame has already been moved on by 1 when it is called (the first
# frame is 1), and pixels.show() is called afterwards. Each one sets
# state.done when its cycles have finished.
# ---------------------------------------------------------------------------

def step_wave(state, pixels):
    """A fade pulse that travels down the string, one LED per frame."""
    for i in range(state.count):
        # LED i is i frames behind LED 0, so it shows what LED 0 showed
        # i frames ago. t is "how far LED i has got" in frames.
        t = state.frame - i

        # The first pulse hasn't reached this LED yet: keep it off.
        if t < 0:
            set_led(pixels, state, i, OFF)
            continue

        # Which pulse this LED is on, and where it is in that pulse.
        cycle = t // CYCLE
        pos = t % CYCLE

        # All the pulses we were asked for have already passed this LED:
        # keep it off.
        if state.cycles is not None and cycle >= state.cycles:
            set_led(pixels, state, i, OFF)
            continue

        # Position 0 is dark, so a new pulse's color only appears while the
        # LED is off - you never see it switch.
        color = scale_color(color_for(state, cycle), fade_level(pos))
        set_led(pixels, state, i, color)

    # Finished once the last LED has completed the last pulse.
    if state.cycles is not None:
        last_frame = state.cycles * CYCLE + (state.count - 1)
        state.done = state.frame >= last_frame


def full_wave_length(count):
    """Frames in one "fullwave" cycle: filling the string, then emptying
    it."""
    return 2 * (FADE_STEPS + count - 1)


def step_full_wave(state, pixels):
    """The string fills with one color, one LED after another, then empties
    the same way."""
    length = full_wave_length(state.count)

    # Which cycle we're on, and t = frame within that cycle (1 to length).
    cycle = (state.frame - 1) // length
    t = (state.frame - 1) % length + 1

    # The frame (within the cycle) when the last LED reaches full. The
    # fading off starts on the frame after that.
    all_on = FADE_STEPS + state.count - 1

    color = color_for(state, cycle)
    for i in range(state.count):
        # LED i starts fading on at frame i, and is full 8 frames later.
        up = clamp(t - i, 0, FADE_STEPS)
        # It starts fading off at frame all_on + i, and is off 8 frames
        # later.
        down = clamp(t - all_on - i, 0, FADE_STEPS)
        set_led(pixels, state, i, scale_color(color, up - down))

    # Finished when the last LED of the last cycle has faded off.
    if state.cycles is not None:
        state.done = state.frame >= state.cycles * length


def step_twinkle(state, pixels):
    """TWINKLE_LIGHTS random LEDs at a time blink on and off.

    Each blink is TWINKLE_ON_FRAMES + TWINKLE_OFF_FRAMES frames long:
    position 0 is off (a new LED and color are picked here), positions 1 to
    TWINKLE_ON_FRAMES are on at full brightness, and the rest are off.
    """
    blink = TWINKLE_ON_FRAMES + TWINKLE_OFF_FRAMES

    # First frame: set up the twinkling lights. Their start times are
    # spread over one blink so they don't all blink together.
    if not state.twinkles:
        for k in range(TWINKLE_LIGHTS):
            start = 1 + k * blink // TWINKLE_LIGHTS
            state.twinkles.append(Twinkle(start=start))

    pixels.fill(OFF)
    for tw in state.twinkles:
        pos = state.frame - tw.start

        # Not started yet.
        if pos < 0:
            continue

        # Finished a blink: count it and start the next one on a new LED.
        if pos == blink:
            tw.blinks += 1
            tw.led = -1
            tw.start = state.frame
            pos = 0

        # Done all its blinks: leave it off.
        if state.cycles is not None and tw.blinks >= state.cycles:
            continue

        # Start of a blink (it's off here): pick an LED that no other
        # twinkle is using, and a new color.
        if tw.led < 0:
            in_use = [other.led for other in state.twinkles]
            free = [i for i in range(state.count) if i not in in_use]
            tw.led = choice(free)
            tw.color = pick_color(state)

        # On (full brightness) for TWINKLE_ON_FRAMES frames, then off.
        if 1 <= pos <= TWINKLE_ON_FRAMES:
            set_led(pixels, state, tw.led, tw.color)

    # Finished when every twinkle has done all its blinks.
    if state.cycles is not None:
        state.done = all(tw.blinks >= state.cycles for tw in state.twinkles)


def step_random(state, pixels):
    """All LEDs on, with random LEDs changing color every frame."""
    # First frame: give every LED a random color.
    if not state.led_colors:
        state.led_colors = [next_color(state.palette, None)
                            for _ in range(state.count)]

    # Change a few random LEDs, each to a color different from its own.
    for _ in range(RANDOM_CHANGES):
        i = randrange(state.count)
        state.led_colors[i] = next_color(state.palette, state.led_colors[i])
        state.last_color = state.led_colors[i]

    # Fade in over the first 8 frames, and out over the last 8.
    level = min(state.frame, FADE_STEPS)
    if state.cycles is not None:
        total = state.cycles * CYCLE + 2 * FADE_STEPS
        level = min(level, total - state.frame)
        state.done = state.frame >= total

    for i in range(state.count):
        set_led(pixels, state, i, scale_color(state.led_colors[i], level))


def step_all(state, pixels):
    """Fades the whole string in and out together, all one color."""
    cycle = state.frame // CYCLE
    pos = state.frame % CYCLE

    # Position 0 is dark, so the change to a new color is never visible.
    pixels.fill(scale_color(color_for(state, cycle), fade_level(pos)))

    # Finished when the last fade has come back down to off.
    if state.cycles is not None:
        state.done = state.frame >= state.cycles * CYCLE


# The effects the playlist can use, and the function that draws each one.
# To add another effect, write a step_...(state, pixels) function like the
# ones above and add it here. If it needs to remember something new, add a
# field for it to EffectState.
EFFECTS = {
    "wave": step_wave,
    "fullwave": step_full_wave,
    "twinkle": step_twinkle,
    "random": step_random,
    "all": step_all,
}


# ---------------------------------------------------------------------------
# Running effects
# ---------------------------------------------------------------------------

def new_state(effect, count, cycles=None, direction=FORWARD,
              previous_color=None):
    """Create the data for one run of an effect.

    previous_color is the last color the previous effect used, so the first
    color here can be different from it.
    The palette for this run is chosen here, and stays the same until the
    effect finishes.
    """
    if effect not in EFFECTS:
        raise ValueError("unknown effect: " + repr(effect))
    if direction not in (FORWARD, REVERSE):
        raise ValueError("unknown direction: " + repr(direction))
    return EffectState(effect=effect, count=count,
                       palette=choose_palette(),
                       cycles=cycles, reverse=(direction == REVERSE),
                       last_color=previous_color)


def step(state, pixels):
    """Draw the next frame of an effect and send it to the string."""
    state.frame += 1
    EFFECTS[state.effect](state, pixels)
    # Send all the LEDs at once (pixels is created with auto_write=False).
    pixels.show()


def run_effect(pixels, effect, cycles=None, direction=FORWARD,
               previous_color=None):
    """Run one effect for a number of cycles (None = forever).

    Returns the last color it used, so the next effect can start with a
    different one.
    """
    state = new_state(effect, len(pixels), cycles, direction, previous_color)
    # Seconds between frames: the effect's own speed from EFFECT_DELAYS if
    # it has one, otherwise FRAME_DELAY.
    delay = EFFECT_DELAYS.get(effect, FRAME_DELAY)
    while not state.done:
        step(state, pixels)
        sleep(delay)
    return state.last_color


def random_entry():
    """Choose a random effect using RANDOM_CHOICES.

    Returns a playlist entry: (effect, cycles, direction).
    """
    weights = [line[1] for line in RANDOM_CHOICES]
    effect, _, fewest, most, reversible = choices(RANDOM_CHOICES,
                                                  weights)[0]
    cycles = randint(fewest, most)
    direction = FORWARD
    if reversible and random() < REVERSE_CHANCE:
        direction = REVERSE
    return (effect, cycles, direction)


def play_order(playlist):
    """The effects to play next, one at a time: the playlist once, then
    RANDOM_EFFECTS random ones, then the playlist again, and so on."""
    while True:
        yield from playlist
        for _ in range(RANDOM_EFFECTS):
            yield random_entry()


def main(playlist=PLAYLIST):
    """Play the playlist and the random effects over and over until Ctrl+C.

    playlist is a list of (effect, cycles) or (effect, cycles, direction)
    entries, e.g. [("wave", 3), ("wave", 3, REVERSE)].
    A single effect name also works: main("twinkle") runs it forever
    (there are no random effects after it, because it never finishes).
    """
    if isinstance(playlist, str):
        playlist = [(playlist, None)]

    # auto_write=False: setting pixels[i] doesn't update the string right
    # away. Nothing changes until pixels.show(), so the whole frame updates
    # together.
    pixels = neopixel.NeoPixel(LED_PIN, LED_COUNT, auto_write=False)

    last_color = None
    try:
        for entry in play_order(playlist):
            effect, cycles = entry[0], entry[1]
            direction = entry[2] if len(entry) > 2 else FORWARD
            last_color = run_effect(pixels, effect, cycles, direction,
                                    last_color)
    except KeyboardInterrupt:
        pass
    finally:
        # Turn everything off when the program stops.
        pixels.fill(OFF)
        pixels.show()


if __name__ == "__main__":
    main()

"""The day clock and the phase schedule, decoded from RAM.

Build step 3, measured over seven assisted days (tests/fixtures/assisted-seven-
days.clock.xz) and checked against snapshots:

* A day is 52 **steps** of 256 frames: 13,312 frames, 3 min 42 s.
* ``$B1`` steps down once per 256 frames. Its low six bits count 63..0 but skip
  12 values after step 27, so 52 values are used; its top two bits advance by
  one each day. ``$B0`` counts down every frame underneath it.
* frames left in the day = (51 - step) * 256 + ``$B0`` + 1, exact on every
  frame of all seven days.
* The scenery follows a **fixed schedule, identical every day**, on step
  boundaries. Community guides had the order wrong (they put fog before night)
  and gave no lengths.
"""

from __future__ import annotations

from enum import StrEnum

from . import memory_map as mm

STEP_FRAMES = 256
STEPS_PER_DAY = 52
DAY_FRAMES = STEP_FRAMES * STEPS_PER_DAY  # 13,312

#: Where the low six bits of $B1 skip: values 35..24 (step 28 onwards) are unused.
_SKIP_AFTER = 27
_SKIP = 12


class Phase(StrEnum):
    DAY = "day"
    SNOW = "snow"          # white road; steering is less responsive (manual)
    DUSK = "dusk"          # clear road, the sky darkening
    NIGHT = "night"        # tail lights only, but at every depth
    FOG = "fog"            # cars at depth 4.0 and beyond are not drawn
    DAWN = "dawn"          # visibility back; the day ends at the end of it


#: (first step, last step + 1, phase). Measured; see the module docstring.
SCHEDULE: tuple[tuple[int, int, Phase], ...] = (
    (0, 12, Phase.DAY),
    (12, 20, Phase.SNOW),
    (20, 28, Phase.DUSK),
    (28, 36, Phase.NIGHT),
    (36, 44, Phase.FOG),
    (44, 48, Phase.NIGHT),
    (48, 52, Phase.DAWN),
)


def step_of(clock: int) -> int:
    """The step within the day, 0..51, from the ``$B1`` byte."""
    i = 63 - (clock & 0x3F)
    return i - _SKIP if i > _SKIP_AFTER + _SKIP else i


def step(ram: bytes) -> int:
    return step_of(mm.read(ram, mm.CLOCK))


def frames_left(ram: bytes) -> int:
    """Frames until this day ends: 13,312 on its first frame, 1 on its last."""
    return (STEPS_PER_DAY - 1 - step(ram)) * STEP_FRAMES + mm.read(ram, mm.FRAME_TIMER) + 1


def phase_at(step_index: int) -> Phase:
    for first, end, phase in SCHEDULE:
        if first <= step_index < end:
            return phase
    raise ValueError(f"step {step_index} is outside a day")


def phase(ram: bytes) -> Phase:
    return phase_at(step(ram))


def phase_start(step_index: int) -> int:
    """The step the current phase stretch began on."""
    for first, end, _ in SCHEDULE:
        if first <= step_index < end:
            return first
    raise ValueError(f"step {step_index} is outside a day")

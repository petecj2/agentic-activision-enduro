"""Traffic: the seven car slots decoded into depth and lane.

Build step 3, checked against 1,889 snapshots of a full-throttle day
(tests/fixtures/car-observations.json.xz):

* ``$9B``-``$A1`` are seven depth slots, nearest first. A slot holds at most one
  car; 0 means empty. In the day phase the occupied slots and the cars drawn
  agreed exactly in 97% of snapshots, the rest being the sprite finder's misses.
* **Depth** is continuous: slot + ``$BB``/128. ``$BB`` runs 0..120 in steps of
  8 and wraps at 128 (step 4 corrected step 3, which divided by 256). Falling
  ``$BB`` means traffic approaching; at the wrap every car shifts a slot. A car
  leaving slot 0 has been passed; after a crash cars move back up the slots.
  Screen y falls monotonically with depth, from about 162 at depth 0 to 79 at 6.
* **Lane**: bit 4 clear is the centre lane; with bit 4 set, bit 0 picks the
  right (1) or left (0) lane. Measured across the road (-0.5 left edge, +0.5
  right edge): centre -0.03, left -0.25, right +0.20.
* **Visibility**: every slot is drawn in every phase except **fog, which hides
  depth 4.0 and beyond** (drawn: every car to 3.875, 11/21 at 4.0, 0/20 at
  4.25, and 1 in 98 beyond). Masking from 4.0 hides cars the screen half-shows,
  never one it shows clearly.
  Night draws tail lights at every depth, so position and lane stay visible.
  RAM keeps the far cars in fog, which is why the player's-eye view (PLAN §5.3)
  masks them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from . import memory_map as mm
from .phases import Phase

SLOTS = 7

#: ``$BB`` wraps here: one slot of depth.
SCROLL_PERIOD = 128


class Lane(StrEnum):
    LEFT = "left"
    CENTRE = "centre"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class Car:
    slot: int          # 0 nearest .. 6 farthest
    depth: float       # slot + $BB/128: continuous distance ahead, in slots
    lane: Lane
    raw: int           # the slot byte, for whoever decodes bits 5-7


def lane_of(byte: int) -> Lane:
    if not byte & 0x10:
        return Lane.CENTRE
    return Lane.RIGHT if byte & 0x01 else Lane.LEFT


def cars(ram: bytes) -> list[Car]:
    """Every car RAM knows about, nearest first. The RAM view: sees through fog."""
    base = mm.CAR_SLOTS.addr - mm.RAM_BASE
    frac = mm.read(ram, mm.SCROLL) / SCROLL_PERIOD
    out = []
    for i in range(SLOTS):
        byte = ram[base + i]
        if byte:
            out.append(Car(slot=i, depth=i + frac, lane=lane_of(byte), raw=byte))
    return out


#: How far the player can see, per phase, in depth units. Measured, not guessed.
VISIBLE_DEPTH: dict[Phase, float] = {
    Phase.DAY: float(SLOTS),
    Phase.SNOW: float(SLOTS),
    Phase.DUSK: float(SLOTS),
    Phase.NIGHT: float(SLOTS),
    Phase.FOG: 4.0,
    Phase.DAWN: float(SLOTS),
}


def visible(cars_: list[Car], phase: Phase) -> list[Car]:
    """The player's-eye view: only the cars the screen draws in this phase."""
    limit = VISIBLE_DEPTH[phase]
    return [c for c in cars_ if c.depth < limit]

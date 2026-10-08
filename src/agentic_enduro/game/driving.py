"""How the car and the traffic move: the measured tables a driver plans with.

Build step 4. Measured from 44 recorded games (593,097 frames), 62 hold-position
probe runs and seven assisted days; the analysis scripts are spike/step4_*.py.

* **Traffic speed** is ``$B8`` on the speed scale of ``$96``: 24 on day 1, then
  31, 38, 41, 44, 45, 46. Traffic approaches only when you are faster than that.
* **Closing rate**, in depth per frame, depends only on speed minus traffic
  speed (CLOSING). It is nearly linear, about 1/293 per speed unit, and tails off
  above +30.
* **Contact**: a car crash happens with the car ahead at depth 0.75-1.25 (mostly
  about 1.0), the bottom of its sprite meeting the top of the player's.
* **Contact zones**, in ``player_x``: the band of positions that hits a car in
  each lane (HIT_ZONE). They overlap, so a position clear of all but one lane is
  narrower (LANE_ONLY). Steering left raises ``player_x``.
* **Steering** moves ``player_x`` faster at higher speed (STEER_RATE). The road
  curve (``$A2``: $00 straight, $32 and $CD the two ways) drifts the car only
  about 0.075 per frame, which feedback steering absorbs.
* **Roadside**: contact begins at ``player_x`` about +17 (left) and -19 (right).
"""

from __future__ import annotations

from bisect import bisect_left

from . import memory_map as mm
from .traffic import Lane

#: (speed - traffic speed, depth per frame; positive = traffic approaching).
CLOSING: tuple[tuple[int, float], ...] = (
    (-38, -0.1446), (-34, -0.1301), (-30, -0.1135), (-26, -0.0977), (-22, -0.0812),
    (-18, -0.0682), (-14, -0.0555), (-10, -0.0394), (-6, -0.0245), (-2, -0.0097),
    (2, 0.0045), (6, 0.0182), (10, 0.0310), (14, 0.0439), (18, 0.0539),
    (22, 0.0686), (26, 0.0791), (30, 0.0900), (34, 0.1000), (38, 0.1094),
    (42, 0.1189), (46, 0.1277), (50, 0.1345), (54, 0.1437), (58, 0.1478), (62, 0.1575),
)

#: Depth of the car ahead at contact.
CONTACT_DEPTH = 1.0

#: player_x bands that collide with a car in each lane (inclusive). Measured from
#: transits: the nearest car crossing depth 1.0 while closing, and whether a crash
#: followed (spike/step4_zones.py). Edges are set where crashes pass about 10%:
#: left 26% at +2 and 100% from +6; right 100% to -8, 18% at -5, 6% at -4;
#: centre about 100% from -10 to +7, 30% at +8, 8% at +9.
HIT_ZONE: dict[Lane, tuple[int, int]] = {
    Lane.LEFT: (1, 40),
    Lane.CENTRE: (-12, 9),
    Lane.RIGHT: (-40, -4),
}

#: Where to hold the car to be in one lane only: the middle of the band that is
#: clear of the other two lanes and short of the roadside. The centre band is
#: narrow: -3 to 0.
LANE_X: dict[Lane, int] = {Lane.LEFT: 13, Lane.CENTRE: -2, Lane.RIGHT: -16}

ROADSIDE_LEFT_X = 17
ROADSIDE_RIGHT_X = -19

#: (speed band floor, player_x per frame with a steer held).
STEER_RATE: tuple[tuple[int, float], ...] = ((0, 0.23), (20, 0.37), (40, 0.57))


def traffic_speed(ram: bytes) -> int:
    return mm.read(ram, mm.TRAFFIC_SPEED)


def closing(relative_speed: float) -> float:
    """Depth per frame at which traffic approaches (negative: it pulls away)."""
    xs = [r for r, _ in CLOSING]
    if relative_speed <= xs[0]:
        return CLOSING[0][1]
    if relative_speed >= xs[-1]:
        return CLOSING[-1][1]
    i = bisect_left(xs, relative_speed)
    (x0, y0), (x1, y1) = CLOSING[i - 1], CLOSING[i]
    return y0 + (y1 - y0) * (relative_speed - x0) / (x1 - x0)


def steer_rate(speed: int) -> float:
    rate = STEER_RATE[0][1]
    for floor, r in STEER_RATE:
        if speed >= floor:
            rate = r
    return rate


def hits(player_x: int, lane: Lane) -> bool:
    lo, hi = HIT_ZONE[lane]
    return lo <= player_x <= hi

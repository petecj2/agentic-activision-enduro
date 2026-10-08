"""Roll the race forward a second or two under a plan, with the step 4 models.

A plan is a lane to head for and a pedal policy. The rollout moves the player
across the road at the measured steering rate, changes speed at the measured
accelerating and braking rates, and moves every visible car by the measured
closing rate. It reports whether the plan crashes, when, and how many cars it
passes. A driver that tries every plan each decision and keeps the best one
sees a trap forming while there is still a way out: the case the margin rule
drove into (AGENT-LADDER §4.4).

What it does not model: cars hidden by fog emerging, cars changing lanes (they
don't, in RAM), and the road curve's drift (the steering feedback absorbs it).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from . import driving
from .traffic import Car, Lane

#: Room ahead when no car is in the lane: past the farthest slot.
OPEN = 8.0

#: (speed band floor, speed change per frame), measured from recorded games.
ACCEL_RATE: tuple[tuple[int, float], ...] = ((0, 0.25), (40, 0.18), (50, 0.12))
BRAKE_RATE = 0.8

#: The brake plan drops this far below traffic speed, so a blocking group pulls
#: away and reshuffles: Larry Miller's "slow down... let them disappear back into
#: the distance". Braking only to traffic speed left a car stuck at equal speed
#: beside a group for a whole day (paced-dodger, seed 102, day 6).
DROP_BACK = 8

#: Depth band in which a car in your hit zone means a crash. Contact proper is
#: at about 1.0 (0.75-1.25); below that the car is alongside, and moving into
#: its zone side-swipes it.
CONTACT_FAR = 1.25
CONTACT_NEAR = 0.0


class PedalPlan(StrEnum):
    GO = "go"          # accelerate to the target speed, then hold it
    HOLD = "hold"      # keep the current speed
    BRAKE = "brake"    # brake to below traffic speed (DROP_BACK), then hold


@dataclass(frozen=True, slots=True)
class Plan:
    lane: Lane
    pedal: PedalPlan


@dataclass(frozen=True, slots=True)
class Outcome:
    crash_at: int | None   # frame of the first crash, None if the plan is clean
    passed: int            # cars that went past within the horizon
    end_speed: float
    gained: float          # depth closed on the traffic over the horizon
    room: float            # open road ahead in the plan's lane at the end (OPEN if none)


def brake_floor(traffic_speed: int) -> int:
    return max(6, traffic_speed - DROP_BACK)


def accel_rate(speed: float) -> float:
    rate = ACCEL_RATE[0][1]
    for floor, r in ACCEL_RATE:
        if speed >= floor:
            rate = r
    return rate


def rollout(plan: Plan, *, x: float, speed: float, cars: list[Car], traffic_speed: int,
            target_speed: int, horizon: int, step: int = 2) -> Outcome:
    """Simulate ``horizon`` frames, ``step`` frames at a time."""
    depths = [c.depth for c in cars]
    lanes = [c.lane for c in cars]
    target_x = driving.LANE_X[plan.lane]
    floor = brake_floor(traffic_speed)
    passed = 0
    gained = 0.0
    gone = [False] * len(depths)
    for t in range(step, horizon + 1, step):
        # pedal
        if plan.pedal is PedalPlan.GO and speed < target_speed:
            speed = min(target_speed, speed + accel_rate(speed) * step)
        elif plan.pedal is PedalPlan.BRAKE and speed > floor:
            speed = max(floor, speed - BRAKE_RATE * step)
        # steering
        dx = target_x - x
        move = driving.steer_rate(int(speed)) * step
        x += max(-move, min(move, dx))
        # traffic
        close = driving.closing(speed - traffic_speed) * step
        gained += close
        xi = round(x)
        for k in range(len(depths)):
            if gone[k]:
                continue
            depths[k] -= close
            if close <= 0:
                continue  # traffic pulling away: nothing to hit, nothing passed
            if depths[k] < CONTACT_NEAR:
                gone[k] = True
                passed += 1
            elif depths[k] <= CONTACT_FAR and driving.hits(xi, lanes[k]):
                return Outcome(crash_at=t, passed=passed, end_speed=speed, gained=gained, room=0.0)
    ahead = [d for d, lane, g in zip(depths, lanes, gone) if not g and lane is plan.lane and d > 0]
    room = min(ahead, default=OPEN)
    return Outcome(crash_at=None, passed=passed, end_speed=speed, gained=gained, room=room)

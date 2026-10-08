"""The rollout model, the lookahead dodger's choices, and paced-dodger's targets."""

from __future__ import annotations

from agentic_enduro.agents.dodger import Dodger
from agentic_enduro.agents.paced import PacedDodger
from agentic_enduro.game import driving
from agentic_enduro.game import memory_map as mm
from agentic_enduro.game.lookahead import OPEN, PedalPlan, Plan, rollout
from agentic_enduro.game.phases import Phase
from agentic_enduro.game.race import Collision, Mode, RaceView
from agentic_enduro.game.traffic import Car, Lane
from agentic_enduro.mame.protocol import Pedal

CENTRE, LEFT, RIGHT = 0x26, 0x16, 0x17


def run(plan, cars, *, x=None, speed=60, traffic=24, horizon=90):
    x = driving.LANE_X[Lane.CENTRE] if x is None else x
    return rollout(plan, x=x, speed=speed, cars=cars, traffic_speed=traffic,
                   target_speed=80, horizon=horizon)


def test_open_road_gains_ground_and_has_room():
    o = run(Plan(Lane.CENTRE, PedalPlan.GO), [])
    assert o.crash_at is None and o.gained > 0 and o.room == OPEN


def test_a_car_ahead_crashes_the_plan_that_stays_and_not_the_one_that_moves():
    cars = [Car(5, 5.0, Lane.CENTRE, CENTRE)]
    assert run(Plan(Lane.CENTRE, PedalPlan.GO), cars).crash_at is not None
    clear = run(Plan(Lane.LEFT, PedalPlan.GO), cars)
    assert clear.crash_at is None and clear.passed == 1


def test_too_late_to_move_is_a_crash_too():
    """A car at depth 3 reaches contact in ~17 frames at this speed; leaving the
    centre's hit zone takes ~26. The rollout must see that the escape fails."""
    cars = [Car(3, 3.0, Lane.CENTRE, CENTRE)]
    assert run(Plan(Lane.LEFT, PedalPlan.GO), cars).crash_at is not None


def test_traffic_pulling_away_cannot_hit_you():
    cars = [Car(1, 1.1, Lane.CENTRE, CENTRE)]
    o = run(Plan(Lane.CENTRE, PedalPlan.HOLD), cars, speed=16, traffic=24)
    assert o.crash_at is None and o.gained < 0


def test_room_is_the_nearest_car_in_the_plans_lane():
    cars = [Car(5, 5.0, Lane.LEFT, LEFT), Car(6, 6.5, Lane.LEFT, LEFT)]
    o = run(Plan(Lane.LEFT, PedalPlan.HOLD), cars, speed=24)
    assert abs(o.room - 5.0) < 0.3   # closing isn't exactly 0 at equal speed


def view(cars: dict[int, int], *, x: int, speed: int, scroll: int = 0, traffic: int = 24,
         day: int = 1, cars_left: int = 200, frames_left: int = 10_000) -> RaceView:
    ram = bytearray(128)
    for slot, byte in cars.items():
        ram[mm.CAR_SLOTS.addr - mm.RAM_BASE + slot] = byte
    ram[mm.SCROLL.addr - mm.RAM_BASE] = scroll
    ram[mm.TRAFFIC_SPEED.addr - mm.RAM_BASE] = traffic
    return RaceView(0, Mode.RACING, day, cars_left, speed, x, Collision.NONE, Phase.DAY,
                    frames_left, bytes(ram))


def test_boxed_in_at_traffic_speed_it_does_not_just_hold():
    """The stalemate from the trials: right lane, a car ahead at 1.62, a car
    alongside in the centre at 0.62, all at traffic speed, the left lane open.
    Holding is clean and gains nothing; the dodger must work its way out."""
    d = Dodger()
    d.plan = Plan(Lane.RIGHT, PedalPlan.HOLD)
    v = view({0: CENTRE, 1: RIGHT}, x=driving.LANE_X[Lane.RIGHT], speed=24, scroll=80)
    plan = d.choose(v)
    assert plan != Plan(Lane.RIGHT, PedalPlan.HOLD)
    assert plan.lane is not Lane.RIGHT or plan.pedal is PedalPlan.BRAKE


def test_paced_cruises_at_traffic_speed_once_the_quota_is_met():
    p = PacedDodger()
    p.act(view({}, x=-2, speed=60, traffic=31, day=2, cars_left=0))
    assert p.target_speed == 31


def test_paced_runs_fast_when_behind_and_steady_when_ahead():
    p = PacedDodger(fast=90, steady=75)
    p.act(view({}, x=-2, speed=60, cars_left=150, frames_left=6_000))   # behind
    assert p.target_speed == 90
    p.act(view({}, x=-2, speed=60, cars_left=20, frames_left=10_000))   # ahead
    assert p.target_speed == 75
    c = p.act(view({}, x=-2, speed=85, cars_left=20, frames_left=10_000))
    assert c.pedal is Pedal.BRAKE   # the target came down: slow to it

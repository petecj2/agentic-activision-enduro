"""The step 4 driving tables, and the dodger's decisions on hand-built frames."""

from __future__ import annotations

import pytest

from agentic_enduro.agents.margin_dodger import MarginDodger as Dodger
from agentic_enduro.game import driving
from agentic_enduro.game import memory_map as mm
from agentic_enduro.game.phases import Phase
from agentic_enduro.game.race import Collision, Mode, RaceView
from agentic_enduro.game.traffic import Lane
from agentic_enduro.mame import protocol
from agentic_enduro.mame.protocol import Pedal, Steer


def test_closing_is_zero_at_traffic_speed_and_monotonic():
    assert abs(driving.closing(0)) < 0.005
    xs = range(-40, 70, 3)
    rates = [driving.closing(r) for r in xs]
    assert rates == sorted(rates)
    assert driving.closing(-100) == driving.CLOSING[0][1]   # clamped, not extrapolated
    assert driving.closing(100) == driving.CLOSING[-1][1]


def test_steering_is_faster_at_speed():
    assert driving.steer_rate(10) < driving.steer_rate(30) < driving.steer_rate(80)


@pytest.mark.parametrize("lane", list(Lane))
def test_each_lane_position_is_in_its_own_zone_only(lane):
    x = driving.LANE_X[lane]
    assert [other for other in Lane if driving.hits(x, other)] == [lane]
    assert driving.ROADSIDE_RIGHT_X < x < driving.ROADSIDE_LEFT_X


def view(cars: dict[int, int], *, x: int, speed: int = 80, phase: Phase = Phase.DAY,
         scroll: int = 0, traffic_speed: int = 24) -> RaceView:
    """A racing frame with cars in the given slots (slot -> slot byte)."""
    ram = bytearray(128)
    for slot, byte in cars.items():
        ram[mm.CAR_SLOTS.addr - mm.RAM_BASE + slot] = byte
    ram[mm.SCROLL.addr - mm.RAM_BASE] = scroll
    ram[mm.TRAFFIC_SPEED.addr - mm.RAM_BASE] = traffic_speed
    return RaceView(0, Mode.RACING, 1, 200, speed, x, Collision.NONE, phase, 10_000, bytes(ram))


CENTRE, LEFT, RIGHT = 0x26, 0x16, 0x17


def test_an_empty_road_means_hold_the_lane_and_accelerate():
    d = Dodger(target_speed=80)
    c = d.act(view({}, x=driving.LANE_X[Lane.CENTRE], speed=60))
    assert (d.lane, c.steer, c.pedal) == (Lane.CENTRE, Steer.NONE, Pedal.ACCEL)


def test_a_car_ahead_in_the_lane_sends_it_to_a_free_one():
    d = Dodger()
    c = d.act(view({3: CENTRE}, x=driving.LANE_X[Lane.CENTRE]))
    assert d.lane in (Lane.LEFT, Lane.RIGHT)
    assert c.steer is (Steer.LEFT if d.lane is Lane.LEFT else Steer.RIGHT)


def test_it_never_cuts_in_beside_a_car():
    """Centre blocked ahead; a car alongside on the left; the right is free."""
    d = Dodger()
    d.act(view({0: LEFT, 3: CENTRE}, x=driving.LANE_X[Lane.CENTRE]))
    assert d.lane is Lane.RIGHT


def test_the_trap_brakes():
    """In the right lane with a car about to hit, the centre alongside, and the
    left out of reach: the case the first dodger drove into, over and over."""
    d = Dodger()
    d.lane = Lane.RIGHT
    c = d.act(view({0: CENTRE, 1: RIGHT}, x=driving.LANE_X[Lane.RIGHT], scroll=8))
    assert c.pedal is Pedal.BRAKE


def test_fog_hides_cars_from_the_players_eye_view_only():
    far = {5: CENTRE}
    eye = Dodger()
    eye.act(view(far, x=driving.LANE_X[Lane.CENTRE], phase=Phase.FOG))
    ram = Dodger(ram_view=True)
    ram.act(view(far, x=driving.LANE_X[Lane.CENTRE], phase=Phase.FOG))
    assert eye.lane is Lane.CENTRE        # sees nothing, stays
    assert ram.lane is not Lane.CENTRE    # sees the car at depth 5, moves early


def test_snap_requests_a_screenshot():
    assert protocol.action(snap=True) == {"type": "action", "snap": True}

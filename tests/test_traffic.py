"""Car slots against what the screen showed (tests/fixtures/car-observations).

Each fixture row is one occupied slot in one snapshot of a full-throttle day:
[step, slot, $BB, slot byte, drawn (0/1), position across the road or null].
The sprite finder that produced it (spike/cars_vision.py) has its own misses,
mostly at slot 0 where cars sit beside the player's car, so the checks are
agreement rates, not certainties.
"""

from __future__ import annotations

import json
import lzma
from pathlib import Path

import pytest

from agentic_enduro.game import memory_map as mm
from agentic_enduro.game import traffic
from agentic_enduro.game.phases import Phase, phase_at
from agentic_enduro.game.traffic import Lane

FIXTURE = Path(__file__).parent / "fixtures" / "car-observations.json.xz"


@pytest.fixture(scope="module")
def observations():
    return json.loads(lzma.decompress(FIXTURE.read_bytes()))


def test_lanes():
    assert traffic.lane_of(0xA6) is Lane.CENTRE
    assert traffic.lane_of(0x16) is Lane.LEFT
    assert traffic.lane_of(0x97) is Lane.RIGHT


def test_cars_are_decoded_nearest_first_with_continuous_depth():
    ram = bytearray(128)
    ram[mm.CAR_SLOTS.addr - mm.RAM_BASE + 1] = 0x97
    ram[mm.CAR_SLOTS.addr - mm.RAM_BASE + 4] = 0xA6
    ram[mm.SCROLL.addr - mm.RAM_BASE] = 0x40
    cars = traffic.cars(bytes(ram))
    assert [(c.slot, c.depth, c.lane) for c in cars] == [(1, 1.5, Lane.RIGHT), (4, 4.5, Lane.CENTRE)]


def test_scroll_only_takes_sixteen_values(observations):
    assert {r[2] for r in observations} == set(range(0, traffic.SCROLL_PERIOD, 8))


def test_fog_hides_depth_four_and_beyond():
    cars = [traffic.Car(i, i + 0.5, Lane.CENTRE, 0x26) for i in range(7)]
    assert [c.slot for c in traffic.visible(cars, Phase.FOG)] == [0, 1, 2, 3]
    assert traffic.visible(cars, Phase.NIGHT) == cars


def test_lane_decoding_matches_where_cars_are_drawn(observations):
    """Slot 6 is left out: at the horizon the road is a few pixels wide, and
    measured position across it is mostly noise (right-lane cars read as centre)."""
    rows = [r for r in observations if r[5] is not None and r[1] < 6]
    assert len(rows) > 80
    right = 0
    for _, _, _, byte, _, across in rows:
        lane = traffic.lane_of(byte)
        expected = {Lane.LEFT: across < -0.1, Lane.CENTRE: abs(across) <= 0.1,
                    Lane.RIGHT: across > 0.1}[lane]
        right += expected
    assert right / len(rows) >= 0.95


def test_visible_depth_table_matches_the_screen(observations):
    """Beyond slot 0, the table and the screen agree on what is drawn."""
    agree = total = 0
    fog_far = []
    for step, slot, bb, byte, drawn, _ in observations:
        if slot == 0:
            continue
        phase = phase_at(step)
        depth = slot + bb / traffic.SCROLL_PERIOD
        predicted = depth < traffic.VISIBLE_DEPTH[phase]
        agree += predicted == bool(drawn)
        total += 1
        if phase is Phase.FOG and depth >= 4.25:
            fog_far.append(drawn)
    assert agree / total >= 0.95
    # The fog cut is sharp: past 4.25 nothing is drawn.
    assert len(fog_far) > 100 and sum(fog_far) <= 2

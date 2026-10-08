"""The day clock and the frozen phase schedule, against seven recorded days."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agentic_enduro.game import phases
from agentic_enduro.game.phases import Phase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from make_clock_fixture import expand  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "assisted-seven-days.clock.xz"
RACE_START = 71  # the frame the recorded race started on


@pytest.fixture(scope="module")
def days():
    return expand(FIXTURE.read_bytes())


def ram_of(row) -> bytes:
    r = bytearray(128)
    for addr, value in row.items():
        r[addr - 0x80] = value
    return bytes(r)


def test_step_of_skips_twelve_values_after_step_27():
    assert phases.step_of(0xFF) == 0
    assert phases.step_of(0xE4) == 27
    assert phases.step_of(0xD7) == 28   # $E3..$D8 are never used
    assert phases.step_of(0xC0) == 51
    assert phases.step_of(0xBF) == 0    # the next day: top bits moved on


def test_schedule_covers_the_day_without_gaps():
    covered = [s for first, end, _ in phases.SCHEDULE for s in range(first, end)]
    assert covered == list(range(phases.STEPS_PER_DAY))
    assert phases.DAY_FRAMES == 13_312


def test_frames_left_is_exact_on_every_racing_frame(days):
    """Seven days, every frame: the clock decode matches the frame count."""
    racing = [(i, r) for i, r in enumerate(days) if r[0xAF] == 0x00]
    assert len(racing) > 7 * phases.DAY_FRAMES - 10
    for i, row in racing:
        expected = phases.DAY_FRAMES - (i - RACE_START) % phases.DAY_FRAMES
        assert phases.frames_left(ram_of(row)) == expected, f"frame {i}"


def test_days_are_numbered_by_the_clock(days):
    """A new day begins exactly when the clock runs out, seven times over."""
    for i in range(RACE_START + 1, len(days)):
        if days[i][0xAD] != days[i - 1][0xAD] and days[i][0xAF] == 0x00:
            assert phases.frames_left(ram_of(days[i - 1])) == 1
            assert phases.frames_left(ram_of(days[i])) == phases.DAY_FRAMES


def test_scenery_changes_only_on_phase_boundaries_and_identically_every_day(days):
    """The ground byte $BF marks snow and fog; it must change exactly at the
    schedule's boundaries, at the same steps, every day."""
    per_day: dict[int, list[tuple[int, int]]] = {}
    for i in range(RACE_START + 1, len(days)):
        if days[i][0xAF] != 0x00 or days[i][0xBF] == days[i - 1][0xBF]:
            continue
        row = ram_of(days[i])
        per_day.setdefault(days[i][0xAD], []).append((phases.step(row), days[i][0xBF]))
    first = per_day[1]
    assert [s for s, _ in first] == [12, 20, 24, 36, 44]
    assert dict(first)[12] == 0x70 and dict(first)[36] == 0x10   # snow, fog
    for day, changes in per_day.items():
        assert changes == first, f"day {day}"


@pytest.mark.parametrize("step, phase", [
    (0, Phase.DAY), (11, Phase.DAY), (12, Phase.SNOW), (19, Phase.SNOW), (20, Phase.DUSK),
    (28, Phase.NIGHT), (36, Phase.FOG), (43, Phase.FOG), (44, Phase.NIGHT), (48, Phase.DAWN),
    (51, Phase.DAWN),
])
def test_phase_at(step, phase):
    assert phases.phase_at(step) is phase

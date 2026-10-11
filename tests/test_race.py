"""The race state machine: synthetic transitions, then real recorded games."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agentic_enduro.game import memory_map as mm
from agentic_enduro.game import phases
from agentic_enduro.game.race import Collision, Event, Mode, RaceTracker, collision_of

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from make_race_fixture import expand  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def ram(state=0xFF, day=0, cars=0, speed=0, x=0, collision=0) -> bytes:
    r = bytearray(mm.RAM_SIZE)
    for a, v in ((mm.GAME_STATE, state), (mm.DAY, day), (mm.SPEED, speed),
                 (mm.PLAYER_X, x & 0xFF), (mm.COLLISION, collision),
                 (mm.QUOTA_HI, (cars // 100 // 10) * 16 + cars // 100 % 10),
                 (mm.QUOTA_LO, (cars % 100 // 10) * 16 + cars % 10)):
        r[a.addr - mm.RAM_BASE] = v
    return bytes(r)


def clock_bytes(left: int) -> tuple[int, int]:
    """$B1, $B0 for ``left`` frames left in the day (the inverse of phases.frames_left)."""
    step = phases.STEPS_PER_DAY - 1 - (left - 1) // phases.STEP_FRAMES
    low6 = 63 - (step if step <= 27 else step + 12)
    return 0xC0 | low6, (left - 1) % phases.STEP_FRAMES


def with_clock(frames: list[bytes]) -> list[bytes]:
    """Give synthetic frames a consistent day clock: it counts down every frame
    and runs out on the last frame before a new day or game over."""
    lefts = [0] * len(frames)
    nxt = 500
    for i in range(len(frames) - 1, -1, -1):
        a, b = frames[i], frames[i + 1] if i + 1 < len(frames) else None
        ends = b is not None and (
            mm.read(b, mm.DAY) != mm.read(a, mm.DAY)
            or (mm.read(a, mm.GAME_STATE) == 0 and mm.read(b, mm.GAME_STATE) == 0xFF))
        lefts[i] = nxt = 1 if ends else nxt + 1
    out = []
    for f, left in zip(frames, lefts):
        r = bytearray(f)
        r[mm.CLOCK.addr - mm.RAM_BASE], r[mm.FRAME_TIMER.addr - mm.RAM_BASE] = clock_bytes(left)
        out.append(bytes(r))
    return out


def feed(frames: list[bytes], *, clock: bool = True) -> RaceTracker:
    t = RaceTracker()
    for i, f in enumerate(with_clock(frames) if clock else frames):
        t.update(i, f)
    return t


def events(t: RaceTracker) -> list[Event]:
    return [e for _, e, _ in t.events]


START = [ram(), ram(0x01), ram(0x00, 1, 200, 6)]


def test_attract_starting_racing_game_over():
    t = feed(START + [ram(0x00, 1, 200, 6), ram(0xFF, 1, 200)])
    assert events(t) == [Event.RACE_START, Event.GAME_OVER]
    assert t.mode is Mode.GAME_OVER
    assert t.days[0].cars_left_at_end == 200
    assert t.anomalies == []


def test_ff_before_a_race_is_attract_not_game_over():
    t = feed([ram(), ram(), ram()])
    assert t.mode is Mode.ATTRACT and t.events == []


def test_passing_being_passed_and_quota_met():
    frames = START + [ram(0x00, 1, n, 30) for n in (199, 200, 199)] + \
        [ram(0x00, 1, n, 30) for n in range(198, -1, -1)] + [ram(0x00, 1, 0, 30)]
    t = feed(frames)
    assert events(t).count(Event.PASSED_BY) == 1
    assert events(t).count(Event.CAR_PASSED) == 201
    assert Event.QUOTA_MET in events(t)
    assert t.days[0].quota_met_frame is not None
    assert t.anomalies == []


def test_new_day_after_quota_met_counts_as_completed():
    to_zero = [ram(0x00, 1, n) for n in range(199, -1, -1)]
    t = feed(START + to_zero + [ram(0x00, 2, 300), ram(0xFF, 2, 300)])
    assert events(t)[-4:] == [Event.CAR_PASSED, Event.QUOTA_MET, Event.NEW_DAY, Event.GAME_OVER]
    assert [d.day for d in t.days] == [1, 2]
    assert t.days_completed == 1
    assert t.anomalies == []


@pytest.mark.parametrize("frames, needle", [
    (START + [ram(0x00, 1, 150)], "quota jumped"),
    (START + [ram(0x00, 1, 199), ram(0x00, 1, 0)], "quota jumped"),
    (START + [ram(0x00, 1, 1), ram(0x00, 1, 0), ram(0x00, 1, 1)], "rose again"),
    (START + [ram(0x00, 2, 300)], "ended with 200 left"),
    (START + [ram(0x00, 1, 1), ram(0x00, 1, 0), ram(0x00, 3, 300)], "day went 1 -> 3"),
    (START + [ram(0x00, 1, 1), ram(0x00, 1, 0), ram(0x00, 2, 200)], "expected 300"),
    ([ram(), ram(0x00, 1, 200)], "illegal mode change"),
    (START + [ram(0x01, 1, 200)], "illegal mode change"),
    (START + [ram(0x37, 1, 200)], "unknown game state"),
    (START + [ram(0xFF, 2, 200)], "game over changed"),
])
def test_impossible_transitions_are_anomalies(frames, needle):
    t = feed(frames)
    assert any(needle in a for a in t.anomalies), t.anomalies


def test_collisions():
    assert collision_of(0x8E) is collision_of(0x9C) is Collision.CAR
    assert collision_of(0x41) is collision_of(0x52) is Collision.ROADSIDE
    assert collision_of(0x00) is Collision.NONE

    racing = lambda c, s=40: ram(0x00, 1, 200, s, collision=c)  # noqa: E731
    t = feed(START + [racing(0), racing(0x8E, 6), racing(0x86, 6), racing(0x51, 6),
                      racing(0, 6), racing(0x42, 30), racing(0, 30)])
    assert events(t)[1:] == [Event.CRASH, Event.RECOVERED, Event.ROADSIDE, Event.RECOVERED]
    # The roadside tail of a crash is not a second contact.
    assert (t.days[0].crashes, t.days[0].roadside) == (1, 1)


def test_player_x_is_signed():
    t = feed(START + [ram(0x00, 1, 200, 30, x=-22)])
    assert t.view.player_x == -22


# --- real games, recorded through the bridge and cut by tools/make_race_fixture.py

def _replay(name: str) -> RaceTracker:
    return feed(expand((FIXTURES / name).read_bytes()))


def test_recorded_full_throttle_day():
    t = _replay("full-throttle-seed100.race.xz")
    assert t.anomalies == []
    assert t.mode is Mode.GAME_OVER
    (day,) = t.days
    assert (day.passed, day.passed_by, day.crashes, day.roadside) == (137, 79, 26, 46)
    assert day.cars_left_at_end == 142
    # A day is a fixed clock.
    assert day.end_frame - day.start_frame == 13_312


def test_recorded_random_day():
    t = _replay("random-seed100.race.xz")
    assert t.anomalies == []
    (day,) = t.days
    assert (day.passed, day.passed_by, day.cars_left_at_end) == (54, 51, 197)
    assert day.end_frame - day.start_frame == 13_312


def test_recorded_two_day_game_with_a_poked_quota():
    """The quota was poked from 200 to 3 at frame 600 to reach a real day change.
    The poke must be the one and only anomaly."""
    t = _replay("poked-two-days.race.xz")
    assert t.anomalies == ["f600: quota jumped 200 -> 3 within a day"]
    assert [d.day for d in t.days] == [1, 2]
    assert t.days_completed == 1
    assert t.days[1].cars_left_at_end == 299
    assert all(d.end_frame - d.start_frame == 13_312 for d in t.days)


def test_phase_changes_and_the_trophy():
    """The trophy appears when day 5 begins (step 3, from snapshots)."""
    to_zero = [ram(0x00, 1, n) for n in range(199, -1, -1)]
    frames = START + to_zero + [ram(0x00, 2, 300)]
    for day in (3, 4, 5):
        frames += [ram(0x00, day - 1, n) for n in range(299, -1, -1)] + [ram(0x00, day, 300)]
    t = feed(frames)
    assert t.anomalies == []
    trophies = [(f, d) for f, e, d in t.events if e is Event.TROPHY]
    assert len(trophies) == 1 and trophies[0][1] == {"day": 5}
    assert t.view.trophy


def test_a_day_that_ends_early_is_an_anomaly():
    to_zero = [ram(0x00, 1, n) for n in range(199, -1, -1)]
    frames = with_clock(START + to_zero + [ram(0x00, 2, 300)])
    # Wind the clock back 1,000 frames on day 1, so the day ends with time left.
    for k in range(2, len(frames) - 1):
        r = bytearray(frames[k])
        left = phases.frames_left(frames[k]) + 1000
        r[mm.CLOCK.addr - mm.RAM_BASE], r[mm.FRAME_TIMER.addr - mm.RAM_BASE] = clock_bytes(left)
        frames[k] = bytes(r)
    t = feed(frames, clock=False)
    assert any("1001 frames of its clock left" in a for a in t.anomalies), t.anomalies


def test_phase_change_events_follow_the_clock():
    from agentic_enduro.game.phases import Phase
    racing = [ram(0x00, 1, 200) for _ in range(phases.STEP_FRAMES * 13)]
    frames = with_clock(START + racing)
    # with_clock counts down from wherever it must end; restart it at a day's start
    frames = [bytes(f) for f in frames]
    for k, f in enumerate(frames[2:], start=2):
        r = bytearray(f)
        r[mm.CLOCK.addr - mm.RAM_BASE], r[mm.FRAME_TIMER.addr - mm.RAM_BASE] = \
            clock_bytes(phases.DAY_FRAMES - (k - 2))
        frames[k] = bytes(r)
    t = feed(frames, clock=False)
    changes = [d["phase"] for _, e, d in t.events if e is Event.PHASE_CHANGE]
    assert changes == [Phase.SNOW.value]
    assert t.anomalies == []


def test_realtime_tolerates_skipped_frames_and_lockstep_does_not():
    """In realtime the game runs on while the agent decides: a frame can pass
    unreported. Lockstep reports every frame, so a skip there is an anomaly."""
    frames = with_clock(START + [ram(0x00, 1, 200) for _ in range(20)])
    skipped = frames[:10] + frames[11:]          # one frame never reported
    strict = feed(skipped, clock=False)
    assert any("clock went" in a for a in strict.anomalies)
    live = RaceTracker(max_skip=30)
    for i, f in enumerate(skipped):
        live.update(i, f)
    assert live.anomalies == []
    backwards = frames[:10] + [frames[8]] + frames[11:]
    live = RaceTracker(max_skip=30)
    for i, f in enumerate(backwards):
        live.update(i, f)
    assert any("clock went" in a for a in live.anomalies)  # never backwards

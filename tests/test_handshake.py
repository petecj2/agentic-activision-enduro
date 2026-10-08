"""The step 1 driver, end to end against the mock client, and its judgements."""

from __future__ import annotations

from agentic_enduro.game import memory_map as mm
from agentic_enduro.mame import mock
from agentic_enduro.mame.bridge import BridgeServer
from agentic_enduro.mame.handshake import (
    SCRIPT,
    Effect,
    Segment,
    SegmentResult,
    run_scripted_session,
)
from agentic_enduro.mame.protocol import Pedal, Steer


def _session(script=SCRIPT, **mock_kwargs):
    with BridgeServer("127.0.0.1", 0) as server:
        mock.spawn(server.host, server.port, **mock_kwargs)
        server.accept(timeout=5)
        return run_scripted_session(server, script, step_timeout=5.0)


def test_scripted_session_against_mock_passes():
    report = _session()
    passed, problems = report.verdict()
    assert passed, problems
    assert report.exchanges == sum(s.frames for s in SCRIPT)
    assert report.race_started
    assert report.emu_frames_advanced == report.frames_advanced


def test_no_reset_means_no_race_and_no_movement():
    """Inputs only matter once a race is running; the report must say so."""
    script = tuple(Segment(s.name, s.frames, s.steer, s.pedal, False, s.watch, s.effect)
                   for s in SCRIPT)
    report = _session(script)
    passed, problems = report.verdict()
    assert not passed
    assert not report.race_started
    assert any("never started a race" in p for p in problems)
    assert any(p.startswith("accelerate:") for p in problems)


def test_early_hangup_is_reported_not_raised():
    """A dead emulator should produce a FAIL report, not a traceback."""
    report = _session(max_exchanges=5)
    passed, problems = report.verdict()
    assert not passed and problems
    assert report.exchanges < sum(s.frames for s in SCRIPT)


def _result(effect, start, low, high, frames=10):
    seg = Segment("x", frames, Steer.NONE, Pedal.COAST, watch=mm.SPEED, effect=effect)
    return SegmentResult(seg, start=start, end=start, low=low, high=high, frames=frames)


def test_effects_are_judged_on_the_extreme_reached():
    """Holding left raised $AE and then let it fall back in the spike; the rise
    is what proves the input landed."""
    assert _result(Effect.RISES, start=19, low=14, high=23).passed is True
    assert _result(Effect.RISES, start=19, low=14, high=19).passed is False
    assert _result(Effect.FALLS, start=15, low=5, high=15).passed is True
    assert _result(Effect.NONE, start=1, low=1, high=1).passed is None
    assert _result(Effect.RISES, start=0, low=0, high=0, frames=0).passed is False

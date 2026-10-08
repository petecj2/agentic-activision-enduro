"""The play loop against the mock: Reset, button, agent, recorder."""

from __future__ import annotations

import json

import pytest

from agentic_enduro import agents
from agentic_enduro.agents.base import Control
from agentic_enduro.game import memory_map as mm
from agentic_enduro.game.race import Mode
from agentic_enduro.mame import mock
from agentic_enduro.mame.bridge import BridgeServer
from agentic_enduro.mame.protocol import Pedal, Steer
from agentic_enduro.play import Perturbation, play_session
from agentic_enduro.recording import Recorder


def _play(tmp_path, agent="random", seed=3, frames=400):
    with BridgeServer("127.0.0.1", 0) as server:
        mock.spawn(server.host, server.port)
        server.accept(timeout=5)
        recorder = Recorder(tmp_path)
        result = play_session(server, agents.make(agent), seed, recorder,
                              max_frames=frames, step_timeout=5.0)
    recorder.close({"ended": result.ended})
    return result


def test_the_harness_starts_a_race_and_hands_over(tmp_path):
    result = _play(tmp_path)
    assert result.error is None
    assert result.ended == "max_frames"  # the mock day never ends
    assert result.day_reached == 1
    assert result.event_counts == {"race_start": 1}
    assert result.anomalies == []

    controls = (tmp_path / "controls.bin").read_bytes()
    ram = (tmp_path / "ram.bin").read_bytes()
    assert len(controls) == 400 and len(ram) == 400 * 128
    pert = Perturbation.from_seed(3)
    # Nothing is held until the button that starts the race.
    assert set(controls[:pert.button_frame]) == {0}
    assert Control.from_code(controls[pert.button_frame]).pedal is Pedal.ACCEL
    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [e["event"] for e in events] == ["race_start"]


def test_the_opening_steer_overrides_the_agent(tmp_path):
    seed = next(s for s in range(100) if Perturbation.from_seed(s).opening_frames > 5)
    pert = Perturbation.from_seed(seed)
    _play(tmp_path, agent="full-throttle", seed=seed)
    controls = [Control.from_code(c) for c in (tmp_path / "controls.bin").read_bytes()]
    ram = (tmp_path / "ram.bin").read_bytes()
    racing = [c for i, c in enumerate(controls)
              if mm.read(ram[i * 128:(i + 1) * 128], mm.GAME_STATE) == 0x00]
    assert {c.steer for c in racing[:pert.opening_frames]} == {pert.opening_steer}
    assert {c.steer for c in racing[pert.opening_frames:]} == {Steer.NONE}
    assert {c.pedal for c in racing} == {Pedal.ACCEL}


def test_seeds_differ_and_repeat():
    assert Perturbation.from_seed(1) == Perturbation.from_seed(1)
    assert len({(p.reset_frame, p.start_delay) for p in map(Perturbation.from_seed, range(50))}) > 40


@pytest.mark.parametrize("code", range(9))
def test_control_codes_round_trip(code):
    assert Control.from_code(code).code() == code


def test_control_code_zero_is_nothing_held():
    """The recorder writes 0 before the race; it must not read back as a steer."""
    assert Control().code() == 0 and Control.from_code(0) == Control()


def test_random_agent_is_seeded_and_holds_its_choices():
    from agentic_enduro.game.phases import Phase
    from agentic_enduro.game.race import Collision, RaceView
    view = RaceView(0, Mode.RACING, 1, 200, 30, 0, Collision.NONE, Phase.DAY, 13_000, bytes(128))
    a, b = agents.make("random"), agents.make("random")
    a.reset(7), b.reset(7)
    run_a = [a.act(view) for _ in range(300)]
    assert run_a == [b.act(view) for _ in range(300)]
    assert all(len({*run_a[i:i + 15]}) == 1 for i in range(0, 300, 15))
    assert len(set(run_a)) > 3

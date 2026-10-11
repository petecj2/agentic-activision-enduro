"""Play whole games: start MAME, start the race, hand the wheel to an agent.

One MAME process per game, so each starts from power-on.

Starting a race takes two inputs (step 2): Game Reset arms it ($AF goes to $01),
and the button starts it one frame later, but only once Reset is released.
Without the button the race never starts.

The seed varies the game through the perturbation measured in step 0 (30 seeds,
30 distinct games): seeded idle frames before Reset, a seeded wait before the
button, and a seeded opening steer that overrides the agent's steer for the
first frames of the race.
"""

from __future__ import annotations

import random
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from . import agents
from .agents.base import Control
from .config import BridgeConfig
from .game.race import Event, Mode, RaceTracker
from .mame import protocol
from .mame.bridge import BridgeServer
from .mame.launcher import MameProcess
from .mame.protocol import Pedal, Steer
from .recording import Recorder

#: Frames to keep recording after game over, so the record shows it settle.
AFTER_GAME_OVER = 60

#: Frames after the trophy appears to take the badge photograph: one second, so
#: the frame is unambiguously day 5 with the trophy drawn.
TROPHY_SNAP_DELAY = 60

#: In realtime, frames that may pass unreported between two exchanges before the
#: tracker calls it an anomaly. A live game skipped at most one at a time.
REALTIME_MAX_SKIP = 30

#: The perturbation's ranges, as validated in step 0.
IDLE_FRAMES = (30, 150)
OPENING_STEER_FRAMES = (0, 30)
START_DELAY_FRAMES = (0, 30)

#: Matches bridge.lua's PULSE_FRAMES: the button only counts once Reset is up.
RESET_PULSE = 6


@dataclass(slots=True)
class Perturbation:
    reset_frame: int
    start_delay: int
    opening_steer: Steer
    opening_frames: int

    @property
    def button_frame(self) -> int:
        return self.reset_frame + RESET_PULSE + self.start_delay

    @classmethod
    def from_seed(cls, seed: int) -> "Perturbation":
        rng = random.Random(seed)
        return cls(
            reset_frame=rng.randrange(*IDLE_FRAMES),
            start_delay=rng.randrange(*START_DELAY_FRAMES),
            opening_frames=rng.randrange(*OPENING_STEER_FRAMES),
            opening_steer=rng.choice([Steer.LEFT, Steer.RIGHT]),
        )


@dataclass(slots=True)
class GameResult:
    agent: str
    seed: int
    perturbation: dict[str, Any]
    params: dict[str, Any] = field(default_factory=dict)
    frames: int = 0
    wall_s: float = 0.0
    ended: str = "unknown"          # game_over | max_frames | error
    error: str | None = None
    day_reached: int = 0
    days_completed: int = 0
    days: list[dict[str, Any]] = field(default_factory=list)
    event_counts: dict[str, int] = field(default_factory=dict)
    anomalies: list[str] = field(default_factory=list)
    trophy_frame: int | None = None           # the badge: the frame day 5 began
    trophy_snapshot_frame: int | None = None  # when the photograph was requested


def play_session(server: BridgeServer, agent: agents.Agent, seed: int, recorder: Recorder,
                 *, max_frames: int, step_timeout: float = 30.0) -> GameResult:
    """Drive one connected bridge through one game. Shared by MAME and tests."""
    pert = Perturbation.from_seed(seed)
    result = GameResult(agent=agent.name, seed=seed, perturbation={
        "reset_frame": pert.reset_frame, "start_delay": pert.start_delay,
        "opening_steer": pert.opening_steer.value,
        "opening_frames": pert.opening_frames})
    tracker = RaceTracker()
    agent.reset(seed)
    t0 = time.monotonic()
    race_frames = 0
    over_at: int | None = None
    snap_at: int | None = None
    held: Control | None = None
    try:
        hello = server.wait_for_hello(timeout=step_timeout)
        if hello.mechanism == "realtime":
            tracker.max_skip = REALTIME_MAX_SKIP
        for i in range(max_frames):
            state = server.recv_state(timeout=step_timeout)
            n_events = len(tracker.events)
            tracker.update(state.frame, state.ram)
            new = tracker.events[n_events:]
            recorder.events(new)
            if snap_at is None and any(e is Event.TROPHY for _, e, _ in new):
                snap_at = i + TROPHY_SNAP_DELAY
                result.trophy_frame = state.frame
            view = tracker.view
            assert view is not None

            control: Control | None = None
            reset = False
            if view.mode is Mode.RACING:
                control = agent.act(view)
                if race_frames < pert.opening_frames:
                    control = Control(pert.opening_steer, control.pedal)
                race_frames += 1
            elif view.mode is Mode.ATTRACT and i == pert.reset_frame:
                reset = True
            elif view.mode is Mode.STARTING and i >= pert.button_frame:
                control = Control(pedal=Pedal.ACCEL)
            elif view.mode is Mode.GAME_OVER:
                control = Control()
                over_at = i if over_at is None else over_at

            recorder.frame(state.ram, control)
            result.frames = i + 1
            if over_at is not None and i - over_at >= AFTER_GAME_OVER:
                result.ended = "game_over"
                break
            snap = i == snap_at
            if snap:
                result.trophy_snapshot_frame = state.frame
            if control != held or reset or snap:
                c = control or Control()
                server.send(protocol.action(c.steer, c.pedal, reset=reset, snap=snap))
                held = control
            else:
                server.send(protocol.action())
        else:
            result.ended = "max_frames"
    except Exception as exc:
        result.ended = "error"
        result.error = f"{type(exc).__name__}: {exc}"
    try:
        server.send(protocol.quit_())
    except Exception:
        pass

    result.wall_s = round(time.monotonic() - t0, 2)
    result.day_reached = tracker.days[-1].day if tracker.days else 0
    result.days_completed = tracker.days_completed
    result.days = [asdict(d) for d in tracker.days]
    counts: dict[str, int] = {}
    for _, e, _ in tracker.events:
        counts[e.value] = counts.get(e.value, 0) + 1
    result.event_counts = counts
    result.anomalies = tracker.anomalies
    return result


def play_game(cfg: BridgeConfig, agent_name: str, seed: int, game_dir: Path, *,
              max_frames: int, record_ram: bool = True,
              params: dict[str, Any] | None = None) -> GameResult:
    """One game in its own MAME process."""
    agent = agents.make(agent_name, **(params or {}))
    recorder = Recorder(game_dir, ram=record_ram)
    with BridgeServer(cfg.host, 0) as server:
        with MameProcess(replace(cfg, port=server.port), game_dir) as mame:
            try:
                server.accept(timeout=cfg.connect_timeout)
            except Exception as exc:
                result = GameResult(agent=agent_name, seed=seed, perturbation={},
                                    ended="error", error=f"bridge never connected: {exc}\n{mame.tail_log()}")
                recorder.close(asdict(result))
                return result
            result = play_session(server, agent, seed, recorder,
                                  max_frames=max_frames, step_timeout=cfg.step_timeout)
            result.params = params or {}
    recorder.close(asdict(result))
    return result


def format_result(r: GameResult) -> str:
    lines = [f"{r.agent} seed={r.seed}: {r.ended} after {r.frames} frames ({r.wall_s}s); "
             f"day {r.day_reached} reached, {r.days_completed} completed"]
    if r.trophy_frame is not None:
        lines.append(f"  ROADBUSTER: the trophy went up at frame {r.trophy_frame}")
    if r.error:
        lines.append(f"  error: {r.error}")
    for d in r.days:
        met = f"quota met at f{d['quota_met_frame']}" if d["quota_met_frame"] else \
              f"{d['cars_left_at_end']} short" if d["cars_left_at_end"] else "running"
        lines.append(f"  day {d['day']}: passed {d['passed']}, passed by {d['passed_by']}, "
                     f"crashes {d['crashes']}, roadside {d['roadside']}; {met}")
    lines.append(f"  anomalies: {len(r.anomalies)}" + "".join(f"\n    ! {a}" for a in r.anomalies[:5]))
    return "\n".join(lines)

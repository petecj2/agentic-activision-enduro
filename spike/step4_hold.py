"""Step 4 probe: hold a fixed player_x at a fixed speed, record everything.

Each run is one MAME, one seed, RACE_FRAMES of the day phase. The agent steers
to keep player_x within 1 of the target and accelerates to the target speed,
then coasts (speed is sticky). Sweeping the target across the road gives which
positions collide with which lane; sweeping speed gives the closing rate.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from agentic_enduro.agents.base import Control
from agentic_enduro.config import BridgeConfig
from agentic_enduro.game.race import RaceView
from agentic_enduro.mame.bridge import BridgeServer
from agentic_enduro.mame.launcher import MameProcess
from agentic_enduro.mame.protocol import Pedal, Steer
from agentic_enduro.play import play_session
from agentic_enduro.recording import Recorder

RACE_FRAMES = 3000          # the day phase is 3,072 frames


class HoldX:
    name = "hold-x"

    def __init__(self, x: int, speed: int) -> None:
        self.x, self.speed = x, speed

    def reset(self, seed: int) -> None:
        pass

    def act(self, view: RaceView) -> Control:
        steer = Steer.NONE
        if view.player_x < self.x - 1:
            steer = Steer.LEFT       # left raises player_x
        elif view.player_x > self.x + 1:
            steer = Steer.RIGHT
        if view.speed < self.speed:
            pedal = Pedal.ACCEL
        elif view.speed > self.speed + 2:
            pedal = Pedal.BRAKE
        else:
            pedal = Pedal.COAST
        return Control(steer, pedal)


def one(job):
    x, speed, seed, out = job
    cfg = BridgeConfig(window=False, speed=0)
    game_dir = out / f"x{x:+d}-s{speed}-seed{seed}"
    rec = Recorder(game_dir)
    with BridgeServer(cfg.host, 0) as server:
        with MameProcess(replace(cfg, port=server.port), game_dir):
            server.accept(timeout=30)
            r = play_session(server, HoldX(x, speed), seed, rec, max_frames=RACE_FRAMES + 200)
    rec.close({"x": x, "speed": speed, "seed": seed, "ended": r.ended, "error": r.error})
    return job[:3], r.event_counts.get("crash", 0), r.error


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    jobs = [(x, 40, seed, out) for x in range(-26, 25, 2) for seed in (1, 2)]
    jobs += [(x, s, 1, out) for s in (15, 25, 55, 70, 85) for x in (-26, 24)]
    with ThreadPoolExecutor(8) as pool:
        for (x, speed, seed), crashes, err in pool.map(one, jobs):
            print(f"x={x:+3d} speed={speed:2d} seed={seed}: {crashes} crashes" + (f"  ERROR {err}" if err else ""))

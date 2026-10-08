"""Contact zones from transits: the nearest car crossing depth 1.0 while closing.

For each crossing, x is the player's position on that frame, and the outcome is
whether a car crash began within the next 12 frames (before the car is past).
"""
import glob, sys
from collections import defaultdict
from pathlib import Path
from agentic_enduro.game import driving, memory_map as mm, traffic
from agentic_enduro.game.race import collision_of, Collision

def transits(fr, out):
    for i in range(1, len(fr) - 12):
        a, b = fr[i-1], fr[i]
        if mm.read(b, mm.GAME_STATE) != 0 or mm.read(b, mm.COLLISION) or mm.read(a, mm.COLLISION): continue
        if mm.read(b, mm.SPEED) - mm.read(b, mm.TRAFFIC_SPEED) < 6: continue
        ca, cb = traffic.cars(a), traffic.cars(b)
        for c in cb:
            if not (0.85 <= c.depth <= 1.0): continue
            prev = [p for p in ca if p.lane is c.lane and 1.0 < p.depth <= 1.3]
            if not prev: continue
            x = mm.signed(mm.read(b, mm.PLAYER_X))
            crashed = any(collision_of(mm.read(fr[k], mm.COLLISION)) is Collision.CAR for k in range(i, i + 12))
            out[c.lane.value][x][crashed] += 1

if __name__ == "__main__":
    out = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for run in sys.argv[1:]:
        for p in glob.glob(f"{run}/**/ram.bin", recursive=True):
            b = Path(p).read_bytes(); transits([b[i:i+128] for i in range(0, len(b), 128)], out)
    for lane in ("left", "centre", "right"):
        print(lane.ljust(6), " ".join(f"{x:+d}:{h}/{s + h}" for x, (s, h) in sorted(out[lane].items()) if s + h >= 4))

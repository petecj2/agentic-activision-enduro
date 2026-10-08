"""Step 4: contact zones and closing rates from the hold-x probe runs."""
import json, sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from agentic_enduro.game import memory_map as mm, traffic
from agentic_enduro.game.race import collision_of, Collision

D = Path(sys.argv[1])
runs = []
for d in sorted(D.iterdir()):
    s = json.loads((d / "summary.json").read_text())
    b = (d / "ram.bin").read_bytes()
    runs.append((s, [b[i:i + 128] for i in range(0, len(b), 128)]))

# --- contact: each car that reaches depth 1.2 while no collision is in progress
zone = defaultdict(lambda: [0, 0])
held = defaultdict(list)
for s, fr in runs:
    if s["speed"] != 40: continue
    for i in range(1, len(fr) - 40):
        if mm.read(fr[i], mm.GAME_STATE) != 0: continue
        x = mm.signed(mm.read(fr[i], mm.PLAYER_X)); held[s["x"]].append(x)
        if mm.read(fr[i], mm.COLLISION): continue
        a, b = traffic.cars(fr[i - 1]), traffic.cars(fr[i])
        if not a or not b or not (a[0].depth > 1.2 >= b[0].depth): continue
        crashed = any(collision_of(mm.read(fr[k], mm.COLLISION)) is Collision.CAR for k in range(i, i + 40))
        zone[b[0].lane.value, x][0] += crashed; zone[b[0].lane.value, x][1] += 1
print("achieved player_x for each target (median, min..max):")
print("  " + "  ".join(f"{t:+d}->{median(v):+.0f}({min(v)}..{max(v)})" for t, v in sorted(held.items())))
print("P(crash | lane, player_x when the car reaches depth 1.2), speed 40:")
for lane in ("left", "centre", "right"):
    row = sorted((x, c, n) for (l, x), (c, n) in zone.items() if l == lane and n >= 3)
    print(f"  {lane:6s} " + " ".join(f"{x:+d}:{c}/{n}" for x, c, n in row))

# --- closing: depth change per frame for the nearest car, by player speed, no collision
rate = defaultdict(list)
for s, fr in runs:
    for i in range(1, len(fr)):
        if mm.read(fr[i], mm.GAME_STATE) != 0 or mm.read(fr[i], mm.COLLISION) or mm.read(fr[i - 1], mm.COLLISION): continue
        sp = mm.read(fr[i], mm.SPEED)
        if sp != mm.read(fr[i - 1], mm.SPEED): continue
        # follow one car by its slot byte: depth delta for a car whose slot is unchanged or moved one
        bb0, bb1 = mm.read(fr[i - 1], mm.SCROLL), mm.read(fr[i], mm.SCROLL)
        rate[sp].append(((bb1 - bb0 + 128) % 256 - 128) / 256)
print("scroll change per frame (depth/frame, negative = cars approach) by speed:")
for sp in sorted(rate):
    if len(rate[sp]) > 200:
        print(f"  speed {sp:3d}: mean {mean(rate[sp]):+.4f} depth/frame  n={len(rate[sp])}")

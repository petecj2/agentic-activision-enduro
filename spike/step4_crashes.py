"""Classify a dodger run's crashes by what the driver could see before them."""
import glob, sys
from collections import Counter
from pathlib import Path
from agentic_enduro.game import driving, memory_map as mm, phases, traffic
from agentic_enduro.agents.dodger import Dodger
from agentic_enduro.game.race import collision_of, Collision

run = Path(sys.argv[1])
kinds = Counter(); examples = {}
for d in sorted(run.glob("seed-*")):
    b = (d / "ram.bin").read_bytes(); fr = [b[i:i+128] for i in range(0, len(b), 128)]
    for i in range(30, len(fr)):
        if not (collision_of(mm.read(fr[i], mm.COLLISION)) is Collision.CAR
                and collision_of(mm.read(fr[i-1], mm.COLLISION)) is not Collision.CAR):
            continue
        pre = fr[i-1]; earlier = fr[i-20]
        x, x20 = mm.signed(mm.read(pre, mm.PLAYER_X)), mm.signed(mm.read(earlier, mm.PLAYER_X))
        ph = phases.phase(pre)
        cars = traffic.cars(pre)
        hit = [c for c in cars if c.depth < 1.4 and driving.hits(x, c.lane)]
        if mm.read(fr[i-1], mm.COLLISION) & 0x40:
            kind = "while on the roadside"
        elif any(mm.read(fr[k], mm.COLLISION) & 0x80 for k in range(i-200, i-1)):
            kind = "within 200 frames of another crash"
        elif not hit:
            kind = "no car in a hit zone (geometry wrong?)"
        elif abs(x - x20) >= 4:
            kind = f"while changing lane ({hit[0].lane})"
        else:
            # was the car visible 40 frames earlier, and how far?
            vis40 = traffic.visible(traffic.cars(fr[i-40]), phases.phase(fr[i-40]))
            same = [c for c in vis40 if c.lane is hit[0].lane]
            kind = f"in lane, car seen 40f before: {'yes' if same else 'NO'} ({ph.value if not same else 'any'})"
        kinds[kind] += 1
        examples.setdefault(kind, (d.name, i, x, [(round(c.depth, 2), c.lane.value) for c in cars[:4]]))
for k, n in kinds.most_common():
    print(f"{n:4d}  {k}    e.g. {examples[k]}")

"""Step 2 data: whole games under simple policies, saved for analysis."""
import random, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from run import run

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
R0 = 60          # Reset at frame 60; a race is running ~60 frames later
END = 30000      # backstop: a day is ~13,300 frames

def random_schedule(seed, start=R0 + 60, end=END, hold=15):
    rng = random.Random(seed); s = []
    for f in range(start, end, hold):
        toks = [t for t in (rng.choice(["L", "R", None, None]),
                            rng.choices(["F", "D", None], [6, 1, 2])[0]) if t]
        if toks: s.append((f, f + hold, "+".join(toks)))
    return s

jobs = {
    "throttle": dict(schedule=[(R0, R0 + 6, "RESET"), (R0 + 60, END, "F")]),
    "random1": dict(schedule=[(R0, R0 + 6, "RESET")] + random_schedule(1)),
    "random2": dict(schedule=[(R0, R0 + 6, "RESET")] + random_schedule(2)),
    # Quota poked to 3 (BCD $03 at $AB, $00 at $AC) once the race is under way.
    "poked": dict(schedule=[(R0, R0 + 6, "RESET"), (R0 + 60, END * 2, "F")],
                  pokes=[(600, 0xAB, 0x03), (600, 0xAC, 0x00)]),
}

def go(name):
    j = jobs[name]
    t = run(j["schedule"], END * (2 if name == "poked" else 1), stop_gameover=300, pokes=j.get("pokes"))
    (OUT / f"{name}.bin").write_bytes(b"".join(t.ram))
    return name, len(t.ram), t.wall_s

with ThreadPoolExecutor(4) as ex:
    for name, n, w in ex.map(go, jobs):
        print(f"{name:9s} {n:6d} frames  {w:5.1f}s")

"""Load every recorded game's RAM (runs/*play-*/seed-*/ram.bin) for step 4 analysis."""
import glob, json
from pathlib import Path

def games(agents=("random", "full-throttle")):
    out = []
    for p in sorted(glob.glob("runs/*play-*/seed-*/summary.json")):
        s = json.load(open(p))
        ram = Path(p).with_name("ram.bin")
        if s["agent"] in agents and s.get("ended") == "game_over" and ram.exists():
            b = ram.read_bytes()
            out.append((s["agent"], s["seed"], [b[i:i + 128] for i in range(0, len(b), 128)]))
    return out

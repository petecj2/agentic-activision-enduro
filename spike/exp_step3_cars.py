"""Step 3: dense snapshots of a full-throttle day, for decoding the car slots."""
import sys
from pathlib import Path
from run import run
OUT = Path(sys.argv[1])
START = 71
FRAMES = START + 13_312
snaps = list(range(START + 60, FRAMES - 30, 7))
t = run([(60, 66, "RESET"), (70, FRAMES, "F")], FRAMES, snaps=snaps, workdir=OUT)
(OUT / "ram_all.bin").write_bytes(b"".join(t.ram))
(OUT / "snap_frames.txt").write_text("\n".join(map(str, snaps)))
print(len(t.ram), "frames;", len(list(t.snap_dir.rglob("*.png"))), "snaps")

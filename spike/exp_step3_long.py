"""Step 3: one long poked game through day 5 and beyond.

On days 1-6 the runner holds the quota at 1 until a car is passed (assist
mode), so the race survives to day 7 and ends there. Records every frame of RAM, every TIA audio write and a
snapshot every SNAP_EVERY frames. A poked game is not a game: this is for
finding the phase schedule, the phase byte, and what the trophy looks like.
"""
import sys
from pathlib import Path
from run import run

OUT = Path(sys.argv[1])
DAY = 13_312
RESET, BUTTON = 60, 70
START = BUTTON + 1           # the race starts one frame after the button
SNAP_EVERY = 240
DAYS_POKED = 6
FRAMES = START + DAY * (DAYS_POKED + 1) + 600

t = run([(RESET, RESET + 6, "RESET"), (BUTTON, FRAMES, "F")], FRAMES, tia=True,
        snaps=list(range(START, FRAMES, SNAP_EVERY)), assist_days=DAYS_POKED, workdir=OUT,
        stop_gameover=300)
print(f"{len(t.ram)} frames in {t.wall_s:.0f}s; {len(t.tia)} TIA writes; "
      f"{len(list(t.snap_dir.rglob('*.png')))} snapshots in {t.snap_dir}")
(OUT / "ram_all.bin").write_bytes(b"".join(t.ram))

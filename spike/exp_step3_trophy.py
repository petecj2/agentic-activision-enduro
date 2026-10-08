"""Step 3: is the trophy icon a function of the day? Assist days 1..N, then
snapshot the first ~10 s of day N+1, which runs unassisted (natural quota)."""
import sys
from pathlib import Path
from run import run

OUT = Path(sys.argv[1])
DAY, START = 13_312, 71
for n in (3, 4):
    first = START + n * DAY
    snaps = list(range(first - 120, first + 600, 60))
    t = run([(60, 66, "RESET"), (70, first + 700, "F")], first + 700, snaps=snaps,
            assist_days=n, workdir=OUT / f"assist{n}")
    print(f"assist days 1-{n}: day {t.ram[-1][0xAD - 0x80]} at the end; {len(snaps)} snaps")

"""Run the race tracker over recorded spike traces and report anomalies."""
import sys
from collections import Counter
from pathlib import Path
from agentic_enduro.game.race import RaceTracker

for path in sys.argv[1:]:
    data = Path(path).read_bytes()
    t = RaceTracker()
    for i in range(0, len(data), 128):
        t.update(i // 128, data[i:i + 128])
    kinds = Counter(e for _, e, _ in t.events)
    print(f"{Path(path).stem:9s} mode={t.mode} anomalies={len(t.anomalies)} events={dict(kinds)}")
    for d in t.days:
        print(f"   day {d.day}: f{d.start_frame}-{d.end_frame} passed {d.passed} passed_by {d.passed_by} "
              f"crashes {d.crashes} roadside {d.roadside} quota_met@{d.quota_met_frame} left_at_end {d.cars_left_at_end}")
    for a in t.anomalies[:8]:
        print("   !", a)

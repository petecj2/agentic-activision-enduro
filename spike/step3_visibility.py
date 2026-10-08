"""Visible depth per phase: is an occupied slot's car actually drawn?"""
import pickle, sys
from pathlib import Path
from collections import defaultdict
from cars_vision import analyse
from ana import B
D = Path(sys.argv[1])
b = (D / "ram_all.bin").read_bytes(); fr = [b[i:i+128] for i in range(0, len(b), 128)]
frames = list(map(int, (D / "snap_frames.txt").read_text().split()))
snaps = sorted((D / "snap").rglob("*.png"))
START = 71
# y for depth, from the day phase (step3 depth table), linear between points
Y = [(0.0, 162.4), (0.5, 158.3), (1.0, 144.5), (1.5, 134.9), (2.0, 124.3), (2.5, 115.1), (3.0, 106.8),
     (3.5, 101.5), (4.0, 95.1), (4.5, 90.8), (5.0, 85.8), (5.5, 85.0), (6.0, 79.0), (7.0, 76.0)]
def y_of(d):
    for (d0, y0), (d1, y1) in zip(Y, Y[1:]):
        if d0 <= d <= d1: return y0 + (y1 - y0) * (d - d0) / (d1 - d0)
    return Y[-1][1]
PHASES = [("day", 0, 12), ("snow", 12, 20), ("dusk", 20, 28), ("night", 28, 36), ("fog", 36, 44), ("night2", 44, 48), ("dawn", 48, 52)]
def phase(f):
    s = (f - START) % 13312 // 256
    return next(n for n, a, z in PHASES if a <= s < z)
seen = defaultdict(lambda: [0, 0])     # (phase, slot) -> [drawn, occupied]
for k, f in enumerate(frames):
    ram = fr[f]; ph = phase(f); bb = B(ram, 0xBB)
    occ = [i for i in range(7) if B(ram, 0x9B + i)]
    if not occ: continue
    _, cars, _ = analyse(snaps[k])
    for i in occ:
        y = y_of(i + bb / 256)
        drawn = any(abs(cy - y) <= 7 for _, cy, _, _ in cars)
        seen[ph, i][0] += drawn; seen[ph, i][1] += 1
print("share of occupied slots whose car is drawn (n):")
print("phase   " + "  ".join(f"slot{i:<6}" for i in range(7)))
for ph, _, _ in PHASES:
    print(f"{ph:7s} " + "  ".join(f"{seen[ph,i][0]/seen[ph,i][1]:4.0%} ({seen[ph,i][1]:3d})" if seen[ph,i][1] else "   -      " for i in range(7)))

import pickle, sys
from pathlib import Path
from collections import Counter
from cars_vision import analyse
from ana import B
D = Path(sys.argv[1]); lo, hi = int(sys.argv[2]), int(sys.argv[3]); tag = sys.argv[4]
b = (D / "ram_all.bin").read_bytes(); fr = [b[i:i+128] for i in range(0, len(b), 128)]
frames = list(map(int, (D / "snap_frames.txt").read_text().split()))
snaps = sorted((D / "snap").rglob("*.png"))
agree = Counter(); rows = []
for k in range(lo, hi):
    f = frames[k]; ram = fr[f]
    occ = [(i, B(ram, 0x9B + i)) for i in range(7) if B(ram, 0x9B + i)]
    ground, cars, edges = analyse(snaps[k])
    agree[(len(occ), len(cars))] += 1
    rows.append((f, occ, cars, edges, ram))
print(tag, "(slots occupied, sprites found):", sorted(agree.items()))
print(tag, "exact agreement:", sum(n for (a, b), n in agree.items() if a == b), "of", sum(agree.values()))
pickle.dump(rows, open(D / f"rows_{tag}.pkl", "wb"))

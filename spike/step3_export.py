"""Export what the screen showed for every occupied slot, as a test fixture.

One row per occupied slot in a snapshot: phase step, slot, $BB, the slot byte,
whether a sprite was drawn at that depth, and (day phase, when the road edges
were found) the car's position across the road. tests/test_traffic.py checks
the lane decoding and the visible-depth table against these rows, so the
verification does not need the 1,889 PNGs.
"""
import json, lzma, sys
from pathlib import Path
exec(open("step3_visibility.py").read().split("seen = defaultdict")[0])
out = []
for k, f in enumerate(frames):
    ram = fr[f]; bb = B(ram, 0xBB)
    occ = [(i, B(ram, 0x9B + i)) for i in range(7) if B(ram, 0x9B + i)]
    if not occ: continue
    _, cars, edges = analyse(snaps[k])
    step = (f - START) % 13312 // 256
    for i, v in occ:
        y = y_of(i + bb / 256)
        near = [c for c in cars if abs(c[1] - y) <= 7]
        rel = None
        if near and len(occ) == len(cars):
            cx, cy = min(near, key=lambda c: abs(c[1] - y))[:2]
            e = edges.get(int(round(cy)))
            if e and e[1] - e[0] > 6:
                rel = round((cx - (e[0] + e[1]) / 2) / (e[1] - e[0]), 3)
        out.append([step, i, bb, v, int(bool(near)), rel])
dst = Path(sys.argv[2])
dst.write_bytes(lzma.compress(json.dumps(out, separators=(",", ":")).encode(), preset=9))
print(len(out), "rows ->", dst, dst.stat().st_size, "bytes")

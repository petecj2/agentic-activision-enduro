"""Find car sprites and road edges in a snapshot. Analysis only: the agent
never sees pixels; this exists to check the RAM decoding against the screen."""
from collections import Counter
from PIL import Image

Y_TOP, Y_BOTTOM = 64, 168      # road area


def coloured(p):
    """Traffic is coloured; road edges and the player's car are grey."""
    return max(p) - min(p) > 25


def components(mask, w, h):
    seen, comps = set(), []
    for y in range(h):
        for x in range(w):
            if mask[y][x] and (x, y) not in seen:
                stack, pts = [(x, y)], []
                seen.add((x, y))
                while stack:
                    cx, cy = stack.pop(); pts.append((cx, cy))
                    for nx, ny in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                        if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and (nx, ny) not in seen:
                            seen.add((nx, ny)); stack.append((nx, ny))
                comps.append(pts)
    return comps


def analyse(path):
    im = Image.open(path).convert("RGB")
    W = im.size[0]
    rows = range(Y_TOP, Y_BOTTOM)
    px = [[im.getpixel((x, y)) for x in range(W)] for y in rows]
    ground = Counter(p for row in px for p in row[8:168]).most_common(1)[0][0]
    mask = [[(16 <= x < 168) and row[x] != ground for x in range(W)] for row in px]
    car_mask = [[m and coloured(row[x]) for x, m in enumerate(mrow)] for row, mrow in zip(px, mask)]
    cars, edges = [], []
    boxes = []
    for pts in components(car_mask, W, len(px)):
        xs = [p[0] for p in pts]; ys = [p[1] + Y_TOP for p in pts]
        boxes.append([min(xs), min(ys), max(xs), max(ys)])
    # One sprite breaks into pieces (grey parts, gaps): merge boxes within GAP px.
    GAP = 3
    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0] - GAP <= b[2] and b[0] - GAP <= a[2] and a[1] - GAP <= b[3] and b[1] - GAP <= a[3]:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del boxes[j]; merged = True; break
            if merged: break
    for x0, y0, x1, y1 in boxes:
        cars.append(((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0 + 1, y1 - y0 + 1))
    for pts in components(mask, W, len(px)):
        xs = [p[0] for p in pts]; ys = [p[1] + Y_TOP for p in pts]
        if max(ys) - min(ys) > 15:  # long thin runs are road edges
            edges.extend((p[0], p[1] + Y_TOP) for p in pts)
    by_row = {}
    for x, y in edges:
        lo, hi = by_row.get(y, (999, -1)); by_row[y] = (min(lo, x), max(hi, x))
    return ground, sorted(cars, key=lambda c: -c[1]), by_row

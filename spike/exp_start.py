from run import run, bcd
for name, start in [("reset", "RESET"), ("fire", "F"), ("none", None)]:
    sched = [(60, 66, start)] if start else []
    sched.append((120, 3000, "F"))
    t = run(sched, 3000)
    day, hi, lo, go = t.byte(0xAD), t.byte(0xAB), t.byte(0xAC), t.byte(0xAF)
    print(f"== {name}: {len(t.ram)} frames in {t.wall_s:.1f}s ({len(t.ram)/t.wall_s:.0f} fps)")
    for f in [0, 59, 70, 119, 200, 500, 1000, 2000, 2999]:
        print(f"  f{f:5d} day={day[f]:02x} quota={hi[f]:02x}{lo[f]:02x} ({bcd(hi[f])*100+bcd(lo[f])}) go={go[f]:02x}")

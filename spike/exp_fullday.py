from run import run, bcd
t = run([(60, 66, "RESET"), (120, 60000, "F")], 60000, stop_gameover=600)
open("fullthrottle.bin", "wb").write(b"".join(t.ram))
print(f"{len(t.ram)} frames in {t.wall_s:.1f}s ({len(t.ram)/t.wall_s:.0f} fps)")
day, go = t.byte(0xAD), t.byte(0xAF)
q = [bcd(f[0xAC-0x80])*100 + bcd(f[0xAB-0x80]) for f in t.ram]
prev = None
for i, f in enumerate(t.ram):
    key = (day[i], go[i])
    if key != prev:
        print(f"f{i:6d} day={day[i]} go={go[i]:02x} quota={q[i]}")
        prev = key
for i in range(0, len(t.ram), 1800):
    print(f"  t={i/60:6.0f}s quota={q[i]} b1={t.ram[i][0xB1-0x80]:02x}")

from run import run
base = [(60, 66, "RESET"), (120, 900, "F")]
D0 = 900
variants = {"none": [], "L": [(D0, D0+60, "L")], "R": [(D0, D0+60, "R")],
            "D": [(D0, D0+60, "D")], "F": [(D0, D0+60, "F")]}
traces = {k: run(base + v, D0 + 61) for k, v in variants.items()}
ref = traces["none"].ram
assert all(traces[k].ram[:D0] == ref[:D0] for k in traces), "prefix not deterministic"
print("identical prefixes across 5 runs: OK")
for k in ["L", "R", "D", "F"]:
    tr = traces[k].ram
    first = {}
    for f in range(D0, D0 + 61):
        for i in range(128):
            if tr[f][i] != ref[f][i] and (0x80 + i) not in first:
                first[0x80 + i] = f - D0
    print(k, " ".join(f"${a:02X}@{d}" for a, d in sorted(first.items(), key=lambda x: x[1])[:12]))
    for a in sorted(first, key=first.get)[:4]:
        print(f"   ${a:02X} ref:", [ref[D0+j][a-0x80] for j in range(0, 60, 10)], k + ":", [tr[D0+j][a-0x80] for j in range(0, 60, 10)])

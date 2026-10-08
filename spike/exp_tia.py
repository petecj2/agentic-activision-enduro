from collections import Counter
from run import run
t = run([(60, 66, "RESET"), (120, 2000, "F")], 2000, tia=True, snaps=[1000], workdir="/tmp/claude-502/-Users-pete-johnson-agentic-activision-enduro/2a560744-bffb-410a-a2e1-d85f75c11b3a/scratchpad/tia")
regs = Counter(r for _, r, _ in t.tia)
print(f"{len(t.tia)} TIA audio writes over {len(t.ram)} frames; by register:", {f'${k:02X}': v for k, v in sorted(regs.items())})
print("first writes:", t.tia[:8])
print("snapshots:", list(t.snap_dir.rglob("*.png")) if t.snap_dir.exists() else "none")

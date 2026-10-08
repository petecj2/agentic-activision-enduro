import sys
from pathlib import Path
D = Path("/private/tmp/claude-502/-Users-pete-johnson-agentic-activision-enduro/2a560744-bffb-410a-a2e1-d85f75c11b3a/scratchpad/step2")
def load(name):
    b = (D / f"{name}.bin").read_bytes(); return [b[i:i+128] for i in range(0, len(b), 128)]
def bcd(x): return (x >> 4) * 10 + (x & 15)
def q(f): return bcd(f[0xAC-0x80]) * 100 + bcd(f[0xAB-0x80])
def B(f, a): return f[a - 0x80]

LONG = Path("/private/tmp/claude-502/-Users-pete-johnson-agentic-activision-enduro/2a560744-bffb-410a-a2e1-d85f75c11b3a/scratchpad/long")
def load_long():
    b = (LONG / "ram_all.bin").read_bytes(); return [b[i:i+128] for i in range(0, len(b), 128)]

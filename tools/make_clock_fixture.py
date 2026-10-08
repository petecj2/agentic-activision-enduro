"""Cut a clock fixture from a recorded multi-day ram.bin.

Keeps the clock bytes and the scenery markers the phase table was checked
against, one row per frame:

    uv run python tools/make_clock_fixture.py <ram.bin> tests/fixtures/assisted-seven-days.clock.xz
"""

from __future__ import annotations

import lzma
import sys
from pathlib import Path

#: $AF game state, $AD day, $B0 frame timer, $B1 day clock, and three bytes
#: that change with the scenery: $BF (ground), $82, $C0 (dusk countdown).
COLUMNS = (0xAF, 0xAD, 0xB0, 0xB1, 0xBF, 0x82, 0xC0)


def cut(ram: bytes) -> bytes:
    rows = bytearray()
    for i in range(0, len(ram), 128):
        rows.extend(ram[i + a - 0x80] for a in COLUMNS)
    return lzma.compress(bytes(rows), preset=9)


def expand(blob: bytes) -> list[dict[int, int]]:
    data = lzma.decompress(blob)
    n = len(COLUMNS)
    return [dict(zip(COLUMNS, data[i:i + n])) for i in range(0, len(data), n)]


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.write_bytes(cut(src.read_bytes()))
    print(f"{dst}: {dst.stat().st_size:,} bytes")

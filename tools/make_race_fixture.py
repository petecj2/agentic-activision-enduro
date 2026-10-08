"""Cut a race-tracker fixture from a recorded ram.bin.

Keeps only the bytes game/race.py reads, so a whole game fits in a few KB:

    uv run python tools/make_race_fixture.py runs/<run>/seed-100/ram.bin tests/fixtures/throttle.race.xz
"""

from __future__ import annotations

import lzma
import sys
from pathlib import Path

from agentic_enduro.game import memory_map as mm

#: The addresses race.py reads, in fixture column order.
COLUMNS = (mm.GAME_STATE, mm.DAY, mm.QUOTA_LO, mm.QUOTA_HI, mm.SPEED, mm.PLAYER_X, mm.COLLISION,
           mm.CLOCK, mm.FRAME_TIMER)


def cut(ram: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(ram), mm.RAM_SIZE):
        frame = ram[i:i + mm.RAM_SIZE]
        out.extend(mm.read(frame, a) for a in COLUMNS)
    return lzma.compress(bytes(out), preset=9)


def expand(blob: bytes) -> list[bytes]:
    """Back to 128-byte frames, zero everywhere the tracker does not look."""
    data = lzma.decompress(blob)
    n = len(COLUMNS)
    frames = []
    for i in range(0, len(data), n):
        frame = bytearray(mm.RAM_SIZE)
        for a, v in zip(COLUMNS, data[i:i + n]):
            frame[a.addr - mm.RAM_BASE] = v
        frames.append(bytes(frame))
    return frames


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.write_bytes(cut(src.read_bytes()))
    print(f"{dst}: {dst.stat().st_size:,} bytes")

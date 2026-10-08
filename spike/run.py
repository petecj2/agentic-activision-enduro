"""Step 0 spike harness: run MAME on a schedule, return the per-frame RAM trace."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "roms" / "enduro.bin"
RUNNER = ROOT / "spike" / "runner.lua"


@dataclass
class Trace:
    ram: list[bytes]          # one 128-byte frame per entry, index = address - 0x80
    wall_s: float
    tia: list[tuple[int, int, int]] | None = None
    snap_dir: Path | None = None

    def byte(self, addr: int) -> list[int]:
        return [f[addr - 0x80] for f in self.ram]


def bcd(b: int) -> int:
    return (b >> 4) * 10 + (b & 0xF)


def run(schedule: list[tuple[int, int, str]], frames: int, *, tia: bool = False,
        snaps: list[int] | None = None, stop_gameover: int | None = None,
        workdir: Path | None = None, pokes: list[tuple[int, int, int]] | None = None,
        assist_days: int | None = None) -> Trace:
    work = Path(workdir or tempfile.mkdtemp(prefix="enduro-spike-"))
    work.mkdir(parents=True, exist_ok=True)
    sched = work / "schedule.txt"
    sched.write_text("".join(f"{s} {e} {t}\n" for s, e, t in schedule))
    env = dict(os.environ,
               SPIKE_SCHEDULE=str(sched), SPIKE_FRAMES=str(frames),
               SPIKE_RAM=str(work / "ram.bin"))
    if tia:
        env["SPIKE_TIA"] = str(work / "tia.txt")
    if snaps:
        env["SPIKE_SNAPS"] = ",".join(map(str, snaps))
    if pokes:
        env["SPIKE_POKES"] = ",".join(f"{f}:{a:x}:{v:x}" for f, a, v in pokes)
    if assist_days:
        env["SPIKE_ASSIST_DAYS"] = str(assist_days)
    if stop_gameover is not None:
        env["SPIKE_STOP_GAMEOVER"] = str(stop_gameover)
    cmd = ["mame", "a2600", "-cart", str(ROM),
           "-autoboot_script", str(RUNNER), "-autoboot_delay", "0",
           "-sound", "none", "-nothrottle", "-skip_gameinfo",
           "-nvram_directory", str(work / "nvram"), "-cfg_directory", str(work / "cfg"),
           "-snapshot_directory", str(work / "snap")]
    # Snapshots need a real video path; everything else runs headless.
    cmd += ["-window", "-nomaximize"] if snaps else ["-video", "none", "-seconds_to_run", "100000"]
    t0 = time.monotonic()
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    wall = time.monotonic() - t0
    (work / "mame.log").write_text(proc.stdout + proc.stderr)
    data = (work / "ram.bin").read_bytes() if (work / "ram.bin").exists() else b""
    if not data:
        raise RuntimeError(f"no RAM trace; see {work / 'mame.log'}:\n{proc.stdout[-2000:]}{proc.stderr[-2000:]}")
    ram = [data[i:i + 128] for i in range(0, len(data), 128)]
    tia_rows = None
    if tia:
        tia_rows = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(line.split()))
                    for line in (work / "tia.txt").read_text().splitlines()]
    return Trace(ram=ram, wall_s=wall, tia=tia_rows, snap_dir=work / "snap" if snaps else None)

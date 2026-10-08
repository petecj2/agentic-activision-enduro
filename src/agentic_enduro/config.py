"""Resolved paths and run configuration.

Stdlib-only, so that bridge validation needs nothing installed.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BRIDGE_LUA = PROJECT_ROOT / "mame" / "bridge.lua"
ROM_PATH = PROJECT_ROOT / "roms" / "enduro.bin"
RUNS_DIR = PROJECT_ROOT / "runs"

#: The MAME system the cartridge plugs into. The 2600 has no BIOS.
SYSTEM = "a2600"

#: MD5 of the standard Enduro dump (AX-026), the one the step 0 spike verified.
#: Other dumps may differ in RAM layout, so a mismatch is reported, not ignored.
ROM_MD5 = "94b92a882f6dbaa6993a46e2dcc58402"

MAME_CANDIDATES = (
    "/opt/homebrew/bin/mame",
    "/usr/local/bin/mame",
    "/opt/local/bin/mame",
)

#: Ways bridge.lua can wait for a decision. See BridgeConfig.mechanism.
MECHANISMS = ("block", "pause", "realtime")


def find_mame() -> Path | None:
    """Locate a MAME binary: $MAME_BIN, then $PATH, then the usual places."""
    override = os.environ.get("MAME_BIN")
    if override:
        candidate = Path(override).expanduser()
        return candidate if candidate.is_file() else None
    on_path = shutil.which("mame")
    if on_path:
        return Path(on_path)
    for candidate in MAME_CANDIDATES:
        if Path(candidate).is_file():
            return Path(candidate)
    return None


def rom_md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


@dataclass(slots=True)
class BridgeConfig:
    """Everything the MAME subprocess and the socket server need to agree on."""

    host: str = "127.0.0.1"
    port: int = 8900

    #: Exchange a state/action pair every Nth emulated frame. The driver acts
    #: every frame, so 1 is the expected value.
    frame_skip: int = 1

    #: How bridge.lua waits for a decision:
    #:   "block"    - never yield while waiting; emulation is frozen (lockstep).
    #:   "pause"    - as "block", but after 100 ms also pause and yield so the
    #:                window keeps redrawing. For slow agents.
    #:   "realtime" - yield while waiting; emulation keeps running.
    #:
    #: "block" is the default here, unlike Pac-Man: the first agents are code and
    #: lockstep is fastest to evaluate. Realtime becomes the question once a model
    #: is in the loop (PLAN §9).
    mechanism: str = "block"

    connect_timeout: float = 30.0
    step_timeout: float = 30.0

    mame_bin: Path | None = None
    rom_path: Path = ROM_PATH
    window: bool = True
    sound: bool = False
    #: Multiple of realtime. 0 or less means unthrottled, which is only
    #: meaningful in lockstep.
    speed: float = 1.0
    #: Record the game to this AVI file name (MAME's -aviwrite), written into
    #: the run's snapshot directory. Emulated frames and audio, at any speed.
    avi: str | None = None

    def __post_init__(self) -> None:
        if self.mame_bin is None:
            self.mame_bin = find_mame()
        if self.mechanism not in MECHANISMS:
            raise ValueError(
                f"mechanism must be one of {', '.join(MECHANISMS)}, got {self.mechanism!r}"
            )
        if self.frame_skip < 1:
            raise ValueError(f"frame_skip must be >= 1, got {self.frame_skip}")

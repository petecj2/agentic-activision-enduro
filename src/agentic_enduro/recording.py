"""Per-game records, written into the game's run directory.

    ram.bin        128 bytes per frame: $80-$FF, exactly as the bridge sent it
    controls.bin   1 byte per frame: Control.code() of what was held (0 before the race)
    events.jsonl   one race event per line, from the tracker
    summary.json   the game's result, written last

Raw RAM is kept because step 3 (the RAM probe) will mine these games, and the
tracker must be re-runnable over them when its rules change. About 1.7 MB a day.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .agents.base import Control
from .game.race import Event


class Recorder:
    def __init__(self, game_dir: Path, *, ram: bool = True) -> None:
        game_dir.mkdir(parents=True, exist_ok=True)
        self.dir = game_dir
        self._ram = (game_dir / "ram.bin").open("wb") if ram else None
        self._controls = (game_dir / "controls.bin").open("wb")
        self._events = (game_dir / "events.jsonl").open("w")

    def frame(self, ram: bytes, control: Control | None) -> None:
        if self._ram is not None:
            self._ram.write(ram)
        self._controls.write(bytes([control.code() if control else 0]))

    def events(self, events: list[tuple[int, Event, dict]]) -> None:
        for f, event, data in events:
            self._events.write(json.dumps({"frame": f, "event": event.value, **data}) + "\n")

    def close(self, summary: dict[str, Any]) -> None:
        for fh in (self._ram, self._controls, self._events):
            if fh is not None:
                fh.close()
        (self.dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

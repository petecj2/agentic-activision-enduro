"""A stand-in for bridge.lua, so the Python half can be validated with no ROM.

Speaks the exact wire protocol bridge.lua speaks and fakes just enough Enduro to
make the handshake meaningful: a race armed by Game Reset and started by the
button, as on the real cartridge, a sticky speed
moved by the pedal, and a lateral position moved by the steer, all at the RAM
addresses memory_map.py names.

What it proves: framing, packet decode, the per-frame cadence, the Reset pulse,
held inputs, the change tallies and segment checks, and teardown. What it
cannot prove: that MAME's Lua API binds, or that any address is right. Its hello
says it is a mock.
"""

from __future__ import annotations

import json
import socket
import threading
from dataclasses import dataclass, field

from ..game import memory_map as mm

PROTOCOL = 1

#: Matches bridge.lua.
PULSE_FRAMES = 6

#: The real game starts the race one frame after the button, Reset released.
START_DELAY = 1


def _bcd(n: int) -> int:
    return (n // 10) * 16 + n % 10


@dataclass
class FakeEnduro:
    frame: int = 0
    ram: bytearray = field(default_factory=lambda: bytearray(mm.RAM_SIZE))
    steer: str = "NONE"
    pedal: str = "COAST"
    reset_until: int = -1
    race_at: int | None = None

    def __post_init__(self) -> None:
        self._set(mm.GAME_STATE, 0xFF)  # attract mode
        self._set(mm.PLAYER_X, 0x0F)

    def _set(self, a: mm.Address, v: int) -> None:
        self.ram[a.addr - mm.RAM_BASE] = v & 0xFF

    def _get(self, a: mm.Address) -> int:
        return self.ram[a.addr - mm.RAM_BASE]

    def pulse_reset(self) -> None:
        self.reset_until = self.frame + PULSE_FRAMES

    def tick(self) -> None:
        self.frame += 1
        # Something always changes, as on the real machine: a frame counter.
        self.ram[0] = self.frame & 0xFF
        armed = self._get(mm.GAME_STATE) == 0x01
        if self.frame < self.reset_until and self._get(mm.GAME_STATE) == 0xFF:
            self._set(mm.GAME_STATE, 0x01)
        elif armed and self.frame >= self.reset_until and self.pedal == "ACCEL" \
                and self.race_at is None:
            self.race_at = self.frame + START_DELAY
        if self.race_at is None or self.frame < self.race_at:
            return
        if self.frame == self.race_at:
            self._set(mm.CLOCK, 0xFF)
            self._set(mm.FRAME_TIMER, 0xFF)
            self._set(mm.GAME_STATE, 0x00)
            self._set(mm.DAY, 1)
            self._set(mm.QUOTA_HI, _bcd(2))
            self._set(mm.QUOTA_LO, _bcd(0))
            self._set(mm.SPEED, 6)  # the slowest a running car goes
        else:
            # The day clock: $B0 every frame, $B1 every 256 (no 12-value skip:
            # the mock never runs past step 27).
            timer = self._get(mm.FRAME_TIMER)
            if timer == 0:
                self._set(mm.CLOCK, self._get(mm.CLOCK) - 1)
            self._set(mm.FRAME_TIMER, timer - 1)
        speed = self._get(mm.SPEED)
        if self.pedal == "ACCEL" and self.frame % 4 == 0:
            speed = min(speed + 1, 0x7F)
        elif self.pedal == "BRAKE":
            speed = max(speed - 2, 6)
        self._set(mm.SPEED, speed)
        x = self._get(mm.PLAYER_X)
        if self.steer == "LEFT" and self.frame % 2 == 0:
            x += 1
        elif self.steer == "RIGHT" and self.frame % 2 == 0:
            x -= 1
        self._set(mm.PLAYER_X, x)


class MockMame:
    """Connects to the bridge server and plays the role of bridge.lua."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8900) -> None:
        self.host = host
        self.port = port
        self.game = FakeEnduro()
        self._sock: socket.socket | None = None
        self._buf = bytearray()
        self.stopped = False

    def connect(self, timeout: float = 10.0) -> None:
        self._sock = socket.create_connection((self.host, self.port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def _send(self, packet: dict) -> None:
        assert self._sock is not None
        try:
            self._sock.sendall((json.dumps(packet, separators=(",", ":")) + "\n").encode())
        except OSError:
            # The server hangs up right after `quit`; bridge.lua swallows the
            # same race the same way.
            self.stopped = True

    def _recv_line(self, timeout: float) -> str | None:
        assert self._sock is not None
        self._sock.settimeout(timeout)
        while True:
            newline = self._buf.find(b"\n")
            if newline >= 0:
                line = self._buf[:newline]
                del self._buf[: newline + 1]
                return line.decode().strip()
            try:
                chunk = self._sock.recv(65536)
            except socket.timeout:
                return None
            if not chunk:
                return None
            self._buf.extend(chunk)

    def hello(self) -> None:
        joy = ":joyport1:joy:JOY"
        self._send({
            "type": "hello",
            "protocol": PROTOCOL,
            "mame_version": "mock-0.0",
            "game": "a2600 (mock)",
            "mechanism": "mock",
            "inputs": {
                "LEFT": f"{joy} P1 Left", "RIGHT": f"{joy} P1 Right",
                "DOWN": f"{joy} P1 Down", "FIRE": f"{joy} P1 Button 1",
                "RESET": ":SWB Reset Game",
            },
            "api": {"machine": "mock"},
            "ram_base": mm.RAM_BASE,
            "ram_size": mm.RAM_SIZE,
        })

    def run(self, max_exchanges: int = 100_000, timeout: float = 10.0) -> None:
        """Exchange state for actions until told to quit or the peer goes away."""
        self.hello()
        for _ in range(max_exchanges):
            if self.stopped:
                return
            self.game.tick()
            self._send({
                "type": "state",
                "frame": self.game.frame,
                "emu_frame": self.game.frame,
                "ram": self.game.ram.hex(),
                "steer": self.game.steer,
                "pedal": self.game.pedal,
                "paused": False,
            })
            line = self._recv_line(timeout)
            if line is None or not self._handle(line):
                return

    def _handle(self, line: str) -> bool:
        """Apply one action. Returns False when the session should end."""
        try:
            act = json.loads(line)
        except json.JSONDecodeError:
            self._send({"type": "log", "level": "error", "msg": f"bad JSON: {line[:80]}"})
            return True
        kind = act.get("type")
        if kind == "quit":
            self._send({"type": "bye", "reason": "quit requested"})
            self.stopped = True
            return False
        if kind == "action":
            if "steer" in act:
                self.game.steer = act["steer"]
            if "pedal" in act:
                self.game.pedal = act["pedal"]
            if act.get("pulse") == "RESET":
                self.game.pulse_reset()
            return True
        self._send({"type": "log", "level": "warn", "msg": f"unknown action {kind!r}"})
        return True

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None


def spawn(host: str, port: int, **kwargs) -> threading.Thread:
    """Run a MockMame in a daemon thread. Used by the CLI and the tests."""

    def _target() -> None:
        mock = MockMame(host, port)
        try:
            mock.connect()
            mock.run(**kwargs)
        finally:
            mock.close()

    thread = threading.Thread(target=_target, name="mock-mame", daemon=True)
    thread.start()
    return thread

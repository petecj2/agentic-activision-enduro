"""Wire protocol between bridge.lua (client) and Python (server).

Newline-delimited JSON both ways, one state/action exchange per frame. Lua is
the client because MAME starts second; Python owns the listening socket.

Ported from agentic-pac-man with two changes for the 2600:

* A state packet carries **all 128 bytes of RAM** as a hex blob. There is no
  video RAM and no watch list; decoding is entirely this side's job.
* An action is a **held steer and a held pedal**, plus an optional Game Reset
  pulse. Speed is sticky in Enduro (release the button and you coast at the
  current speed), so the pedal is a rate, not a position.

Decoding is tolerant - unknown fields are ignored, missing ones default - so the
two halves can be edited independently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

PROTOCOL_VERSION = 1
RAM_SIZE = 128


class Steer(StrEnum):
    LEFT = "LEFT"
    RIGHT = "RIGHT"
    NONE = "NONE"


class Pedal(StrEnum):
    ACCEL = "ACCEL"   # the joystick button
    BRAKE = "BRAKE"   # joystick back
    COAST = "COAST"   # neither: hold the current speed


class PacketType(StrEnum):
    # Lua -> Python
    HELLO = "hello"
    STATE = "state"
    LOG = "log"
    BYE = "bye"
    # Python -> Lua
    ACTION = "action"
    QUIT = "quit"


# --------------------------------------------------------------------------
# Lua -> Python
# --------------------------------------------------------------------------


@dataclass(slots=True)
class Hello:
    """First packet from bridge.lua. ``inputs`` maps our logical names to the
    MAME port and field actually bound, empty when binding failed."""

    protocol: int = 0
    mame_version: str = "unknown"
    game: str = "unknown"
    mechanism: str = "unknown"
    inputs: dict[str, str] = field(default_factory=dict)
    api: dict[str, str] = field(default_factory=dict)
    ram_base: int = 0x80
    ram_size: int = RAM_SIZE

    @property
    def missing_inputs(self) -> list[str]:
        return [name for name, bound in self.inputs.items() if not bound]


@dataclass(slots=True)
class State:
    """One frame's observation: the whole of RAM, plus what is being held.

    ``frame`` counts exchanges; ``emu_frame`` is MAME's own frame number. They
    advance together in lockstep. In realtime the gap is decision latency, in
    frames, which is the number realtime runs need to report.
    """

    frame: int = 0
    emu_frame: int = -1
    ram: bytes = bytes(RAM_SIZE)
    steer: Steer = Steer.NONE
    pedal: Pedal = Pedal.COAST
    paused: bool = False


@dataclass(slots=True)
class Log:
    level: str = "info"
    msg: str = ""


@dataclass(slots=True)
class Bye:
    reason: str = ""


Inbound = Hello | State | Log | Bye


class ProtocolError(Exception):
    """A packet that cannot be understood at all."""


def decode(line: str) -> Inbound:
    """Parse one inbound JSON line into a packet object."""
    try:
        obj = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"not JSON: {line[:200]!r}") from exc
    if not isinstance(obj, dict):
        raise ProtocolError(f"expected a JSON object, got {type(obj).__name__}")

    match obj.get("type"):
        case PacketType.HELLO:
            return Hello(
                protocol=_as_int(obj.get("protocol"), 0),
                mame_version=str(obj.get("mame_version", "unknown")),
                game=str(obj.get("game", "unknown")),
                mechanism=str(obj.get("mechanism", "unknown")),
                inputs={str(k): str(v) for k, v in _as_dict(obj.get("inputs")).items()},
                api={str(k): str(v) for k, v in _as_dict(obj.get("api")).items()},
                ram_base=_as_int(obj.get("ram_base"), 0x80),
                ram_size=_as_int(obj.get("ram_size"), RAM_SIZE),
            )
        case PacketType.STATE:
            return State(
                frame=_as_int(obj.get("frame"), 0),
                emu_frame=_as_int(obj.get("emu_frame"), -1),
                ram=_as_ram(obj.get("ram")),
                steer=_as_enum(Steer, obj.get("steer"), Steer.NONE),
                pedal=_as_enum(Pedal, obj.get("pedal"), Pedal.COAST),
                paused=bool(obj.get("paused", False)),
            )
        case PacketType.LOG:
            return Log(level=str(obj.get("level", "info")), msg=str(obj.get("msg", "")))
        case PacketType.BYE:
            return Bye(reason=str(obj.get("reason", "")))
        case kind:
            raise ProtocolError(f"unknown packet type {kind!r}")


def _as_ram(value: Any) -> bytes:
    """The RAM blob must be exactly 128 bytes: a short one would shift every
    address, which is the kind of silent misread the bridge exists to avoid."""
    if not isinstance(value, str):
        raise ProtocolError("state packet has no ram blob")
    try:
        data = bytes.fromhex(value)
    except ValueError as exc:
        raise ProtocolError(f"ram blob is not hex: {value[:40]!r}") from exc
    if len(data) != RAM_SIZE:
        raise ProtocolError(f"ram blob is {len(data)} bytes, expected {RAM_SIZE}")
    return data


def _as_int(value: Any, default: int) -> int:
    """Coerce a JSON value to int. Lua may emit whole numbers as floats."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return default
    return default


def _as_dict(value: Any) -> dict[Any, Any]:
    return value if isinstance(value, dict) else {}


def _as_enum[E: StrEnum](cls: type[E], value: Any, default: E) -> E:
    try:
        return cls(str(value).upper())
    except ValueError:
        return default


# --------------------------------------------------------------------------
# Python -> Lua
# --------------------------------------------------------------------------


def encode(packet: dict[str, Any]) -> bytes:
    """Serialise one outbound packet, newline-terminated, with no whitespace
    the hand-rolled Lua parser was not written for."""
    return (json.dumps(packet, separators=(",", ":")) + "\n").encode("utf-8")


def action(steer: Steer | None = None, pedal: Pedal | None = None, *,
           reset: bool = False, snap: bool = False) -> dict[str, Any]:
    """Hold ``steer`` and ``pedal`` until changed. ``None`` keeps what is held,
    so ``action()`` alone is a no-op that just lets a frame pass. ``reset``
    pulses Game Reset, which arms a race. ``snap`` saves a screenshot (windowed
    MAME only)."""
    packet: dict[str, Any] = {"type": PacketType.ACTION.value}
    if steer is not None:
        packet["steer"] = steer.value
    if pedal is not None:
        packet["pedal"] = pedal.value
    if reset:
        packet["pulse"] = "RESET"
    if snap:
        packet["snap"] = True
    return packet


def quit_() -> dict[str, Any]:
    """Ask bridge.lua to close the socket and exit MAME."""
    return {"type": PacketType.QUIT.value}

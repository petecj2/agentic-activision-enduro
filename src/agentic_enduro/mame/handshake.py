"""Build step 1: prove the bridge round-trips and that input reaches Enduro.

The driver is shared by the real MAME path and the mock path, so a green mock
run exercises the same Python that will face the emulator; only the far end of
the socket differs.

Definition of done for step 1 (PLAN §7):
  1. bridge.lua connects and its hello reports every input bound.
  2. State packets arrive every frame, each with 128 bytes of RAM.
  3. RAM change tallies prove emulation is running.
  4. Game Reset then the button starts a race: day 1, 200 cars to pass. (Step 2
     found the button is what starts it; the accelerate segment presses it.)
  5. The button raises speed and brake lowers it.
  6. Steering moves the player: left raises PLAYER_X, right lowers it.

Checks 5 and 6 are scripted as segments, each with the effect it should have. An
effect is judged on the extreme reached within the segment, not its last value:
in the spike, holding left raised PLAYER_X and then let it fall back before the
segment ended (probably the roadside), and that still proves the input landed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ..game import memory_map as mm
from . import protocol
from .bridge import BridgeServer
from .protocol import Hello, Pedal, State, Steer


class Effect(StrEnum):
    RISES = "rises"
    FALLS = "falls"
    NONE = "-"


@dataclass(frozen=True, slots=True)
class Segment:
    name: str
    frames: int
    steer: Steer = Steer.NONE
    pedal: Pedal = Pedal.COAST
    reset: bool = False
    #: The address this segment exercises, and what it should do to it.
    watch: mm.Address | None = None
    effect: Effect = Effect.NONE


#: The scripted session. Reset arms the race and the accelerate segment's
#: button starts it; steering shows in one frame.
SCRIPT: tuple[Segment, ...] = (
    Segment("idle", 60),
    Segment("reset", 60, reset=True),
    Segment("accelerate", 240, pedal=Pedal.ACCEL, watch=mm.SPEED, effect=Effect.RISES),
    Segment("coast", 60, pedal=Pedal.COAST, watch=mm.SPEED),
    Segment("steer left", 30, steer=Steer.LEFT, watch=mm.PLAYER_X, effect=Effect.RISES),
    Segment("steer right", 30, steer=Steer.RIGHT, watch=mm.PLAYER_X, effect=Effect.FALLS),
    Segment("brake", 60, pedal=Pedal.BRAKE, watch=mm.SPEED, effect=Effect.FALLS),
)


@dataclass(slots=True)
class SegmentResult:
    segment: Segment
    start: int = 0
    end: int = 0
    low: int = 0
    high: int = 0
    frames: int = 0

    @property
    def passed(self) -> bool | None:
        """None when the segment has no expectation; False if it never ran."""
        if self.segment.effect is Effect.NONE:
            return None
        if self.frames == 0:
            return False
        if self.segment.effect is Effect.RISES:
            return self.high > self.start
        return self.low < self.start


@dataclass(slots=True)
class HandshakeReport:
    hello: Hello | None = None
    exchanges: int = 0
    first_frame: int = 0
    last_frame: int = 0
    first_emu_frame: int = -1
    last_emu_frame: int = -1
    #: Per address (index 0 = $80): how many frames it changed on.
    changes: list[int] = field(default_factory=lambda: [0] * mm.RAM_SIZE)
    segments: list[SegmentResult] = field(default_factory=list)
    race_started: bool = False
    race_start_frame: int | None = None
    lua_logs: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def frames_advanced(self) -> int:
        return self.last_frame - self.first_frame

    @property
    def emu_frames_advanced(self) -> int:
        return self.last_emu_frame - self.first_emu_frame

    @property
    def moved_addresses(self) -> list[int]:
        return [mm.RAM_BASE + i for i, n in enumerate(self.changes) if n]

    def bridge_problems(self) -> list[str]:
        """Faults in the transport: does Lua run, does the socket round-trip,
        does emulation advance under our control."""
        problems: list[str] = []
        if self.error:
            problems.append(self.error)
        if self.hello is None:
            problems.append("no hello packet: bridge.lua never identified itself")
        else:
            if self.hello.protocol != protocol.PROTOCOL_VERSION:
                problems.append(
                    f"protocol mismatch: Lua speaks v{self.hello.protocol}, "
                    f"Python speaks v{protocol.PROTOCOL_VERSION}")
            if (self.hello.ram_base, self.hello.ram_size) != (mm.RAM_BASE, mm.RAM_SIZE):
                problems.append(
                    f"RAM window is ${self.hello.ram_base:02X}+{self.hello.ram_size}, "
                    f"expected ${mm.RAM_BASE:02X}+{mm.RAM_SIZE}")
        if self.exchanges == 0:
            problems.append("no state packets received")
        elif self.frames_advanced != self.exchanges - 1:
            problems.append(
                f"{self.exchanges} exchanges covered {self.frames_advanced + 1} frames: "
                "the exchange is not once per frame")
        if self.exchanges > 1 and not self.moved_addresses:
            problems.append("no RAM byte ever changed: emulation is not running")
        return problems

    def game_problems(self) -> list[str]:
        """Faults in what the bridge does to Enduro."""
        problems: list[str] = []
        if self.hello is not None and self.hello.missing_inputs:
            problems.append("unbound inputs: " + ", ".join(sorted(self.hello.missing_inputs)))
        if not self.race_started:
            problems.append("Reset then the button never started a race (day 1, 200 cars to pass)")
        for r in self.segments:
            if r.passed is False:
                problems.append(
                    f"{r.segment.name}: {mm.name_of(r.segment.watch.addr)} should "
                    f"{r.segment.effect.value.rstrip('s')} but went "
                    f"{r.start} -> [{r.low}..{r.high}] -> {r.end}")
        return problems

    def verdict(self) -> tuple[bool, list[str]]:
        problems = self.bridge_problems() + self.game_problems()
        return (not problems, problems)


def run_scripted_session(
    server: BridgeServer,
    script: tuple[Segment, ...] = SCRIPT,
    *,
    step_timeout: float = 30.0,
) -> HandshakeReport:
    """Play ``script`` one segment at a time, recording what each one did."""
    report = HandshakeReport()
    try:
        report.hello = server.wait_for_hello(timeout=step_timeout)
    except Exception as exc:  # surfaced in the report, not raised
        report.error = f"{type(exc).__name__}: {exc}"
        return report

    prev: bytes | None = None
    try:
        for seg in script:
            result = SegmentResult(seg)
            report.segments.append(result)
            for i in range(seg.frames):
                state = server.recv_state(timeout=step_timeout)
                prev = _record(report, state, prev)
                if seg.watch is not None:
                    value = mm.read(state.ram, seg.watch)
                    if i == 0:
                        result.start = result.low = result.high = value
                    result.end = value
                    result.low = min(result.low, value)
                    result.high = max(result.high, value)
                    result.frames += 1
                # Inputs are sent on the segment's first frame; the bridge holds
                # them. Reset is a pulse, so it must go only once.
                packet = (protocol.action(seg.steer, seg.pedal, reset=seg.reset)
                          if i == 0 else protocol.action())
                server.send(packet)
    except Exception as exc:
        report.error = f"{type(exc).__name__}: {exc} (after {report.exchanges} exchanges)"

    try:
        server.send(protocol.quit_())
    except Exception:
        pass  # MAME may already be gone; not a failure of the handshake

    report.lua_logs = [f"[{log.level}] {log.msg}" for log in server.drain_logs()]
    return report


def _record(report: HandshakeReport, state: State, prev: bytes | None) -> bytes:
    if report.exchanges == 0:
        report.first_frame = state.frame
        report.first_emu_frame = state.emu_frame
    report.last_frame = state.frame
    report.last_emu_frame = state.emu_frame
    report.exchanges += 1
    if prev is not None:
        for i, (a, b) in enumerate(zip(prev, state.ram)):
            if a != b:
                report.changes[i] += 1
    if not report.race_started and (
        mm.read(state.ram, mm.DAY) == 1 and mm.cars_left(state.ram) == 200
        and mm.read(state.ram, mm.GAME_STATE) == 0
    ):
        report.race_started = True
        report.race_start_frame = state.frame
    return state.ram


def format_report(report: HandshakeReport) -> str:
    """Human-readable summary, printed by the CLI."""
    lines: list[str] = []
    hello = report.hello
    if hello is not None:
        lines.append(f"MAME         {hello.mame_version}   system={hello.game}")
        lines.append(f"protocol     v{hello.protocol} (Python v{protocol.PROTOCOL_VERSION})")
        lines.append(f"mechanism    {hello.mechanism}")
        if hello.api:
            lines.append("Lua API      " + ", ".join(f"{k}={v}" for k, v in sorted(hello.api.items())))
        for name, bound in sorted(hello.inputs.items()):
            lines.append(f"input        {name:<6} {bound or 'UNBOUND'}")
        lines.append("")

    lines.append(
        f"exchanges    {report.exchanges}    frames {report.first_frame} -> "
        f"{report.last_frame} ({report.frames_advanced} advanced)")
    if report.first_emu_frame >= 0:
        lost = report.emu_frames_advanced - report.frames_advanced
        lines.append(
            f"emulated     {report.emu_frames_advanced} frames advanced"
            + (f" ({lost} went by between exchanges)" if lost else " (lockstep)"))
    moved = report.moved_addresses
    lines.append(f"RAM          {len(moved)} of {mm.RAM_SIZE} bytes changed at least once")
    busiest = sorted(moved, key=lambda a: -report.changes[a - mm.RAM_BASE])[:8]
    if busiest:
        lines.append("             busiest: " + ", ".join(
            f"{mm.name_of(a)} ({report.changes[a - mm.RAM_BASE]})" for a in busiest))
    if report.race_started:
        lines.append(f"race         started at frame {report.race_start_frame}")
    lines.append("")

    if report.segments:
        lines.append(f"{'segment':<12} {'frames':>6}  {'watching':<14} {'start':>5} "
                     f"{'low':>5} {'high':>5} {'end':>5}  expect   result")
        lines.append("-" * 80)
        for r in report.segments:
            seg = r.segment
            if seg.watch is None:
                lines.append(f"{seg.name:<12} {seg.frames:>6}")
                continue
            result = {True: "ok", False: "FAIL", None: ""}[r.passed]
            lines.append(
                f"{seg.name:<12} {r.frames:>6}  {mm.name_of(seg.watch.addr):<14} "
                f"{r.start:>5} {r.low:>5} {r.high:>5} {r.end:>5}  "
                f"{seg.effect.value:<8} {result}")
        lines.append("")

    if report.lua_logs:
        lines.append("Lua reported:")
        lines.extend(f"  {entry}" for entry in report.lua_logs)
        lines.append("")

    passed, problems = report.verdict()
    lines.append("PASS: bridge round-trips and input reaches Enduro" if passed else "FAIL")
    lines.extend(f"  - {p}" for p in problems)
    return "\n".join(lines)

"""The race state machine: what is happening in the race, decoded from RAM.

Build step 2. Every rule here was read off whole recorded games (spike/
exp_step2_record.py), not assumed:

* ``$AF`` is $FF in attract mode, $01 once Game Reset has armed a race, $00
  while racing, and $FF again at game over. Attract and game over look the same
  in that byte; only history tells them apart. The race starts one frame after
  the button is pressed with Reset released, and never without it.
* A day lasts 13,312 frames whether or not the quota is met. Meeting it latches
  the quota at 0 until the next day; a new day raises ``$AD`` and resets the
  quota (200 on day 1, 300 on day 2).
* The quota counts down by one per car passed and up by one per car that passes
  you, so it never moves by more than one in a frame except at a new day. It is
  **capped at the day's starting quota**: a car that passes you while you are
  at the cap leaves no trace, so ``passed_by`` is a lower bound.
* ``$A3`` is the collision state: bit 7 a car crash (speed drops to 6 and stays
  there ~2 s), bit 6 the roadside (costs about a quarter of the speed).
* Game over freezes the day and quota and drops speed to 0.
* (Step 3) A day changes, or the game ends, only on the last frame of the day's
  clock (game/phases.py). The trophy icon replaces the car icon on the quota
  display **when day 5 begins**, and shows on every day after.

The tracker also records **anomalies**: transitions the model above says cannot
happen. A whole game with none is step 2's evidence that the model is right.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from . import memory_map as mm
from . import phases
from .phases import Phase


class Mode(StrEnum):
    ATTRACT = "attract"
    STARTING = "starting"    # Reset pressed, race not yet running
    RACING = "racing"
    GAME_OVER = "game_over"


class Collision(StrEnum):
    NONE = "none"
    CAR = "car"
    ROADSIDE = "roadside"


class Event(StrEnum):
    RACE_START = "race_start"
    CAR_PASSED = "car_passed"
    PASSED_BY = "passed_by"
    CRASH = "crash"
    ROADSIDE = "roadside"
    RECOVERED = "recovered"
    QUOTA_MET = "quota_met"
    NEW_DAY = "new_day"
    PHASE_CHANGE = "phase_change"
    TROPHY = "trophy"
    GAME_OVER = "game_over"


#: The day on which the game puts the trophy on screen (step 3, from snapshots).
TROPHY_DAY = 5


#: Cars to pass on each day, from the manual; days 1 and 2 confirmed in RAM.
#: Day 3 onwards is assumed to stay at 300 until a game gets there.
def day_quota(day: int) -> int:
    return 200 if day == 1 else 300


@dataclass(frozen=True, slots=True)
class RaceView:
    """One frame, decoded. What the simple agents see."""

    frame: int
    mode: Mode
    day: int
    cars_left: int
    speed: int
    player_x: int
    collision: Collision
    phase: Phase
    frames_left: int
    ram: bytes

    @property
    def quota_met(self) -> bool:
        return self.mode is Mode.RACING and self.cars_left == 0

    @property
    def trophy(self) -> bool:
        """The trophy is on screen: day 5 or later, once a race has run."""
        return self.mode in (Mode.RACING, Mode.GAME_OVER) and self.day >= TROPHY_DAY


def collision_of(byte: int) -> Collision:
    if byte & 0x80:
        return Collision.CAR
    if byte & 0x40:
        return Collision.ROADSIDE
    return Collision.NONE


@dataclass(slots=True)
class DayRecord:
    day: int
    start_frame: int
    passed: int = 0
    passed_by: int = 0       # a lower bound: invisible while the quota is at its cap
    crashes: int = 0
    roadside: int = 0
    quota_met_frame: int | None = None
    end_frame: int | None = None
    cars_left_at_end: int | None = None


@dataclass(slots=True)
class RaceTracker:
    """Feed it every frame's RAM; it keeps the mode and emits events."""

    raced: bool = False
    #: Frames that may go by unreported between two updates. 0 in lockstep, where
    #: every frame is reported; in realtime the game runs on while the agent
    #: decides, and a live paced-dodger game skipped single frames 35 times in
    #: 80,066. The clock may then advance by up to 1 + max_skip per update.
    max_skip: int = 0
    view: RaceView | None = None
    days: list[DayRecord] = field(default_factory=list)
    events: list[tuple[int, Event, dict]] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)

    def update(self, frame: int, ram: bytes) -> list[Event]:
        prev = self.view
        view = self._decode(frame, ram)
        self.view = view
        if prev is None:
            return []
        return self._transitions(prev, view)

    @property
    def mode(self) -> Mode:
        return self.view.mode if self.view else Mode.ATTRACT

    @property
    def day(self) -> DayRecord | None:
        return self.days[-1] if self.days else None

    @property
    def days_completed(self) -> int:
        """Days whose quota was met and which then ended in a new day."""
        return sum(1 for d in self.days if d.end_frame is not None and d.cars_left_at_end == 0)

    # -- decoding -----------------------------------------------------------

    def _decode(self, frame: int, ram: bytes) -> RaceView:
        state = mm.read(ram, mm.GAME_STATE)
        if state == 0x00:
            mode = Mode.RACING
        elif state == 0x01:
            mode = Mode.STARTING
        elif state == 0xFF:
            mode = Mode.GAME_OVER if self.raced else Mode.ATTRACT
        else:
            mode = self.mode
            self.anomalies.append(f"f{frame}: unknown game state ${state:02X}")
        if mode is Mode.RACING:
            self.raced = True
        return RaceView(
            frame=frame,
            mode=mode,
            day=mm.read(ram, mm.DAY),
            cars_left=mm.cars_left(ram),
            speed=mm.read(ram, mm.SPEED),
            player_x=mm.signed(mm.read(ram, mm.PLAYER_X)),
            collision=collision_of(mm.read(ram, mm.COLLISION)),
            phase=phases.phase(ram),
            frames_left=phases.frames_left(ram),
            ram=ram,
        )

    # -- transitions ----------------------------------------------------------

    def _emit(self, frame: int, event: Event, **data) -> Event:
        self.events.append((frame, event, data))
        return event

    def _odd(self, frame: int, msg: str) -> None:
        self.anomalies.append(f"f{frame}: {msg}")

    def _transitions(self, a: RaceView, b: RaceView) -> list[Event]:
        out: list[Event] = []
        f = b.frame

        if a.mode is not b.mode:
            legal = {
                (Mode.ATTRACT, Mode.STARTING),
                (Mode.STARTING, Mode.RACING),
                (Mode.RACING, Mode.GAME_OVER),
            }
            if (a.mode, b.mode) not in legal:
                self._odd(f, f"illegal mode change {a.mode} -> {b.mode}")
            if b.mode is Mode.RACING:
                if b.day != 1 or b.cars_left != day_quota(1):
                    self._odd(f, f"race started on day {b.day} with {b.cars_left} to pass")
                self.days.append(DayRecord(day=b.day, start_frame=f))
                out.append(self._emit(f, Event.RACE_START, day=b.day, cars_left=b.cars_left))
            if b.mode is Mode.GAME_OVER:
                if not 1 <= a.frames_left <= 1 + self.max_skip:
                    self._odd(f, f"game over with {a.frames_left} frames of the day left")
                self._close_day(f, a.cars_left)
                if b.day != a.day or b.cars_left != a.cars_left:
                    self._odd(f, "game over changed the day or the quota")
                out.append(self._emit(f, Event.GAME_OVER, day=b.day, cars_left=b.cars_left))
            return out

        if b.mode is not Mode.RACING:
            return out

        # A new day: the only time the quota may jump.
        if b.day != a.day:
            if b.day != a.day + 1:
                self._odd(f, f"day went {a.day} -> {b.day}")
            # A car can be passed on the very frame a day begins (seen in step 4).
            if b.cars_left not in (day_quota(b.day), day_quota(b.day) - 1):
                self._odd(f, f"day {b.day} started with {b.cars_left} to pass, "
                             f"expected {day_quota(b.day)}")
            if a.cars_left != 0:
                self._odd(f, f"day {a.day} ended with {a.cars_left} left but the race went on")
            if not 1 <= a.frames_left <= 1 + self.max_skip:
                self._odd(f, f"day {a.day} ended with {a.frames_left} frames of its clock left")
            self._close_day(f, a.cars_left)
            self.days.append(DayRecord(day=b.day, start_frame=f))
            out.append(self._emit(f, Event.NEW_DAY, day=b.day, cars_left=b.cars_left))
            if b.cars_left == day_quota(b.day) - 1:
                self.day.passed += 1
                out.append(self._emit(f, Event.CAR_PASSED, cars_left=b.cars_left))
            if b.day == TROPHY_DAY:
                out.append(self._emit(f, Event.TROPHY, day=b.day))
            return out

        if b.phase is not a.phase:
            out.append(self._emit(f, Event.PHASE_CHANGE, phase=b.phase.value,
                                  frames_left=b.frames_left))
        elif not 1 <= a.frames_left - b.frames_left <= 1 + self.max_skip:
            self._odd(f, f"clock went {a.frames_left} -> {b.frames_left}")

        day = self.day
        assert day is not None
        delta = b.cars_left - a.cars_left
        if delta == -1:
            day.passed += 1
            out.append(self._emit(f, Event.CAR_PASSED, cars_left=b.cars_left))
            if b.cars_left == 0:
                day.quota_met_frame = f
                out.append(self._emit(f, Event.QUOTA_MET, day=b.day))
        elif delta == 1:
            if a.cars_left == 0:
                self._odd(f, "quota rose again after it was met")
            day.passed_by += 1
            out.append(self._emit(f, Event.PASSED_BY, cars_left=b.cars_left))
        elif delta:
            self._odd(f, f"quota jumped {a.cars_left} -> {b.cars_left} within a day")
        if b.cars_left > day_quota(b.day):
            self._odd(f, f"{b.cars_left} to pass is above day {b.day}'s quota")

        if b.collision is not a.collision:
            if b.collision is Collision.CAR:
                day.crashes += 1
                out.append(self._emit(f, Event.CRASH, speed_before=a.speed, x=b.player_x))
            elif b.collision is Collision.ROADSIDE and a.collision is Collision.NONE:
                day.roadside += 1
                out.append(self._emit(f, Event.ROADSIDE, speed_before=a.speed, x=b.player_x))
            elif b.collision is Collision.NONE:
                out.append(self._emit(f, Event.RECOVERED, speed=b.speed))
            # CAR -> ROADSIDE is the tail of a crash, not a new contact.
        return out

    def _close_day(self, frame: int, cars_left: int) -> None:
        if self.day is not None and self.day.end_frame is None:
            self.day.end_frame = frame
            self.day.cars_left_at_end = cars_left

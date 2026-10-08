"""What an agent is: something that turns a RaceView into a held steer and pedal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ..game.race import RaceView
from ..mame.protocol import Pedal, Steer


#: Recorder code order. Fixed here rather than taken from the enums, so that 0 is
#: "nothing held" and stays so if an enum is ever reordered.
_STEERS = (Steer.NONE, Steer.LEFT, Steer.RIGHT)
_PEDALS = (Pedal.COAST, Pedal.ACCEL, Pedal.BRAKE)


@dataclass(frozen=True, slots=True)
class Control:
    steer: Steer = Steer.NONE
    pedal: Pedal = Pedal.COAST

    def code(self) -> int:
        """One byte for the recorder: steer * 3 + pedal. 0 is nothing held."""
        return _STEERS.index(self.steer) * 3 + _PEDALS.index(self.pedal)

    @classmethod
    def from_code(cls, code: int) -> "Control":
        return cls(_STEERS[code // 3], _PEDALS[code % 3])


class Agent(Protocol):
    name: str

    def reset(self, seed: int) -> None:
        """Called once per game, before the race starts."""

    def act(self, view: RaceView) -> Control:
        """Called every racing frame. The returned control is held for one frame."""

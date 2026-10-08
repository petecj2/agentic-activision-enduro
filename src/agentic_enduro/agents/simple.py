"""The blind rungs: no knowledge of traffic, only of the controls."""

from __future__ import annotations

import random

from ..game.race import RaceView
from ..mame.protocol import Pedal, Steer
from .base import Control


class Idle:
    name = "idle"

    def reset(self, seed: int) -> None:
        pass

    def act(self, view: RaceView) -> Control:
        return Control()


class FullThrottle:
    name = "full-throttle"

    def reset(self, seed: int) -> None:
        pass

    def act(self, view: RaceView) -> Control:
        return Control(pedal=Pedal.ACCEL)


class RandomControls:
    """Random steer and pedal, each choice held for ``hold`` frames.

    Weighted towards the throttle (6:1:2 accelerate:brake:coast) and towards
    going straight (2:1:1), as in the step 2 recordings, so that it covers
    ground and still reaches both roadsides.
    """

    name = "random"

    def __init__(self, hold: int = 15) -> None:
        self.hold = hold
        self._rng = random.Random(0)
        self._current = Control()
        self._left = 0

    def reset(self, seed: int) -> None:
        self._rng = random.Random(seed)
        self._left = 0

    def act(self, view: RaceView) -> Control:
        if self._left == 0:
            steer = self._rng.choices([Steer.NONE, Steer.LEFT, Steer.RIGHT], [2, 1, 1])[0]
            pedal = self._rng.choices([Pedal.ACCEL, Pedal.BRAKE, Pedal.COAST], [6, 1, 2])[0]
            self._current = Control(steer, pedal)
            self._left = self.hold
        self._left -= 1
        return self._current

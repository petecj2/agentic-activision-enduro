"""`paced-dodger`: "go only as fast as it takes", with the measured quota rules.

Rung 5 (AGENT-LADDER.md §5.2). The lookahead `dodger` drives; this sets its
target speed every frame from the quota and the clock:

* **Quota met:** cruise at traffic speed. Nothing can be lost until daybreak (the
  counter latches at 0), so every further pass is risk for nothing.
* **Behind schedule:** fast. The schedule is a straight line from the day's quota
  at its start to zero ``reserve`` frames before daybreak, so a day is planned to
  finish with time in hand rather than at the bell.
* **Ahead of schedule:** steady, a little slower, trading surplus for fewer
  crashes.

One posture for the whole day: phases are the next rung's job.
"""

from __future__ import annotations

from ..game import driving
from ..game.phases import DAY_FRAMES
from ..game.race import RaceView, day_quota
from .base import Control
from .dodger import Dodger


class PacedDodger(Dodger):
    name = "paced-dodger"

    def __init__(self, fast: int = 90, steady: int = 75, reserve: int = 1_500,
                 **kwargs) -> None:
        super().__init__(target_speed=fast, **kwargs)
        self.fast, self.steady, self.reserve = fast, steady, reserve

    def schedule(self, view: RaceView) -> float:
        """Cars that should still be left now, to finish ``reserve`` frames early."""
        quota = day_quota(view.day)
        usable = DAY_FRAMES - self.reserve
        left_of_usable = max(0, view.frames_left - self.reserve)
        return quota * left_of_usable / usable

    def act(self, view: RaceView) -> Control:
        if view.quota_met:
            self.target_speed = driving.traffic_speed(view.ram)
        elif view.cars_left > self.schedule(view):
            self.target_speed = self.fast
        else:
            self.target_speed = self.steady
        return super().act(view)

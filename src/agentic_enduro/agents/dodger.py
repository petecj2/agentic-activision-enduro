"""`dodger`: tactics alone, with lookahead. A fixed target speed.

Rung 4 of the ladder (AGENT-LADDER.md §4.4). Every ``every`` frames it tries
each plan, three lanes times three pedal policies (keep going, hold speed,
drop back below traffic speed), rolls each one forward ``horizon`` frames with the
measured models (game/lookahead.py), and keeps the best:

* a plan that crashes loses to any plan that doesn't, and among crashing plans
  the later crash wins (it leaves more time to replan);
* among clean plans, more cars passed wins, then more ground gained on the
  traffic over the horizon (a plan stuck behind a car at traffic speed gains
  none, which is how the first lookahead version got stuck), then end speed;
* plus open road ahead in the lane the plan ends in;
* changing lane costs a little, so it doesn't weave for nothing.

This replaces the first version's per-lane margin rule (now `margin-dodger`),
which only looked at the nearest car in each lane and so drove into traps: a car
ahead, another alongside, and the free lane beyond it. A rollout sees the whole
pattern, so it brakes or crosses while there is still time to.

**Stalemates.** At traffic speed, boxed in by a car ahead and another alongside,
nothing moves relative to anything else: every plan that accelerates crashes,
and holding is clean but gains nothing, so a rollout scored only on ground
gained holds forever (it did, for a whole day). Traffic all moves at one speed,
so the pack never reshuffles by itself. The way out is to drop back until the
car alongside is ahead, then cross behind it to an open lane; what makes that
score is ``room``, the open road ahead in the lane a plan ends in.

It sees what the player sees (fog hides depth >= 4.0) unless ``ram_view``.
"""

from __future__ import annotations

from ..game import driving, traffic
from ..game.lookahead import Outcome, PedalPlan, Plan, brake_floor, rollout
from ..game.race import Collision, RaceView
from ..game.traffic import Lane
from ..mame.protocol import Pedal, Steer
from .base import Control

PLANS = tuple(Plan(lane, pedal) for lane in Lane for pedal in PedalPlan)

#: Score units: one car passed is worth 100; one slot of depth gained, 60; one
#: slot of open road ahead at the end of the horizon, 30. Room is what tells a
#: boxed-in car that an open lane is worth reaching even when, within the
#: horizon, getting there gains nothing.
PASS_VALUE = 100
GAIN_VALUE = 60
ROOM_VALUE = 30
SWITCH_COST = 15
CRASH = -100_000


class Dodger:
    name = "dodger"

    def __init__(self, target_speed: int = 80, *, ram_view: bool = False,
                 horizon: int = 90, every: int = 2) -> None:
        self.target_speed = target_speed
        self.ram_view = ram_view
        self.horizon = horizon
        self.every = every
        self.reset(0)

    def reset(self, seed: int) -> None:
        self.plan = Plan(Lane.CENTRE, PedalPlan.GO)
        self._tick = 0

    def score(self, plan: Plan, outcome: Outcome) -> float:
        if outcome.crash_at is not None:
            return CRASH + outcome.crash_at
        s = (outcome.passed * PASS_VALUE + outcome.gained * GAIN_VALUE
             + outcome.room * ROOM_VALUE + outcome.end_speed)
        if plan.lane is not self.plan.lane:
            s -= SWITCH_COST
        return s

    def choose(self, view: RaceView) -> Plan:
        cars = traffic.cars(view.ram)
        if not self.ram_view:
            cars = traffic.visible(cars, view.phase)
        common = dict(x=view.player_x, speed=view.speed, cars=cars,
                      traffic_speed=driving.traffic_speed(view.ram),
                      target_speed=self.target_speed, horizon=self.horizon)
        return max(PLANS, key=lambda p: self.score(p, rollout(p, **common)))

    def act(self, view: RaceView) -> Control:
        # In a crash the button does nothing; keep the plan and replan after.
        if view.collision is not Collision.CAR and self._tick % self.every == 0:
            self.plan = self.choose(view)
        self._tick += 1

        target_x = driving.LANE_X[self.plan.lane]
        steer = Steer.NONE
        if view.player_x < target_x - 1:
            steer = Steer.LEFT
        elif view.player_x > target_x + 1:
            steer = Steer.RIGHT

        floor = brake_floor(driving.traffic_speed(view.ram))
        if self.plan.pedal is PedalPlan.BRAKE and view.speed > floor:
            pedal = Pedal.BRAKE
        elif self.plan.pedal is PedalPlan.GO and view.speed < self.target_speed:
            pedal = Pedal.ACCEL
        elif view.speed > self.target_speed + 2:
            pedal = Pedal.BRAKE   # the target came down (paced-dodger)
        else:
            pedal = Pedal.COAST
        return Control(steer, pedal)

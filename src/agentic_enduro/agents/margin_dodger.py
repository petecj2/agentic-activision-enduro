"""`margin-dodger`: the first `dodger`, kept for comparison. Lanes by time margin.

Rung 4 of the ladder (AGENT-LADDER.md §5.1). Every frame it:

1. **Sees** the traffic the player could see (``traffic.visible``), or all of
   RAM's when built with ``ram_view``.
2. **Times each lane**: frames until the lane's nearest car reaches contact
   depth, minus the frames it takes to steer there. That **margin** is what a
   lane is worth. Getting to the far lane means crossing the centre, so the
   centre must stay clear for as long as the crossing takes, and no lane can be
   entered while a car is alongside in it (that is a side-swipe).
3. **Picks the lane with the most margin**, staying put unless another is
   better by ``SWITCH_FRAMES`` or the current one is running out.
4. **Steers** to the lane's measured centre (``driving.LANE_X``) with feedback,
   which also absorbs the road's curve.
5. **Sets the pedal**: accelerate to the target speed and coast there; brake
   when even the best lane's margin is too small, which is the trap the first
   version drove into: a car ahead, a car alongside, and the free lane on the
   far side of it.

All of the geometry and timing comes from game/driving.py, measured in step 4.
"""

from __future__ import annotations

from ..game import driving, traffic
from ..game.race import RaceView
from ..game.traffic import Lane
from ..mame.protocol import Pedal, Steer
from .base import Control

#: Margin for a lane with no approaching car.
CLEAR = 1_000.0

#: Switch lanes only for at least this many frames more margin...
SWITCH_FRAMES = 15
#: ...or when the current lane has less than this left.
URGENT_FRAMES = 30

#: Frames of slack for reaction and the steering controller's settling.
REACTION = 8

#: Brake when the best lane's margin is below this.
BRAKE_FRAMES = 12

#: A car shallower than this is alongside: entering its lane would side-swipe it.
ALONGSIDE = 1.3


class MarginDodger:
    name = "margin-dodger"

    def __init__(self, target_speed: int = 80, *, ram_view: bool = False,
                 brake_frames: float = BRAKE_FRAMES, switch_frames: float = SWITCH_FRAMES,
                 urgent_frames: float = URGENT_FRAMES) -> None:
        self.target_speed = target_speed
        self.ram_view = ram_view
        self.brake_frames = brake_frames
        self.switch_frames = switch_frames
        self.urgent_frames = urgent_frames
        self.lane = Lane.CENTRE

    def reset(self, seed: int) -> None:
        self.lane = Lane.CENTRE

    def _nearest(self, view: RaceView) -> dict[Lane, float | None]:
        cars = traffic.cars(view.ram)
        if not self.ram_view:
            cars = traffic.visible(cars, view.phase)
        nearest: dict[Lane, float | None] = {lane: None for lane in Lane}
        for car in cars:
            d = nearest[car.lane]
            if d is None or car.depth < d:
                nearest[car.lane] = car.depth
        return nearest

    @staticmethod
    def _contact_in(depth: float | None, close: float) -> float:
        """Frames until a car at ``depth`` reaches contact; CLEAR if it never does."""
        if depth is None or close <= 0:
            return CLEAR
        return max(0.0, depth - driving.CONTACT_DEPTH) / close

    def _margins(self, view: RaceView) -> dict[Lane, float]:
        nearest = self._nearest(view)
        close = driving.closing(view.speed - driving.traffic_speed(view.ram))
        rate = driving.steer_rate(max(view.speed, 6))
        x = view.player_x
        contact = {lane: self._contact_in(nearest[lane], close) for lane in Lane}

        margins = {}
        for lane in Lane:
            reach = abs(driving.LANE_X[lane] - x) / rate
            margin = contact[lane] - reach
            if lane is not self.lane:
                margin -= REACTION
                d = nearest[lane]
                if d is not None and d < ALONGSIDE and not driving.hits(x, lane):
                    margin = -CLEAR       # a car alongside: no way in
                if {lane, self.lane} == {Lane.LEFT, Lane.RIGHT}:
                    # The crossing passes through the centre's hit zone.
                    dc = nearest[Lane.CENTRE]
                    out_of_centre = abs(driving.LANE_X[lane] - x) / rate
                    if (dc is not None and dc < ALONGSIDE) or contact[Lane.CENTRE] < out_of_centre:
                        margin = -CLEAR
            margins[lane] = margin
        return margins

    def act(self, view: RaceView) -> Control:
        margins = self._margins(view)
        best = max(margins, key=margins.get)
        current = margins[self.lane]
        if best is not self.lane and (margins[best] > current + self.switch_frames
                                      or current < self.urgent_frames):
            self.lane = best

        target_x = driving.LANE_X[self.lane]
        steer = Steer.NONE
        if view.player_x < target_x - 1:
            steer = Steer.LEFT
        elif view.player_x > target_x + 1:
            steer = Steer.RIGHT

        if max(margins.values()) < self.brake_frames:
            pedal = Pedal.BRAKE
        elif view.speed < self.target_speed:
            pedal = Pedal.ACCEL
        else:
            pedal = Pedal.COAST
        return Control(steer, pedal)

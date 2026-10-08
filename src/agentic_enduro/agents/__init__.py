"""Policies: the rungs of the ladder (AGENT-LADDER.md)."""

from __future__ import annotations

from .base import Agent, Control
from .dodger import Dodger
from .margin_dodger import MarginDodger
from .paced import PacedDodger
from .simple import FullThrottle, Idle, RandomControls

#: name -> (factory, one-line description)
REGISTRY: dict[str, tuple[type[Agent], str]] = {
    "idle": (Idle, "presses nothing: does the harness end a game cleanly on a missed quota?"),
    "full-throttle": (FullThrottle, "holds the button, never steers"),
    "random": (RandomControls, "random steer and pedal, each held for a seeded number of frames"),
    "margin-dodger": (MarginDodger, "first dodger: lanes by time margin to the nearest car (step 4)"),
    "dodger": (Dodger, "fixed target speed; picks lane and pedal by rolling plans forward"),
    "paced-dodger": (PacedDodger, "dodger with target speed from quota pace; cruises once met"),
}


def make(name: str, **params) -> Agent:
    """Build an agent. ``params`` go to its constructor (``--param`` on the CLI)."""
    try:
        cls, _ = REGISTRY[name]
    except KeyError:
        raise ValueError(f"unknown agent {name!r}; known: {', '.join(REGISTRY)}") from None
    return cls(**params)


__all__ = ["Agent", "Control", "REGISTRY", "make"]

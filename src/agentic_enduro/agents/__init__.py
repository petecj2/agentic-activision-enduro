"""Policies. Step 2 has only the bottom rungs of the ladder (PLAN §5.4)."""

from __future__ import annotations

from .base import Agent, Control
from .simple import FullThrottle, Idle, RandomControls

#: name -> (factory, one-line description)
REGISTRY: dict[str, tuple[type[Agent], str]] = {
    "idle": (Idle, "presses nothing: does the harness end a game cleanly on a missed quota?"),
    "full-throttle": (FullThrottle, "holds the button, never steers"),
    "random": (RandomControls, "random steer and pedal, each held for a seeded number of frames"),
}


def make(name: str) -> Agent:
    try:
        cls, _ = REGISTRY[name]
    except KeyError:
        raise ValueError(f"unknown agent {name!r}; known: {', '.join(REGISTRY)}") from None
    return cls()


__all__ = ["Agent", "Control", "REGISTRY", "make"]

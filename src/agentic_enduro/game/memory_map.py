"""Enduro's RAM addresses, and how sure we are of each.

The 2600 has 128 bytes of RAM at $80-$FF and nothing else: no video RAM. A state
packet carries all of it, indexed from 0, so ``ram[addr - RAM_BASE]``.

Status is part of the map on purpose. Pac-Man's lesson was that a plausible
unverified address is worse than none, so nothing reads a CANDIDATE address as
if it were fact. Step 3 (the RAM probe) promotes or replaces candidates.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

RAM_BASE = 0x80
RAM_SIZE = 128


class Status(StrEnum):
    VERIFIED = "verified"    # behaviour checked in the emulator
    CANDIDATE = "candidate"  # seen to respond in the spike; meaning unconfirmed


@dataclass(frozen=True, slots=True)
class Address:
    addr: int
    name: str
    meaning: str
    status: Status
    source: str


QUOTA_LO = Address(0xAB, "quota_lo", "cars left to pass, BCD tens and units", Status.VERIFIED, "ALE, spike")
QUOTA_HI = Address(0xAC, "quota_hi", "cars left to pass, BCD hundreds", Status.VERIFIED, "ALE, spike")
DAY = Address(0xAD, "day", "day, 1-based; 0 before the first race", Status.VERIFIED, "ALE, OCAtari, spike")
GAME_STATE = Address(
    0xAF, "game_state", "$FF in attract and after game over; $01 just after Reset; $00 racing",
    Status.VERIFIED, "ALE, spike",
)
SPEED = Address(0x96, "speed", "player speed: rises with the button, falls with brake",
                Status.CANDIDATE, "spike")
PLAYER_X = Address(0xAE, "player_x", "lateral position or drift: left raises it, right lowers it",
                   Status.CANDIDATE, "OCAtari, spike")
CLOCK = Address(0xB1, "clock", "time left in the day; falls from $FF", Status.CANDIDATE, "ALE (commented out), spike")

ALL = (QUOTA_LO, QUOTA_HI, DAY, GAME_STATE, SPEED, PLAYER_X, CLOCK)


def read(ram: bytes, address: Address) -> int:
    return ram[address.addr - RAM_BASE]


def bcd(byte: int) -> int:
    return (byte >> 4) * 10 + (byte & 0x0F)


def cars_left(ram: bytes) -> int:
    return bcd(read(ram, QUOTA_HI)) * 100 + bcd(read(ram, QUOTA_LO))


def name_of(addr: int) -> str:
    """``$AD day``, or just ``$9B`` for an address with no name yet."""
    for a in ALL:
        if a.addr == addr:
            return f"${addr:02X} {a.name}"
    return f"${addr:02X}"

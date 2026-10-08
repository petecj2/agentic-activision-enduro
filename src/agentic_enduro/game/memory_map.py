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
SPEED = Address(0x96, "speed",
                "player speed: the button raises it, brake lowers it, coasting holds it; "
                "a car crash drops it to 6 and holds it there ~2 s",
                Status.VERIFIED, "spike, step 2 traces")
PLAYER_X = Address(0xAE, "player_x",
                   "signed lateral offset from the road centre, left positive, about -26..+24; "
                   "the road's curve drifts it",
                   Status.VERIFIED, "OCAtari, step 2 traces")
COLLISION = Address(0xA3, "collision",
                    "0 clear; bit 7 car crash, bit 6 roadside; bit 4 the side "
                    "(roadside: 0 left, 1 right); low nibble a countdown",
                    Status.VERIFIED, "step 2 traces")
CLOCK = Address(0xB1, "clock",
                "day clock: steps down once every 256 frames, 52 steps a day; low six bits "
                "count 63..0 skipping 12 values after step 27; top two bits advance per day",
                Status.VERIFIED, "step 3, 7 assisted days")
FRAME_TIMER = Address(0xB0, "frame_timer", "counts down by one every frame; wraps into the clock",
                      Status.VERIFIED, "step 3")
CAR_SLOTS = Address(0x9B, "car_slots",
                    "first of seven depth slots $9B-$A1, nearest first; 0 empty; bit 4 clear "
                    "centre lane, else bit 0 picks right (1) or left (0); bits 5-7 not decoded",
                    Status.VERIFIED, "OCAtari, step 3 against 1,889 snapshots")
SCROLL = Address(0xBB, "scroll",
                 "how far between slots the traffic is: 0..120 in steps of 8, wrapping at 128; "
                 "depth = slot + $BB/128; cars shift a slot when it wraps", Status.VERIFIED, "step 3")
TRAFFIC_SPEED = Address(0xB8, "traffic_speed",
                        "traffic speed on the scale of $96: 24, 31, 38, 41, 44, 45, 46 on days "
                        "1-7; traffic approaches only when speed exceeds it",
                        Status.VERIFIED, "step 4: closing rate is zero exactly there")

ALL = (QUOTA_LO, QUOTA_HI, DAY, GAME_STATE, SPEED, PLAYER_X, COLLISION, CLOCK, FRAME_TIMER,
       CAR_SLOTS, SCROLL, TRAFFIC_SPEED)


def read(ram: bytes, address: Address) -> int:
    return ram[address.addr - RAM_BASE]


def bcd(byte: int) -> int:
    return (byte >> 4) * 10 + (byte & 0x0F)


def signed(byte: int) -> int:
    return byte - 256 if byte > 127 else byte


def cars_left(ram: bytes) -> int:
    return bcd(read(ram, QUOTA_HI)) * 100 + bcd(read(ram, QUOTA_LO))


def name_of(addr: int) -> str:
    """``$AD day``, or just ``$9B`` for an address with no name yet."""
    for a in ALL:
        if a.addr == addr:
            return f"${addr:02X} {a.name}"
    return f"${addr:02X}"

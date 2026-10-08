"""Wire protocol: decoding is tolerant of shape, strict about the RAM blob."""

from __future__ import annotations

import json

import pytest

from agentic_enduro.mame import protocol
from agentic_enduro.mame.protocol import Hello, Pedal, ProtocolError, State, Steer

RAM_HEX = bytes(range(128)).hex()


def test_state_decodes_ram_and_held_inputs():
    line = json.dumps({"type": "state", "frame": 5, "emu_frame": 7, "ram": RAM_HEX,
                       "steer": "LEFT", "pedal": "ACCEL"})
    state = protocol.decode(line)
    assert isinstance(state, State)
    assert state.frame == 5 and state.emu_frame == 7
    assert state.ram == bytes(range(128))
    assert state.steer is Steer.LEFT and state.pedal is Pedal.ACCEL


@pytest.mark.parametrize("ram", [None, "zz" * 128, "00" * 127, "00" * 129])
def test_a_bad_ram_blob_is_refused_not_padded(ram):
    """A short blob would shift every address; refuse it rather than guess."""
    with pytest.raises(ProtocolError):
        protocol.decode(json.dumps({"type": "state", "frame": 1, "ram": ram}))


def test_unknown_held_values_fall_back_to_neutral():
    state = protocol.decode(json.dumps({"type": "state", "ram": RAM_HEX,
                                        "steer": "SIDEWAYS", "pedal": 3}))
    assert state.steer is Steer.NONE and state.pedal is Pedal.COAST


def test_hello_reports_missing_inputs_and_ram_window():
    hello = protocol.decode(json.dumps({
        "type": "hello", "protocol": 1, "ram_base": 128, "ram_size": 128,
        "inputs": {"LEFT": ":joyport1:joy:JOY P1 Left", "RESET": ""},
    }))
    assert isinstance(hello, Hello)
    assert hello.missing_inputs == ["RESET"]
    assert (hello.ram_base, hello.ram_size) == (0x80, 128)


@pytest.mark.parametrize("line", ["not json", "[1,2]", '{"type":"nonsense"}'])
def test_garbage_raises_protocol_error(line):
    with pytest.raises(ProtocolError):
        protocol.decode(line)


def test_action_omits_what_it_does_not_change():
    """Absent fields mean "keep holding", so a bare action is a no-op."""
    assert protocol.action() == {"type": "action"}
    assert protocol.action(Steer.RIGHT) == {"type": "action", "steer": "RIGHT"}
    assert protocol.action(pedal=Pedal.BRAKE, reset=True) == {
        "type": "action", "pedal": "BRAKE", "pulse": "RESET"}


def test_encode_is_compact_and_newline_terminated():
    """The Lua parser was not written for whitespace."""
    out = protocol.encode(protocol.action(Steer.LEFT, Pedal.ACCEL))
    assert out.endswith(b"\n") and b" " not in out

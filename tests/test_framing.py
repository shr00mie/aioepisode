"""Framing, GET shapes, and live-capture fixtures."""

from __future__ import annotations

import json
from pathlib import Path

from aioepisode import (
    extract_json_objects,
    parse_bool01,
    parse_indexed_map,
    parse_stereo_mono,
    volume_from_ha,
    volume_to_ha,
)
from aioepisode.const import SEND_TERMINATOR_LF, SOURCE_DISCONNECTED

FIXTURES = Path(__file__).parent / "fixtures"


def test_extract_json_objects_brace_balanced() -> None:
    objects, rest = extract_json_objects('{"type":"login","status":200} leftover')
    assert objects == [{"type": "login", "status": 200}]
    assert rest == " leftover"


def test_extract_json_objects_nested_and_braces_in_strings() -> None:
    payload = '{"type":"x","value":{"a":1},"note":"not } yet"}'
    objects, rest = extract_json_objects(payload)
    assert rest == ""
    assert objects[0]["note"] == "not } yet"
    assert objects[0]["value"] == {"a": 1}


def test_extract_two_concatenated_objects() -> None:
    objects, rest = extract_json_objects('{"a":1}{"b":2}')
    assert rest == ""
    assert objects == [{"a": 1}, {"b": 2}]


def test_live_login_400_is_bare_json() -> None:
    freeze = json.loads((FIXTURES / "protocol_freeze.json").read_text())
    raw = bytes.fromhex(freeze["login_rx_400_hex"])
    assert not raw.endswith(b"\n")
    assert not raw.endswith(b"\x00")
    objects, rest = extract_json_objects(raw.decode("utf-8"))
    assert rest == ""
    assert objects == [{"type": "login", "status": 400}]
    send = json.dumps({"type": "login", "username": "episode", "password": "***"}, separators=(",", ":")).encode()
    assert SEND_TERMINATOR_LF == b"\n"
    assert (send + SEND_TERMINATOR_LF).endswith(b"\n")


def test_set_ack_type_is_set_not_get() -> None:
    ack = json.loads((FIXTURES / "set_outputvol_402.json").read_text())
    assert ack["type"] == "set_outputvol"
    assert ack["status"] == 402


def test_volume_roundtrip() -> None:
    assert volume_to_ha("75") == 0.75
    assert volume_from_ha(0.75) == 75
    assert volume_from_ha(1.5) == 100
    assert volume_from_ha(-1) == 0


def test_parse_bool01() -> None:
    assert parse_bool01("1") is True
    assert parse_bool01("0") is False
    assert parse_bool01("Off") is False


def test_parse_stereo_mono() -> None:
    assert parse_stereo_mono("0") == "0"
    assert parse_stereo_mono("Stereo") == "0"
    assert parse_stereo_mono("1") == "1"
    assert parse_stereo_mono("Mono") == "1"
    assert parse_stereo_mono("Off") == "1"


def test_fixture_shapes() -> None:
    vol = json.loads((FIXTURES / "get_outputvol.json").read_text())
    mapping = parse_indexed_map(vol["value"])
    assert mapping[0] == "75"
    assert set(mapping) == {0, 1, 2, 3}
    names = json.loads((FIXTURES / "get_inputname.json").read_text())
    named = parse_indexed_map(names["value"], name_key="name")
    assert named[0] == "Sonos Port"
    ip = json.loads((FIXTURES / "get_ip.json").read_text())
    assert ip["type"] == "get_ip"
    assert ip["value"]["ipaddress"] == "192.168.1.162"
    sources = json.loads((FIXTURES / "get_outputsource1_disconnected.json").read_text())
    disconnected = parse_indexed_map(sources["value"])
    assert disconnected[0] == str(SOURCE_DISCONNECTED)
    stereo = json.loads((FIXTURES / "get_stereomono.json").read_text())
    stereo_map = parse_indexed_map(stereo["value"])
    assert parse_stereo_mono(stereo_map[0]) == "0"
    assert parse_stereo_mono(stereo_map[1]) == "1"
    assert parse_stereo_mono(stereo_map[3]) == "1"
    dsp = json.loads((FIXTURES / "get_dsppreset.json").read_text())
    dsp_map = parse_indexed_map(dsp["value"])
    assert dsp_map[1] == "3"
    assert dsp_map[3] == "39"
    temp = json.loads((FIXTURES / "get_temperature.json").read_text())
    assert temp["value"] == "38"
    outs = json.loads((FIXTURES / "get_outputname.json").read_text())
    out_map = parse_indexed_map(outs["value"])
    assert out_map[0] == "Family Room"

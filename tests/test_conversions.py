"""Value conversion helpers used by the websocket client."""

from __future__ import annotations

from aioepisode import (
    parse_bool01,
    parse_stereo_mono,
    volume_from_ha,
    volume_to_ha,
)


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

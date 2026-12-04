"""HA entity surface against the fake amp (and optional live host)."""

from __future__ import annotations

import asyncio
import os

import pytest

from aioepisode import EpisodeClient, volume_from_ha, volume_to_ha
from aioepisode.const import SOURCE_DISCONNECTED, ZONE_COUNT
from fake_amp import FakeEpisodeAmp


def _diagnostics(client: EpisodeClient, state) -> dict:
    return {
        "amp": {
            "name": state.name,
            "power_on": state.power_on,
            "standby": state.standby,
            "temperature": state.temperature,
            "ip": state.ip,
            "inputs": [{"index": item.index, "name": item.name} for item in state.inputs],
            "zones": [
                {
                    "index": zone.index,
                    "name": zone.name,
                    "volume": zone.volume,
                    "muted": zone.muted,
                    "source": zone.source,
                }
                for zone in state.zones
            ],
        },
        "client": {
            "host": client.host,
            "port": client.port,
            "last_status": client.last_status,
            "last_type": client.last_type,
        },
    }


async def _verify_four_zones(client: EpisodeClient) -> dict:
    await client.async_set_powerstatus(True)
    state = await client.async_poll(include_dsp=True)
    assert len(state.zones) == ZONE_COUNT
    assert len(state.inputs) == 4
    await client.async_set_output_volume(0, 40)
    await client.async_set_mute(0, False)
    await client.async_set_source(0, 0)
    state = await client.async_poll()
    assert state.zones[0].volume == 40
    assert state.zones[0].muted is False
    assert state.zones[0].source == 0
    assert volume_to_ha(state.zones[0].volume) == pytest.approx(0.4)
    assert volume_from_ha(0.4) == 40
    await client.async_set_mute(0, True)
    await client.async_disconnect_source(0)
    state = await client.async_poll()
    assert state.zones[0].muted is True
    assert state.zones[0].source == SOURCE_DISCONNECTED
    dump = _diagnostics(client, await client.async_poll(include_dsp=True))
    assert dump["amp"]["name"]
    assert len(dump["amp"]["zones"]) == ZONE_COUNT
    return dump


def test_ha_surface_four_zones_volume_mute_source_power() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(amp.host, amp.port, amp.username, amp.password)
            await client.async_connect()
            try:
                dump = await _verify_four_zones(client)
                assert dump["client"]["last_status"] in (200, 300, 700, None)
            finally:
                await client.async_disconnect()

    asyncio.run(_test())


@pytest.mark.skipif(not os.environ.get("EPISODE_PASSWORD"), reason="live amp password not set")
def test_live_amp_ha_surface() -> None:
    async def _test() -> None:
        host = os.environ.get("EPISODE_HOST", "192.168.1.162")
        port = int(os.environ.get("EPISODE_PORT", "8080"))
        user = os.environ.get("EPISODE_USERNAME", "episode")
        password = os.environ["EPISODE_PASSWORD"]
        client = EpisodeClient(host, port, user, password)
        await client.async_connect()
        try:
            dump = await _verify_four_zones(client)
            assert dump["amp"]["name"]
        finally:
            await client.async_disconnect()

    asyncio.run(_test())

"""WebSocket client against the fake amp."""

from __future__ import annotations

import asyncio
import json

import pytest

from aioepisode import (
    EpisodeAuthError,
    EpisodeClient,
    EpisodeCommandError,
    EpisodeDefaultPasswordError,
    MODEL_8D,
    MODEL_16D,
    MODEL_GENERIC,
    async_discover,
    async_validate_login,
    model_for_zone_count,
    parse_stereo_mono,
    topology_for_model,
)
from aioepisode.const import (
    COMMAND_TIMEOUT_SECONDS,
    FRAME_LOG_MAX,
    HEARTBEAT_INTERVAL_SECONDS,
    SOURCE_DISCONNECTED,
    STATUS_LOGIN_REQUIRED,
)
from fake_amp import FakeEpisodeAmp


def run(coro):
    return asyncio.run(coro)


async def _client(amp: FakeEpisodeAmp) -> EpisodeClient:
    client = EpisodeClient(amp.host, amp.port, amp.username, amp.password)
    await client.async_connect()
    return client


def test_login_and_ampname() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                assert await client.async_get_ampname() == "Lab Amp"
            finally:
                await client.async_disconnect()

    run(_test())


def test_frame_log_redacts_password_and_is_bounded() -> None:
    async def _test() -> None:
        password = "super-secret-password"
        async with FakeEpisodeAmp(password=password) as amp:
            client = EpisodeClient(amp.host, amp.port, amp.username, password)
            await client.async_connect()
            try:
                for frame in client.frame_log:
                    assert password not in frame["utf8"]
                    assert password.encode().hex() not in frame["hex"]
                assert client.frame_log.maxlen == FRAME_LOG_MAX
                for _ in range(FRAME_LOG_MAX + 20):
                    await client.async_get_ampname()
                assert len(client.frame_log) <= FRAME_LOG_MAX
            finally:
                await client.async_disconnect()
            assert len(client.frame_log) == 0

    run(_test())


def test_bad_password() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp(password="secret") as amp:
            client = EpisodeClient(amp.host, amp.port, amp.username, "wrong")
            with pytest.raises(EpisodeAuthError):
                await client.async_connect()

    run(_test())


def test_default_password() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp(default_password_mode=True) as amp:
            client = EpisodeClient(amp.host, amp.port, "episode", "episode")
            with pytest.raises(EpisodeDefaultPasswordError):
                await client.async_connect()

    run(_test())


def test_402_relogin() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                amp.inject_status = STATUS_LOGIN_REQUIRED
                name = await client.async_get_ampname()
                assert name == "Lab Amp"
            finally:
                await client.async_disconnect()

    run(_test())


def test_serialized_commands() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await asyncio.gather(
                    client.async_set_output_volume(0, 30),
                    client.async_set_output_volume(1, 40),
                    client.async_set_mute(0, True),
                )
                state = await client.async_poll()
                assert state.zones[0].volume == 30
                assert state.zones[1].volume == 40
                assert state.zones[0].muted is True
            finally:
                await client.async_disconnect()

    run(_test())


def test_volume_mute_source_power() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_powerstatus(True)
                await client.async_set_output_volume(0, 55)
                await client.async_volume_step(0, True)
                await client.async_set_source(0, 2)
                await client.async_set_mute(0, False)
                state = await client.async_poll()
                assert state.power_on is True
                assert state.zones[0].volume == 56
                assert state.zones[0].source == 2
                assert state.zones[0].muted is False
                assert state.auto_mode == 0
                assert state.manual_power_controls is True
            finally:
                await client.async_disconnect()

    run(_test())


def test_automode_audio_sense_hides_manual_power() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            amp.automode = "2"
            client = await _client(amp)
            try:
                state = await client.async_poll()
                assert state.auto_mode == 2
                assert state.manual_power_controls is False
            finally:
                await client.async_disconnect()

    run(_test())


def test_zone_on_off_and_last_zone_standby() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_powerstatus(True)
                await client.async_set_source(0, 0)
                await client.async_set_mute(0, False)
                await client.async_set_source(1, 1)
                await client.async_set_mute(0, True)
                await client.async_set_source(0, SOURCE_DISCONNECTED)
                state = await client.async_poll()
                assert state.zones[0].is_connected is False
                assert state.zones[1].is_connected is True
                await client.async_set_mute(1, True)
                await client.async_set_source(1, SOURCE_DISCONNECTED)
                await client.async_set_powerstatus(False)
                state = await client.async_poll()
                assert state.power_on is False
                assert state.standby is True
            finally:
                await client.async_disconnect()

    run(_test())


def test_unsol_does_not_steal_command_reply() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                amp.prepend_unsol = True
                assert await client.async_get_ampname() == "Lab Amp"
            finally:
                await client.async_disconnect()

    run(_test())


def test_validate_login() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            name = await async_validate_login(
                amp.host, amp.port, amp.username, amp.password
            )
            assert name == "Lab Amp"

    run(_test())


@pytest.mark.parametrize(
    ("zone_count", "expected_model"),
    [
        (1, "EA-RSP-2D-200"),
        (4, "EA-RSP-8D-100"),
        (6, "EA-RSP-12D-100"),
        (8, "EA-RSP-16D-100"),
    ],
)
def test_discover_and_poll_topology(zone_count: int, expected_model: str) -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp(zone_count=zone_count) as amp:
            identity = await async_discover(
                amp.host, amp.port, amp.username, amp.password
            )
            assert identity.zone_count == zone_count
            assert identity.input_count == zone_count
            assert identity.detected_model == expected_model
            assert identity.name == "Lab Amp"

            client = await _client(amp)
            try:
                state = await client.async_poll()
                assert len(state.zones) == zone_count
                assert len(state.inputs) == zone_count
                assert state.model == expected_model
                forced = await client.async_poll(
                    zone_count=4,
                    input_count=4,
                    model="EA-RSP-8D-100",
                )
                assert len(forced.zones) == 4
                assert forced.model == "EA-RSP-8D-100"
            finally:
                await client.async_disconnect()

    run(_test())


def test_model_helpers() -> None:
    assert model_for_zone_count(4) == MODEL_8D
    assert model_for_zone_count(99) == MODEL_GENERIC
    assert topology_for_model(MODEL_16D) == (8, 8)
    assert topology_for_model("unknown") == (4, 4)


def test_dsp_poll_and_set() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_dsp_field("set_dsppreset", 0, "3")
                await client.async_set_dsp_field("set_stereomono", 0, "1")
                await client.async_set_dsp_field("set_bridgemode", 0, "1")
                state = await client.async_poll(include_dsp=True)
                assert state.zones[0].dsp_preset == 3
                assert state.zones[0].stereo_mono == "1"
                assert state.zones[0].bridged is True
                assert state.zones[1].stereo_mono == "1"
                assert state.ip["ipaddress"] == "192.168.1.50"
                assert state.temperature == "42"
                assert parse_stereo_mono("Off") == "1"
            finally:
                await client.async_disconnect()

    run(_test())


def test_zone_config_and_output_group_always_polled() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_dsp_field("set_dsppreset", 0, "2")
                await client.async_set_dsp_field("set_maxvol", 0, "80")
                await client.async_set_dsp_field("set_turnonvol", 0, "30")
                await client.async_set_output_group(0, 2)
                await client.async_set_output_group(1, 2)
                state = await client.async_poll(include_dsp=False)
                assert state.zones[0].dsp_preset == 2
                assert state.zones[0].max_vol == 80
                assert state.zones[0].turn_on_vol == 30
                assert state.zones[0].output_group == 2
                assert state.zones[1].output_group == 2
                assert state.zones[0].bridged is False
            finally:
                await client.async_disconnect()

    run(_test())


def test_skips_mismatched_reply_before_turnonvol() -> None:
    """A stale get_maxvol must not be applied as get_turnonvol."""

    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_dsp_field("set_maxvol", 0, "80")
                await client.async_set_dsp_field("set_turnonvol", 0, "30")
                amp.prepend_wrong_type = "get_maxvol"
                state = await client.async_poll(include_dsp=False)
                assert state.zones[0].max_vol == 80
                assert state.zones[0].turn_on_vol == 30
            finally:
                await client.async_disconnect()

    run(_test())


def test_turnon_volume_is_read_from_websocket_snapshot() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_set_dsp_field("set_maxvol", 0, "80")
                await client.async_set_dsp_field("set_turnonvol", 0, "30")
                state = await client.async_poll(include_dsp=False)
                assert state.zones[0].max_vol == 80
                assert state.zones[0].turn_on_vol == 30
                puts = [
                    request
                    for request in amp.requests
                    if request.get("direction") == "put"
                ]
                assert puts
                assert all("changed_item" in request for request in puts)
                assert all("changed-item" not in request for request in puts)
            finally:
                await client.async_disconnect()

    run(_test())


def test_voltage_trigger_standby_is_off_without_error() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            amp.standby = True
            amp.standby_status = 701
            amp.automode = "1"
            client = await _client(amp)
            try:
                state = await client.async_poll()
                assert state.power_on is False
                assert state.standby is True
                assert state.last_status == 701
                assert state.auto_mode == 1
                assert state.manual_power_controls is False
            finally:
                await client.async_disconnect()

    run(_test())


def test_websocket_mute_value_one_is_unmuted() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            amp.mute[1] = "1"
            amp.mute[0] = "on"
            client = await _client(amp)
            try:
                state = await client.async_poll()
                assert state.zones[0].muted is True
                assert state.zones[1].muted is False
                await client.async_set_mute(2, True)
                assert amp.mute[2] == "on"
                await client.async_set_mute(2, False)
                assert amp.mute[2] == "off"
            finally:
                await client.async_disconnect()

    run(_test())


def test_default_tcp_port_uses_web_ui_websocket() -> None:
    client = EpisodeClient("10.20.1.6", 8080, "episode", "secret")
    assert client.websocket_url == "ws://10.20.1.6:80/ws"
    direct = EpisodeClient("10.20.1.6", 3000, "episode", "secret")
    assert direct.websocket_url == "ws://10.20.1.6:3000/ws"


def test_disconnect_does_not_log_out() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            await client.async_disconnect()
            assert all(request.get("type") != "logout" for request in amp.requests)
            assert amp.logged_in is True

    run(_test())


def test_dsp_values_follow_zone_preset() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            amp.dsp[0] = "2"
            amp.presets["POP"]["delay"]["delay_sec"] = "3"
            amp.presets["POP"]["tilt"][0]["low_tilt_freq"] = "250"
            client = await _client(amp)
            try:
                state = await client.async_poll(include_dsp=True)
                assert state.zones[0].dsp_preset == 2
                assert state.zones[0].delay_ms == 3
                assert state.zones[0].low_tilt_freq == 250
                await client.async_set_dsp_field("set_lowtiltfreq", 0, "300")
                assert amp.presets["POP"]["tilt"][0]["low_tilt_freq"] == "300"
                state = await client.async_poll(include_dsp=True)
                assert state.zones[0].low_tilt_freq == 300
            finally:
                await client.async_disconnect()

    run(_test())


def test_reported_model_is_used_for_identity() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            identity = await async_discover(
                amp.host, amp.port, amp.username, amp.password
            )
            assert identity.detected_model == "EA-RSP-8D-100"

    run(_test())


def test_timeout_disconnects_for_clean_reconnect() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(
                amp.host,
                amp.port,
                amp.username,
                amp.password,
                command_timeout=0.2,
            )
            await client.async_connect()
            assert client.connected
            amp.drop_replies = True
            with pytest.raises(TimeoutError):
                await client.async_get_ampname()
            assert client.connected is False
            amp.drop_replies = False
            assert await client.async_get_ampname() == "Lab Amp"
            assert client.connected
            await client.async_disconnect()

    run(_test())


def test_min_command_interval_paces_requests() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(
                amp.host,
                amp.port,
                amp.username,
                amp.password,
                min_command_interval=0.05,
            )
            await client.async_connect()
            loop = asyncio.get_running_loop()
            start = loop.time()
            await client.async_get_ampname()
            await client.async_get_ampname()
            await client.async_get_ampname()
            elapsed = loop.time() - start
            # Login reply -> 1st GET -> 2nd GET -> 3rd GET = 3 intervals (~150 ms).
            assert elapsed >= 0.12
            await client.async_disconnect()

    run(_test())


def test_command_timeout_default_is_8s() -> None:
    assert COMMAND_TIMEOUT_SECONDS == 8.0


@pytest.mark.parametrize("status", [405, 408])
def test_signed_out_status_logs_in_again(status: int) -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                logins_before = sum(
                    request.get("type") == "login" for request in amp.requests
                )
                amp.inject_status = status
                assert await client.async_get_ampname() == "Lab Amp"
                logins_after = sum(
                    request.get("type") == "login" for request in amp.requests
                )
                assert logins_after == logins_before + 1
            finally:
                await client.async_disconnect()

    run(_test())


def test_rejected_write_raises_command_error() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                amp.reject_puts = True
                with pytest.raises(EpisodeCommandError):
                    await client.async_set_output_volume(0, 25)
                assert amp.output_vol[0] == "20"
            finally:
                await client.async_disconnect()

    run(_test())


def test_device_identifiers_are_redacted() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_poll()
                stored = str(client.last_payloads) + str(list(client.frame_log))
                assert "TEST-SERIAL-0001" not in stored
                assert "00:11:22:33:44:55" not in stored
                assert amp.password not in stored
            finally:
                await client.async_disconnect()

    run(_test())


def test_volume_step_uses_current_volume() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await client.async_poll()
                # Simulate a change made by the web UI after the last read.
                amp.output_vol[0] = "40"
                await client.async_volume_step(0, True)
                assert amp.output_vol[0] == "41"
                await client.async_volume_step(0, False)
                assert amp.output_vol[0] == "40"
            finally:
                await client.async_disconnect()

    run(_test())


def test_mismatched_dsp_preset_keeps_defaults() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            amp.dsp[0] = "2"
            amp.presets["FLAT"]["tilt"][0]["low_tilt_freq"] = "250"
            amp.return_flat_preset = True
            client = await _client(amp)
            try:
                state = await client.async_poll(include_dsp=True)
                assert state.zones[0].dsp_preset == 2
                assert state.zones[0].low_tilt_freq != 250
            finally:
                await client.async_disconnect()

    run(_test())


def test_cancelled_request_disconnects() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(
                amp.host,
                amp.port,
                amp.username,
                amp.password,
                min_command_interval=0.0,
            )
            await client.async_connect()
            assert client.connected
            amp.drop_replies = True
            task = asyncio.create_task(client.async_get_ampname())
            await asyncio.sleep(0.05)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert client.connected is False
            amp.drop_replies = False
            assert await client.async_get_ampname() == "Lab Amp"
            assert client.connected
            await client.async_disconnect()

    run(_test())


async def _close_server_connections(amp: FakeEpisodeAmp) -> None:
    for connection in list(amp._connections):
        await connection.close()
    await asyncio.sleep(0.05)


def test_heartbeat_interval_matches_web_ui() -> None:
    assert HEARTBEAT_INTERVAL_SECONDS == 5.0
    client = EpisodeClient("127.0.0.1", 80, "episode", "episode")
    assert client.heartbeat_interval == 5.0


def test_client_sends_application_heartbeat() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(
                amp.host,
                amp.port,
                amp.username,
                amp.password,
                heartbeat_interval=0.05,
            )
            await client.async_connect()
            try:
                await asyncio.sleep(0.2)
                heartbeats = [
                    request
                    for request in amp.requests
                    if request.get("type") == "heartbeat_request"
                ]
                assert len(heartbeats) >= 2
                assert client.connected
                state = await client.async_poll()
                assert state.name == "Lab Amp"
            finally:
                await client.async_disconnect()
            assert all(request.get("type") != "logout" for request in amp.requests)

    run(_test())


def test_client_answers_heartbeat_sent_by_amplifier() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = EpisodeClient(
                amp.host,
                amp.port,
                amp.username,
                amp.password,
                heartbeat_interval=0.05,
            )
            await client.async_connect()
            try:
                for connection in list(amp._connections):
                    await connection.send(json.dumps({"type": "heartbeat_request"}))
                await asyncio.sleep(0.2)
                replies = [
                    request
                    for request in amp.requests
                    if request.get("type") == "heartbeat_request"
                    and request.get("status") == 200
                ]
                assert replies
                assert client.connected
            finally:
                await client.async_disconnect()

    run(_test())


def test_poll_reconnects_once_after_closed_socket() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await _close_server_connections(amp)
                logins_before = sum(
                    request.get("type") == "login" for request in amp.requests
                )
                state = await client.async_poll()
                assert state.name == "Lab Amp"
                logins_after = sum(
                    request.get("type") == "login" for request in amp.requests
                )
                assert logins_after == logins_before + 1
                assert client.connected
            finally:
                await client.async_disconnect()

    run(_test())


def test_write_reconnects_when_socket_closed_before_send() -> None:
    async def _test() -> None:
        async with FakeEpisodeAmp() as amp:
            client = await _client(amp)
            try:
                await _close_server_connections(amp)
                await client.async_set_output_volume(0, 35)
                assert amp.output_vol[0] == "35"
                writes = [
                    request
                    for request in amp.requests
                    if request.get("type") == "configure"
                    and request.get("direction") == "put"
                ]
                assert len(writes) == 1
            finally:
                await client.async_disconnect()

    run(_test())


def test_poll_fails_when_amplifier_stays_unreachable() -> None:
    async def _test() -> None:
        amp = FakeEpisodeAmp()
        await amp.start()
        client = await _client(amp)
        try:
            await amp.stop()
            await asyncio.sleep(0.05)
            with pytest.raises(ConnectionError):
                await client.async_poll()
        finally:
            await client.async_disconnect()

    run(_test())

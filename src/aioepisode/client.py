"""Asyncio TCP JSON client for the Episode EA-RSP API.

Frozen live framing (EA-RSP-8D-100): JSON+LF send, brace-balanced receive of
bare JSON (amp does not NUL/LF-terminate replies). GET `value` omitted.
"""

from __future__ import annotations

import asyncio
from collections import deque
import json
import logging
import socket
from typing import Any

from .exceptions import (
    EpisodeAuthError,
    EpisodeCommandError,
    EpisodeDefaultPasswordError,
    EpisodeError,
    EpisodeVoltageTriggerError,
)
from .const import (
    ATTR_STATUS,
    ATTR_TYPE,
    ATTR_VALUE,
    AUTO_MODE_POWER_BUTTON,
    COMMAND_TIMEOUT_SECONDS,
    FRAME_LOG_MAX,
    MIN_COMMAND_INTERVAL_SECONDS,
    OUTPUT_GROUP_MAX,
    POWER_WAKE_SECONDS,
    POWER_WAKE_TIMEOUT_SECONDS,
    SEND_TERMINATOR_LF,
    SOURCE_DISCONNECTED,
    STATUS_AUTH,
    STATUS_DEFAULT_PASSWORD,
    STATUS_LOCKED,
    STATUS_LOGIN_REQUIRED,
    STATUS_OK,
    STATUS_REPEAT,
    STATUS_STANDBY,
    STATUS_VOLTAGE_TRIGGER,
    TYPE_DEVICE_REBOOT,
    TYPE_GET_AMPNAME,
    TYPE_GET_AUTOMODE,
    TYPE_GET_BRIDGEMODE,
    TYPE_GET_DELAYMS,
    TYPE_GET_DSPPRESET,
    TYPE_GET_GAINOFFSET,
    TYPE_GET_OUTPUTGROUP,
    TYPE_GET_HIGHPASSENABLE,
    TYPE_GET_HIGHPASSFILTER,
    TYPE_GET_HIGHPASSFREQ,
    TYPE_GET_HIGHTILTENABLE,
    TYPE_GET_HIGHTILTFREQ,
    TYPE_GET_HIGHTILTGAIN,
    TYPE_GET_INPUTNAME,
    TYPE_GET_INPUTVOL,
    TYPE_GET_IP,
    TYPE_GET_LIMITER,
    TYPE_GET_LOWPASSENABLE,
    TYPE_GET_LOWPASSFILTER,
    TYPE_GET_LOWPASSFREQ,
    TYPE_GET_LOWTILTENABLE,
    TYPE_GET_LOWTILTFREQ,
    TYPE_GET_LOWTILTGAIN,
    TYPE_GET_MAXVOL,
    TYPE_GET_MUTEOUTPUT,
    TYPE_GET_OUTPUTNAME,
    TYPE_GET_OUTPUTSOURCE1,
    TYPE_GET_OUTPUTSOURCE2,
    TYPE_GET_OUTPUTSOURCE2MODE,
    TYPE_GET_OUTPUTVOL,
    TYPE_GET_POWERSTATUS,
    TYPE_GET_STEREOMONO,
    TYPE_GET_TEMPERATURE,
    TYPE_GET_TURNONVOL,
    TYPE_LOGIN,
    TYPE_SET_INPUTVOL,
    TYPE_SET_MUTEOUTPUT,
    TYPE_SET_OUTPUTGROUP,
    TYPE_SET_OUTPUTSOURCE1,
    TYPE_SET_OUTPUTVOL,
    TYPE_SET_OUTPUTVOLSIGN,
    TYPE_SET_POWERSTATUS,
    VOL_DOWN,
    VOL_UP,
    VOLUME_MAX,
    VOLUME_MIN,
    model_for_zone_count,
)
from .models import AmpIdentity, AmpState, InputState, ZoneState

_LOGGER = logging.getLogger(__name__)

_OMIT = object()


def extract_json_objects(buffer: str) -> tuple[list[dict[str, Any]], str]:
    """Split a TCP buffer into complete JSON objects via brace matching."""
    objects: list[dict[str, Any]] = []
    depth = 0
    start: int | None = None
    in_string = False
    escape = False
    i = 0
    while i < len(buffer):
        ch = buffer[i]
        if start is None:
            if ch == "{":
                start = i
                depth = 1
                in_string = False
                escape = False
            i += 1
            continue
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                raw = buffer[start : i + 1]
                objects.append(json.loads(raw))
                buffer = buffer[i + 1 :]
                i = 0
                start = None
                continue
        i += 1
    return objects, buffer


def parse_indexed_map(value: Any, *, name_key: str = "value") -> dict[int, str]:
    """Parse driver-style `[{index, value|name}, ...]` arrays."""
    result: dict[int, str] = {}
    if not isinstance(value, list):
        return result
    for item in value:
        if not isinstance(item, dict) or "index" not in item:
            continue
        raw = item.get(name_key, item.get("value", ""))
        result[int(item["index"])] = "" if raw is None else str(raw)
    return result


def parse_bool01(raw: str | None) -> bool:
    """Interpret `"1"` as true; everything else (including `"0"`, `"Off"`) as false for SET-shaped values."""
    if raw is None:
        return False
    return raw not in ("0", "Off", "off", "false", "")


def parse_stereo_mono(raw: str | None) -> str:
    """Normalize GET stereo/mono to SET values: `"0"` stereo, `"1"` mono.

    SET uses `"0"`/`"1"`. Control4 GET compared against `"Off"` (Off = mono).
    """
    if raw is None:
        return "0"
    if raw in ("1", "Mono", "mono", "Off", "off"):
        return "1"
    return "0"


def volume_to_ha(raw: int | str) -> float:
    value = int(raw)
    value = max(VOLUME_MIN, min(VOLUME_MAX, value))
    return value / float(VOLUME_MAX)


def volume_from_ha(level: float) -> int:
    return max(VOLUME_MIN, min(VOLUME_MAX, int(round(level * VOLUME_MAX))))


class EpisodeClient:
    """Persistent TCP client with a one-in-flight command queue."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        *,
        send_terminator: bytes = SEND_TERMINATOR_LF,
        command_timeout: float = COMMAND_TIMEOUT_SECONDS,
        min_command_interval: float = MIN_COMMAND_INTERVAL_SECONDS,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.send_terminator = send_terminator
        self.command_timeout = command_timeout
        self.min_command_interval = min_command_interval
        self.last_status: int | None = None
        self.last_type: str | None = None
        self.last_payloads: dict[str, Any] = {}
        self.frame_log: deque[dict[str, str]] = deque(maxlen=FRAME_LOG_MAX)
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._recv_buffer = ""
        self._pending_objects: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._logged_in = False
        self._next_send_at = 0.0

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._writer.is_closing()

    async def async_connect(self) -> None:
        self._reader, self._writer = await asyncio.open_connection(self.host, self.port)
        self._enable_tcp_keepalive()
        self._recv_buffer = ""
        self._pending_objects = []
        self._logged_in = False
        self._next_send_at = 0.0
        try:
            await self.async_login()
        except Exception:
            await self.async_disconnect()
            raise

    def _enable_tcp_keepalive(self) -> None:
        """Keep the amp session warm without opening extra TCP connections."""
        if self._writer is None:
            return
        sock = self._writer.get_extra_info("socket")
        if sock is None:
            return
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            if hasattr(socket, "TCP_KEEPIDLE"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
            if hasattr(socket, "TCP_KEEPINTVL"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 10)
            if hasattr(socket, "TCP_KEEPCNT"):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
        except OSError as err:
            _LOGGER.debug("TCP keepalive not applied: %s", err)

    async def async_disconnect(self) -> None:
        writer = self._writer
        self._reader = None
        self._writer = None
        self._logged_in = False
        self._recv_buffer = ""
        self._pending_objects = []
        self._next_send_at = 0.0
        self.frame_log.clear()
        if writer is None:
            return
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass

    async def async_login(self) -> dict[str, Any]:
        payload = {
            ATTR_TYPE: TYPE_LOGIN,
            "username": self.username,
            "password": self.password,
        }
        response = await self._async_transact(payload, allow_login_retry=False)
        self._logged_in = True
        return response

    async def async_request(
        self,
        msg_type: str,
        *,
        value: Any = _OMIT,
        expect_reply: bool = True,
    ) -> dict[str, Any] | None:
        payload: dict[str, Any] = {ATTR_TYPE: msg_type}
        if value is not _OMIT:
            payload[ATTR_VALUE] = value
        async with self._lock:
            try:
                if not self.connected:
                    await self.async_connect()
                if expect_reply:
                    return await self._async_transact(payload, allow_login_retry=True)
                await self._async_send(payload)
                return None
            except (TimeoutError, ConnectionError, OSError, asyncio.CancelledError):
                # Drop the half-dead or interrupted socket so the next call
                # reconnects cleanly instead of reading stale frames or leaking
                # amp sessions.
                await self.async_disconnect()
                raise

    async def async_get(self, msg_type: str) -> dict[str, Any]:
        response = await self.async_request(msg_type)
        if response is None:
            raise EpisodeCommandError(f"No response for {msg_type}")
        return response

    async def async_set_indexed(self, msg_type: str, index: int, value: str) -> dict[str, Any]:
        response = await self.async_request(
            msg_type,
            value=[{"index": index, "value": str(value)}],
        )
        if response is None:
            raise EpisodeCommandError(f"No response for {msg_type}")
        return response

    async def async_get_ampname(self) -> str:
        response = await self.async_get(TYPE_GET_AMPNAME)
        value = response.get(ATTR_VALUE, "")
        return value if isinstance(value, str) else str(value)

    async def async_get_powerstatus(self) -> bool:
        response = await self.async_get(TYPE_GET_POWERSTATUS)
        value = response.get(ATTR_VALUE, "0")
        return parse_bool01(str(value))

    async def async_get_automode(self) -> int:
        """Return Power Mode: 0=Power Button, 1=Voltage Trigger, 2=Audio Sense."""
        response = await self.async_get(TYPE_GET_AUTOMODE)
        value = response.get(ATTR_VALUE, str(AUTO_MODE_POWER_BUTTON))
        try:
            return int(str(value).strip())
        except ValueError:
            return AUTO_MODE_POWER_BUTTON

    async def async_set_powerstatus(self, on: bool) -> None:
        previous_timeout = self.command_timeout
        self.command_timeout = max(previous_timeout, POWER_WAKE_TIMEOUT_SECONDS)
        try:
            await self.async_request(TYPE_SET_POWERSTATUS, value="1" if on else "0")
            if on:
                await asyncio.sleep(POWER_WAKE_SECONDS)
        finally:
            self.command_timeout = previous_timeout

    async def async_set_output_volume(self, index: int, volume: int) -> None:
        await self.async_set_indexed(TYPE_SET_OUTPUTVOL, index, str(volume))

    async def async_volume_step(self, index: int, up: bool) -> None:
        await self.async_set_indexed(
            TYPE_SET_OUTPUTVOLSIGN,
            index,
            VOL_UP if up else VOL_DOWN,
        )

    async def async_set_mute(self, index: int, muted: bool) -> None:
        await self.async_set_indexed(TYPE_SET_MUTEOUTPUT, index, "1" if muted else "0")

    async def async_set_source(self, index: int, source: int) -> None:
        await self.async_set_indexed(TYPE_SET_OUTPUTSOURCE1, index, str(source))

    async def async_disconnect_source(self, index: int) -> None:
        await self.async_set_source(index, SOURCE_DISCONNECTED)

    async def async_set_output_group(self, index: int, group: int) -> None:
        await self.async_set_indexed(TYPE_SET_OUTPUTGROUP, index, str(group))

    async def async_reboot(self) -> None:
        await self.async_request(TYPE_DEVICE_REBOOT, expect_reply=False)

    async def async_poll(
        self,
        *,
        include_dsp: bool = False,
        zone_count: int | None = None,
        input_count: int | None = None,
        model: str | None = None,
    ) -> AmpState:
        """GET core (and optional DSP) state into an AmpState.

        When zone_count / input_count are set, build contiguous indexes 0..n-1
        (pad missing API entries; ignore extras). Otherwise derive counts from
        the returned indexed maps.
        """
        name = await self.async_get_ampname()
        try:
            power_on = await self.async_get_powerstatus()
            standby = self.last_status == STATUS_STANDBY
        except EpisodeCommandError as err:
            if err.status == STATUS_STANDBY:
                power_on = False
                standby = True
            else:
                raise

        try:
            auto_mode = await self.async_get_automode()
        except EpisodeCommandError:
            auto_mode = AUTO_MODE_POWER_BUTTON

        input_payload = (await self.async_get(TYPE_GET_INPUTNAME)).get(ATTR_VALUE)
        input_names = parse_indexed_map(input_payload, name_key="name")
        if not input_names:
            input_names = parse_indexed_map(input_payload)
        output_names = parse_indexed_map(
            (await self.async_get(TYPE_GET_OUTPUTNAME)).get(ATTR_VALUE),
        )
        volumes = parse_indexed_map((await self.async_get(TYPE_GET_OUTPUTVOL)).get(ATTR_VALUE))
        mutes = parse_indexed_map((await self.async_get(TYPE_GET_MUTEOUTPUT)).get(ATTR_VALUE))
        sources = parse_indexed_map((await self.async_get(TYPE_GET_OUTPUTSOURCE1)).get(ATTR_VALUE))

        if input_count is None:
            input_indexes = sorted(input_names) if input_names else []
        else:
            input_indexes = list(range(input_count))

        if zone_count is None:
            zone_keys = set(output_names) | set(volumes) | set(mutes) | set(sources)
            zone_indexes = sorted(zone_keys) if zone_keys else []
        else:
            zone_indexes = list(range(zone_count))

        inputs = [
            InputState(index=i, name=input_names.get(i, f"Input {i + 1}"))
            for i in input_indexes
        ]
        zones: list[ZoneState] = []
        for i in zone_indexes:
            source_raw = sources.get(i, str(SOURCE_DISCONNECTED))
            try:
                source = int(source_raw)
            except ValueError:
                source = SOURCE_DISCONNECTED
            vol_raw = volumes.get(i, "20")
            try:
                volume = int(float(vol_raw))
            except ValueError:
                volume = 20
            zone = ZoneState(
                index=i,
                name=output_names.get(i, f"Zone {i + 1}"),
                volume=volume,
                muted=parse_bool01(mutes.get(i, "0")),
                source=source,
                last_source=source if source >= 0 else 0,
            )
            zones.append(zone)

        detected_model = model_for_zone_count(len(zones))
        state = AmpState(
            name=name or "Episode Amp",
            model=model or detected_model,
            power_on=power_on and not standby,
            standby=standby,
            auto_mode=auto_mode,
            last_status=self.last_status,
            last_type=self.last_type,
            inputs=inputs,
            zones=zones,
        )

        await self._async_poll_zone_config(state)
        if include_dsp:
            await self._async_poll_dsp(state)
        return state

    async def async_discover_identity(self) -> AmpIdentity:
        """Login already done; read amp name and topology from GET arrays."""
        name = await self.async_get_ampname()
        input_payload = (await self.async_get(TYPE_GET_INPUTNAME)).get(ATTR_VALUE)
        input_names = parse_indexed_map(input_payload, name_key="name")
        if not input_names:
            input_names = parse_indexed_map(input_payload)
        output_names = parse_indexed_map(
            (await self.async_get(TYPE_GET_OUTPUTNAME)).get(ATTR_VALUE),
        )
        zone_count = len(output_names) if output_names else 0
        input_count = len(input_names) if input_names else 0
        if zone_count == 0 and input_count > 0:
            zone_count = input_count
        if input_count == 0 and zone_count > 0:
            input_count = zone_count
        return AmpIdentity(
            name=name or "Episode Amp",
            detected_model=model_for_zone_count(zone_count),
            zone_count=zone_count,
            input_count=input_count,
        )

    async def _async_apply_zone_fields(
        self,
        state: AmpState,
        field_gets: tuple[tuple[str, str, str], ...],
    ) -> None:
        for msg_type, attr, kind in field_gets:
            mapping = parse_indexed_map((await self.async_get(msg_type)).get(ATTR_VALUE))
            for zone in state.zones:
                raw = mapping.get(zone.index)
                if raw is None:
                    continue
                if kind == "bool":
                    setattr(zone, attr, parse_bool01(raw))
                elif kind == "stereo":
                    setattr(zone, attr, parse_stereo_mono(raw))
                elif kind == "int":
                    try:
                        setattr(zone, attr, int(float(raw)))
                    except ValueError:
                        pass
                elif kind == "float":
                    try:
                        setattr(zone, attr, float(raw))
                    except ValueError:
                        pass
                else:
                    setattr(zone, attr, raw)

    async def _async_poll_zone_config(self, state: AmpState) -> None:
        await self._async_apply_zone_fields(
            state,
            (
                (TYPE_GET_DSPPRESET, "dsp_preset", "int"),
                (TYPE_GET_MAXVOL, "max_vol", "int"),
                (TYPE_GET_TURNONVOL, "turn_on_vol", "int"),
                (TYPE_GET_OUTPUTGROUP, "output_group", "int"),
            ),
        )
        for zone in state.zones:
            zone.output_group = max(0, min(OUTPUT_GROUP_MAX, zone.output_group))

    async def _async_poll_dsp(self, state: AmpState) -> None:
        ip_resp = await self.async_get(TYPE_GET_IP)
        ip_val = ip_resp.get(ATTR_VALUE, {})
        state.ip = ip_val if isinstance(ip_val, dict) else {}

        temp_resp = await self.async_get(TYPE_GET_TEMPERATURE)
        temp_val = temp_resp.get(ATTR_VALUE)
        state.temperature = None if temp_val is None else str(temp_val)

        trims = parse_indexed_map((await self.async_get(TYPE_GET_INPUTVOL)).get(ATTR_VALUE))
        for inp in state.inputs:
            try:
                inp.trim = int(float(trims.get(inp.index, "0")))
            except ValueError:
                inp.trim = 0

        await self._async_apply_zone_fields(
            state,
            (
                (TYPE_GET_BRIDGEMODE, "bridged", "bool"),
                (TYPE_GET_STEREOMONO, "stereo_mono", "stereo"),
                (TYPE_GET_GAINOFFSET, "gain_offset", "int"),
                (TYPE_GET_OUTPUTSOURCE2, "source2", "int"),
                (TYPE_GET_OUTPUTSOURCE2MODE, "source2_mode", "str"),
                (TYPE_GET_LOWTILTENABLE, "low_tilt_enable", "bool"),
                (TYPE_GET_LOWTILTFREQ, "low_tilt_freq", "int"),
                (TYPE_GET_LOWTILTGAIN, "low_tilt_gain", "int"),
                (TYPE_GET_HIGHTILTENABLE, "high_tilt_enable", "bool"),
                (TYPE_GET_HIGHTILTFREQ, "high_tilt_freq", "int"),
                (TYPE_GET_HIGHTILTGAIN, "high_tilt_gain", "int"),
                (TYPE_GET_LOWPASSENABLE, "lowpass_enable", "bool"),
                (TYPE_GET_LOWPASSFREQ, "lowpass_freq", "int"),
                (TYPE_GET_LOWPASSFILTER, "lowpass_filter", "str"),
                (TYPE_GET_HIGHPASSENABLE, "highpass_enable", "bool"),
                (TYPE_GET_HIGHPASSFREQ, "highpass_freq", "int"),
                (TYPE_GET_HIGHPASSFILTER, "highpass_filter", "str"),
                (TYPE_GET_DELAYMS, "delay_ms", "float"),
                (TYPE_GET_LIMITER, "limiter", "str"),
            ),
        )

    async def async_set_dsp_field(self, msg_type: str, index: int, value: str) -> None:
        await self.async_set_indexed(msg_type, index, value)

    async def async_set_input_trim(self, index: int, value: int) -> None:
        await self.async_set_indexed(TYPE_SET_INPUTVOL, index, str(value))

    async def _async_transact(
        self,
        payload: dict[str, Any],
        *,
        allow_login_retry: bool,
    ) -> dict[str, Any]:
        expect_type = str(payload.get(ATTR_TYPE, ""))
        try:
            await self._async_send(payload)
            response = await self._async_read_matching(expect_type)
            self._schedule_next_send()
            self._record(response)
            status = _status_of(response)
            if status == STATUS_LOGIN_REQUIRED and allow_login_retry:
                await self.async_login()
                await self._async_send(payload)
                response = await self._async_read_matching(expect_type)
                self._schedule_next_send()
                self._record(response)
                status = _status_of(response)
            self._raise_for_status(status, response)
            return response
        except (TimeoutError, ConnectionError, OSError, asyncio.CancelledError):
            await self.async_disconnect()
            raise

    def _raise_for_status(self, status: int | None, response: dict[str, Any]) -> None:
        if status is None or status in (STATUS_OK, STATUS_REPEAT, STATUS_STANDBY):
            return
        if status in (STATUS_AUTH, STATUS_LOCKED, STATUS_LOGIN_REQUIRED):
            raise EpisodeAuthError(f"Authentication failed ({status})")
        if status == STATUS_DEFAULT_PASSWORD:
            raise EpisodeDefaultPasswordError(
                "Default password must be changed in the amplifier web UI"
            )
        if status == STATUS_VOLTAGE_TRIGGER:
            raise EpisodeVoltageTriggerError(
                "Amplifier is in Voltage Trigger mode; switch to audio mode in the web UI"
            )
        raise EpisodeCommandError(
            f"Command failed: type={response.get(ATTR_TYPE)} status={status}",
            status=status,
        )

    def _record(self, response: dict[str, Any]) -> None:
        self.last_type = str(response.get(ATTR_TYPE, "")).replace(" ", "")
        self.last_status = _status_of(response)
        self.last_payloads[self.last_type] = response

    def _schedule_next_send(self) -> None:
        if self.min_command_interval > 0:
            self._next_send_at = (
                asyncio.get_running_loop().time() + self.min_command_interval
            )

    async def _async_send(self, payload: dict[str, Any]) -> None:
        if self._writer is None:
            raise EpisodeError("Not connected")
        if self.min_command_interval > 0:
            delay = self._next_send_at - asyncio.get_running_loop().time()
            if delay > 0:
                await asyncio.sleep(delay)
        if self._writer is None:
            raise EpisodeError("Not connected")
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8") + self.send_terminator
        _LOGGER.debug("Episode TX %s", payload.get(ATTR_TYPE))
        self._log_frame("tx", data, payload)
        self._writer.write(data)
        await self._writer.drain()
        self._schedule_next_send()

    def _log_frame(self, direction: str, data: bytes, payload: dict[str, Any] | None = None) -> None:
        if payload is not None and "password" in payload:
            safe = {**payload, "password": "***"}
            text = json.dumps(safe, separators=(",", ":"))
            if self.send_terminator and data.endswith(self.send_terminator):
                text_bytes = text.encode("utf-8") + self.send_terminator
            else:
                text_bytes = text.encode("utf-8")
            msg_type = str(safe.get(ATTR_TYPE, ""))
        else:
            text = data.decode("utf-8", errors="replace")
            if self.password:
                text = text.replace(self.password, "***")
            text_bytes = text.encode("utf-8", errors="replace")
            msg_type = str((payload or {}).get(ATTR_TYPE, ""))
        self.frame_log.append(
            {
                "dir": direction,
                "hex": text_bytes.hex(),
                "utf8": text,
                "type": msg_type,
            }
        )

    async def _async_read_matching(self, expect_type: str, *, max_skips: int = 10) -> dict[str, Any]:
        """Read the next JSON object whose type matches the request.

        The amp can emit unsolicited frames or stale replies; applying a
        ``get_maxvol`` payload to ``get_turnonvol`` would couple the two knobs.
        """
        skipped = 0
        while skipped <= max_skips:
            obj = await self._async_read_object()
            got = str(obj.get(ATTR_TYPE, "")).replace(" ", "")
            if got == expect_type:
                return obj
            skipped += 1
            _LOGGER.warning(
                "Skipping unexpected amplifier reply type %s (wanted %s)",
                got,
                expect_type,
            )
        raise EpisodeCommandError(
            f"Did not receive matching reply for {expect_type} after {max_skips} skips"
        )

    async def _async_read_object(self) -> dict[str, Any]:
        if self._reader is None:
            raise EpisodeError("Not connected")
        deadline = asyncio.get_running_loop().time() + self.command_timeout
        while True:
            while self._pending_objects:
                obj = self._pending_objects.pop(0)
                msg_type = str(obj.get(ATTR_TYPE, "")).replace(" ", "")
                if msg_type.startswith("unsol_"):
                    _LOGGER.debug("Ignoring unsolicited %s", msg_type)
                    continue
                return obj
            objects, self._recv_buffer = extract_json_objects(self._recv_buffer)
            if objects:
                self._pending_objects.extend(objects)
                continue
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for amplifier JSON")
            try:
                chunk = await asyncio.wait_for(self._reader.read(4096), timeout=remaining)
            except TimeoutError:
                raise TimeoutError("Timed out waiting for amplifier JSON") from None
            if not chunk:
                raise ConnectionError("Amplifier closed the TCP connection")
            self._log_frame("rx", chunk)
            self._recv_buffer += chunk.decode("utf-8", errors="replace")


def _status_of(response: dict[str, Any]) -> int | None:
    raw = response.get(ATTR_STATUS)
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


async def async_discover(
    host: str,
    port: int,
    username: str,
    password: str,
) -> AmpIdentity:
    """Connect, login, and return amp identity for config flow."""
    client = EpisodeClient(host, port, username, password)
    try:
        await client.async_connect()
        return await client.async_discover_identity()
    finally:
        await client.async_disconnect()


async def async_validate_login(
    host: str,
    port: int,
    username: str,
    password: str,
) -> str:
    """Connect, login, and return amp name. Used by config flow."""
    identity = await async_discover(host, port, username, password)
    return identity.name

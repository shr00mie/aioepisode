"""Asyncio WebSocket JSON client for the Episode EA-RSP web UI API.

The amplifier's web interface uses ``ws://<host>/ws`` (nginx on port 80, which
proxies to port 3000). One ``configure`` / ``get`` / ``all`` request returns the
full amplifier state, including the real turn-on volume, and a ``configure``
write returns the updated snapshot.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
import json
import logging
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from .exceptions import (
    EpisodeAuthError,
    EpisodeCommandError,
    EpisodeDefaultPasswordError,
    EpisodeError,
)
from .const import (
    ATTR_STATUS,
    ATTR_TYPE,
    ATTR_VALUE,
    AUTO_MODE_POWER_BUTTON,
    COMMAND_TIMEOUT_SECONDS,
    DEFAULT_PORT,
    FRAME_LOG_MAX,
    HEARTBEAT_INTERVAL_SECONDS,
    KNOWN_MODELS,
    MIN_COMMAND_INTERVAL_SECONDS,
    OUTPUT_GROUP_MAX,
    POWER_WAKE_SECONDS,
    POWER_WAKE_TIMEOUT_SECONDS,
    SOURCE_DISCONNECTED,
    STATUS_AUTH,
    STATUS_DEFAULT_PASSWORD,
    STATUS_LOCKED,
    STATUS_LOGIN_REQUIRED,
    STATUS_OK,
    STATUS_REPEAT,
    STATUS_SIGNED_OUT,
    STATUS_STANDBY,
    TYPE_DEVICE_REBOOT,
    TYPE_GET_AMPNAME,
    TYPE_HEARTBEAT,
    TYPE_GET_AUTOMODE,
    TYPE_GET_BRIDGEMODE,
    TYPE_GET_DELAYMS,
    TYPE_GET_DSPPRESET,
    TYPE_GET_GAINOFFSET,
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
    TYPE_GET_OUTPUTGROUP,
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
    TYPE_SET_BRIDGEMODE,
    TYPE_SET_DELAYMS,
    TYPE_SET_DSPPRESET,
    TYPE_SET_GAINOFFSET,
    TYPE_SET_HIGHPASSENABLE,
    TYPE_SET_HIGHPASSFILTER,
    TYPE_SET_HIGHPASSFREQ,
    TYPE_SET_HIGHTILTENABLE,
    TYPE_SET_HIGHTILTFREQ,
    TYPE_SET_HIGHTILTGAIN,
    TYPE_SET_INPUTVOL,
    TYPE_SET_LIMITER,
    TYPE_SET_LOWPASSENABLE,
    TYPE_SET_LOWPASSFILTER,
    TYPE_SET_LOWPASSFREQ,
    TYPE_SET_LOWTILTENABLE,
    TYPE_SET_LOWTILTFREQ,
    TYPE_SET_LOWTILTGAIN,
    TYPE_SET_MAXVOL,
    TYPE_SET_MUTEOUTPUT,
    TYPE_SET_OUTPUTGROUP,
    TYPE_SET_OUTPUTSOURCE1,
    TYPE_SET_OUTPUTSOURCE2,
    TYPE_SET_OUTPUTSOURCE2MODE,
    TYPE_SET_OUTPUTVOL,
    TYPE_SET_OUTPUTVOLSIGN,
    TYPE_SET_POWERSTATUS,
    TYPE_SET_STEREOMONO,
    TYPE_SET_TURNONVOL,
    VOL_DOWN,
    VOL_UP,
    VOLUME_MAX,
    VOLUME_MIN,
    model_for_zone_count,
)
from .models import AmpIdentity, AmpState, InputState, ZoneState

_LOGGER = logging.getLogger(__name__)

_OMIT = object()

WEBSOCKET_PORT = 80
WEBSOCKET_PATH = "/ws"

STATUS_AUDIO_SENSE_STANDBY = 702
STANDBY_STATUSES = frozenset({STATUS_STANDBY, 701, STATUS_AUDIO_SENSE_STANDBY})
RELOGIN_STATUSES = frozenset({STATUS_LOGIN_REQUIRED, STATUS_SIGNED_OUT, 408})

# Command name used by the public setter methods -> websocket configure key.
_CONFIGURE_SET_KEYS: dict[str, str] = {
    TYPE_SET_OUTPUTVOL: "output_volume",
    TYPE_SET_MUTEOUTPUT: "output_mute",
    TYPE_SET_OUTPUTSOURCE1: "output_source1",
    TYPE_SET_OUTPUTSOURCE2: "output_source2",
    TYPE_SET_OUTPUTSOURCE2MODE: "output_source2_mode",
    TYPE_SET_BRIDGEMODE: "bridge_mode",
    TYPE_SET_STEREOMONO: "stereo_or_mono",
    TYPE_SET_DSPPRESET: "dsp_preset",
    TYPE_SET_OUTPUTGROUP: "output_group",
    TYPE_SET_MAXVOL: "max_volume",
    TYPE_SET_TURNONVOL: "turnon_volume",
    TYPE_SET_INPUTVOL: "input_level_trim",
    TYPE_SET_GAINOFFSET: "gain_offset",
}

# Command name used by the public setter methods -> websocket eq_settings key.
# The index of these writes is the
# DSP preset, and each zone uses the preset selected in dsp_preset.
_EQ_SET_KEYS: dict[str, str] = {
    TYPE_SET_LOWTILTENABLE: "low_tilt_enable",
    TYPE_SET_LOWTILTFREQ: "low_tilt_freq",
    TYPE_SET_LOWTILTGAIN: "low_tilt_filter",
    TYPE_SET_HIGHTILTENABLE: "high_tilt_enable",
    TYPE_SET_HIGHTILTFREQ: "high_tilt_freq",
    TYPE_SET_HIGHTILTGAIN: "high_tilt_filter",
    TYPE_SET_LOWPASSENABLE: "low_pass_enable",
    TYPE_SET_LOWPASSFREQ: "low_pass_freq",
    TYPE_SET_LOWPASSFILTER: "low_pass_filter",
    TYPE_SET_HIGHPASSENABLE: "high_pass_enable",
    TYPE_SET_HIGHPASSFREQ: "high_pass_freq",
    TYPE_SET_HIGHPASSFILTER: "high_pass_filter",
    TYPE_SET_DELAYMS: "delay_sec",
    TYPE_SET_LIMITER: "limiter_level",
}

_ON_OFF_KEYS = frozenset(
    {
        "output_mute",
        "bridge_mode",
        "low_tilt_enable",
        "high_tilt_enable",
        "low_pass_enable",
        "high_pass_enable",
    }
)

_GET_TO_SETTING: dict[str, str] = {
    TYPE_GET_INPUTVOL: "input_level_trim",
    TYPE_GET_OUTPUTNAME: "output_name",
    TYPE_GET_OUTPUTVOL: "output_volume",
    TYPE_GET_MUTEOUTPUT: "output_mute",
    TYPE_GET_OUTPUTSOURCE1: "output_source1",
    TYPE_GET_OUTPUTSOURCE2: "output_source2",
    TYPE_GET_OUTPUTSOURCE2MODE: "output_source2_mode",
    TYPE_GET_BRIDGEMODE: "bridge_mode",
    TYPE_GET_STEREOMONO: "stereo_or_mono",
    TYPE_GET_DSPPRESET: "dsp_preset",
    TYPE_GET_OUTPUTGROUP: "output_group",
    TYPE_GET_MAXVOL: "max_volume",
    TYPE_GET_TURNONVOL: "turnon_volume",
    TYPE_GET_GAINOFFSET: "gain_offset",
}


def parse_bool01(raw: str | None) -> bool:
    """Interpret enabled values as true.

    The websocket mute array uses ``on`` for muted and ``off`` or ``1`` for
    unmuted. Numeric ``1`` is also treated as enabled.
    """
    if raw is None:
        return False
    return str(raw).strip().lower() in ("1", "on", "true")


def parse_ws_switch(raw: Any) -> bool:
    """Interpret websocket ``on``/``off`` switches; numeric ``1`` means off here."""
    if raw is None:
        return False
    return str(raw).strip().lower() in ("on", "true")


def parse_stereo_mono(raw: str | None) -> str:
    """Normalize stereo/mono to ``"0"`` stereo and ``"1"`` mono."""
    if raw is None:
        return "0"
    if str(raw).strip().lower() in ("1", "mono", "off"):
        return "1"
    return "0"


def volume_to_ha(raw: int | str) -> float:
    """Convert an amplifier volume from 0–100 to a Home Assistant level from 0–1."""
    value = int(raw)
    value = max(VOLUME_MIN, min(VOLUME_MAX, value))
    return value / float(VOLUME_MAX)


def volume_from_ha(level: float) -> int:
    """Convert a Home Assistant volume level from 0–1 to an amplifier volume from 0–100."""
    return max(VOLUME_MIN, min(VOLUME_MAX, int(round(level * VOLUME_MAX))))


def _as_int(raw: Any, default: int) -> int:
    try:
        return int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default


def _as_float(raw: Any, default: float) -> float:
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return default


def _list_at(values: Any, index: int, default: Any = None) -> Any:
    if isinstance(values, list) and 0 <= index < len(values):
        return values[index]
    return default


def _status_of(response: dict[str, Any]) -> int | None:
    raw = response.get(ATTR_STATUS)
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _redact_payload(payload: Any) -> Any:
    if isinstance(payload, dict):
        redacted: dict[str, Any] = {}
        for key, value in payload.items():
            if key.lower() in {
                "password",
                "username",
                "serialnumber",
                "serial_number",
                "macaddress",
                "mac_address",
            }:
                redacted[key] = "***"
            else:
                redacted[key] = _redact_payload(value)
        return redacted
    if isinstance(payload, list):
        return [_redact_payload(item) for item in payload]
    return payload


class UnsentConnectionError(ConnectionError):
    """The websocket was already closed, so the request was not sent."""


class EpisodeClient:
    """Persistent WebSocket client with a one-in-flight command queue."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        *,
        command_timeout: float = COMMAND_TIMEOUT_SECONDS,
        min_command_interval: float = MIN_COMMAND_INTERVAL_SECONDS,
        heartbeat_interval: float = HEARTBEAT_INTERVAL_SECONDS,
    ) -> None:
        """Initialize the client.

        ``port`` is the stored configuration port. A value of 8080 connects to
        the web interface websocket on port 80.
        """
        self.host = host
        # Existing config entries store port 8080. The web UI websocket is
        # served by nginx on port 80. Any other port is used as given, which
        # lets tests and direct port 3000 connections work.
        self.port = port
        self.username = username
        self.password = password
        self.command_timeout = command_timeout
        self.min_command_interval = min_command_interval
        self.heartbeat_interval = heartbeat_interval
        self.last_status: int | None = None
        self.last_type: str | None = None
        self.last_payloads: dict[str, Any] = {}
        self.frame_log: deque[dict[str, str]] = deque(maxlen=FRAME_LOG_MAX)
        self._ws: ClientConnection | None = None
        self._lock = asyncio.Lock()
        self._next_send_at = 0.0
        self._configure: dict[str, Any] | None = None
        self._power_status: int | None = None
        self._eq_presets: dict[int, dict[str, Any]] = {}
        self._preset_names: list[str] = []
        self._heartbeat_task: asyncio.Task[None] | None = None
        self._request_sent = False

    @property
    def websocket_port(self) -> int:
        """Return the port used for the websocket connection."""
        return WEBSOCKET_PORT if self.port == DEFAULT_PORT else self.port

    @property
    def websocket_url(self) -> str:
        """Return the websocket URL, including the mapped port."""
        return f"ws://{self.host}:{self.websocket_port}{WEBSOCKET_PATH}"

    @property
    def connected(self) -> bool:
        """Return whether the websocket is open."""
        return self._ws is not None

    async def async_connect(self) -> None:
        """Open the websocket and log in."""
        await self._async_open()
        try:
            await self.async_login()
        except Exception:
            await self.async_disconnect()
            raise
        self._start_heartbeat()

    async def _async_open(self) -> None:
        try:
            # Protocol-level pings make this amplifier close the connection
            # about 20 seconds after it opens. Keepalive uses the web UI's
            # application heartbeat instead.
            self._ws = await asyncio.wait_for(
                connect(
                    self.websocket_url,
                    open_timeout=self.command_timeout,
                    ping_interval=None,
                    max_size=2**20,
                ),
                timeout=self.command_timeout,
            )
        except (OSError, TimeoutError, WebSocketException) as err:
            self._ws = None
            raise ConnectionError(
                f"Unable to open websocket {self.websocket_url}: {err}"
            ) from err
        self._next_send_at = 0.0

    async def async_disconnect(self) -> None:
        """Close the socket. Logout is never sent because login is shared."""
        await self._stop_heartbeat()
        ws = self._ws
        self._ws = None
        self._next_send_at = 0.0
        self.frame_log.clear()
        if ws is None:
            return
        try:
            await ws.close()
        except (OSError, WebSocketException):
            pass

    async def async_login(self) -> dict[str, Any]:
        """Log in with the configured credentials.

        Status 403 means the default password must be changed in the web UI.
        Status 300 means this login repeated an existing login and is accepted.
        """
        payload = {
            ATTR_TYPE: TYPE_LOGIN,
            "username": self.username,
            "password": self.password,
        }
        response = await self._async_exchange(payload, expect_type=TYPE_LOGIN)
        status = _status_of(response)
        if status == STATUS_DEFAULT_PASSWORD:
            raise EpisodeDefaultPasswordError(
                "Default password must be changed in the amplifier web UI"
            )
        if status in (STATUS_AUTH, STATUS_LOCKED) or (
            status is not None and status not in (STATUS_OK, STATUS_REPEAT)
        ):
            raise EpisodeAuthError(f"Authentication failed ({status})")
        return response

    async def async_request(
        self,
        msg_type: str,
        *,
        value: Any = _OMIT,
        expect_reply: bool = True,
    ) -> dict[str, Any] | None:
        """Dispatch a command name to the matching websocket request."""
        async with self._lock:
            for attempt in range(2):
                self._request_sent = False
                try:
                    await self._async_ensure_connected()
                    self._request_sent = False
                    if msg_type.startswith("get_"):
                        return await self._async_read_named_value(msg_type)
                    if msg_type == TYPE_SET_POWERSTATUS:
                        on = str(value) == "1"
                        await self._async_set_power(on)
                        return {"type": msg_type, "status": STATUS_OK}
                    if msg_type == TYPE_DEVICE_REBOOT:
                        await self._async_send({"type": TYPE_DEVICE_REBOOT})
                        return None if not expect_reply else {"type": msg_type}
                    if msg_type in _CONFIGURE_SET_KEYS or msg_type in _EQ_SET_KEYS:
                        await self._async_apply_indexed_set(msg_type, value)
                        return {"type": msg_type, "status": STATUS_OK}
                    if msg_type == TYPE_SET_OUTPUTVOLSIGN:
                        await self._async_volume_sign(value)
                        return {"type": msg_type, "status": STATUS_OK}
                    raise EpisodeCommandError(f"Unsupported command {msg_type}")
                except asyncio.CancelledError:
                    await self.async_disconnect()
                    raise
                except (TimeoutError, ConnectionError, OSError, ConnectionClosed) as err:
                    await self.async_disconnect()
                    # Reads can be repeated. A write is repeated only when the
                    # connection was already closed and nothing was sent.
                    retry = msg_type.startswith("get_") or (
                        isinstance(err, UnsentConnectionError) and not self._request_sent
                    )
                    if attempt == 0 and retry and not isinstance(err, TimeoutError):
                        _LOGGER.debug("Reconnecting after closed websocket: %s", err)
                        continue
                    if isinstance(err, ConnectionClosed):
                        raise ConnectionError("Amplifier closed the websocket") from err
                    raise
            return None

    async def async_get(self, msg_type: str) -> dict[str, Any]:
        """Read a named value from the websocket configure snapshot."""
        response = await self.async_request(msg_type)
        if response is None:
            raise EpisodeCommandError(f"No response for {msg_type}")
        return response

    async def async_set_indexed(self, msg_type: str, index: int, value: str) -> dict[str, Any]:
        """Write one indexed value through the websocket API."""
        response = await self.async_request(
            msg_type,
            value=[{"index": index, "value": str(value)}],
        )
        if response is None:
            raise EpisodeCommandError(f"No response for {msg_type}")
        return response

    async def async_get_ampname(self) -> str:
        """Return the amplifier name."""
        response = await self.async_get(TYPE_GET_AMPNAME)
        value = response.get(ATTR_VALUE, "")
        return value if isinstance(value, str) else str(value)

    async def async_get_powerstatus(self) -> bool:
        """Return whether the amplifier is powered on."""
        response = await self.async_get(TYPE_GET_POWERSTATUS)
        return str(response.get(ATTR_VALUE, "0")) == "1"

    async def async_get_automode(self) -> int:
        """Return Power Mode: 0=Power Button, 1=Voltage Trigger, 2=Audio Sense."""
        response = await self.async_get(TYPE_GET_AUTOMODE)
        return _as_int(response.get(ATTR_VALUE), AUTO_MODE_POWER_BUTTON)

    async def async_set_powerstatus(self, on: bool) -> None:
        """Turn the amplifier on or put it in standby."""
        async with self._lock:
            for attempt in range(2):
                self._request_sent = False
                try:
                    await self._async_ensure_connected()
                    self._request_sent = False
                    await self._async_set_power(on)
                    return
                except asyncio.CancelledError:
                    await self.async_disconnect()
                    raise
                except (TimeoutError, ConnectionError, OSError, ConnectionClosed) as err:
                    await self.async_disconnect()
                    if (
                        attempt == 0
                        and isinstance(err, UnsentConnectionError)
                        and not self._request_sent
                    ):
                        continue
                    if isinstance(err, ConnectionClosed):
                        raise ConnectionError("Amplifier closed the websocket") from err
                    raise

    async def async_set_output_volume(self, index: int, volume: int) -> None:
        """Set the absolute volume of one output."""
        await self.async_set_indexed(TYPE_SET_OUTPUTVOL, index, str(volume))

    async def async_volume_step(self, index: int, up: bool) -> None:
        """Change one output volume by one step from its current value."""
        await self.async_request(
            TYPE_SET_OUTPUTVOLSIGN,
            value=[{"index": index, "value": VOL_UP if up else VOL_DOWN}],
        )

    async def async_set_mute(self, index: int, muted: bool) -> None:
        """Mute or unmute one output."""
        await self.async_set_indexed(TYPE_SET_MUTEOUTPUT, index, "1" if muted else "0")

    async def async_set_source(self, index: int, source: int) -> None:
        """Select the primary input for one output."""
        await self.async_set_indexed(TYPE_SET_OUTPUTSOURCE1, index, str(source))

    async def async_disconnect_source(self, index: int) -> None:
        """Disconnect the primary input of one output."""
        await self.async_set_source(index, SOURCE_DISCONNECTED)

    async def async_set_output_group(self, index: int, group: int) -> None:
        """Assign one output to an output group."""
        await self.async_set_indexed(TYPE_SET_OUTPUTGROUP, index, str(group))

    async def async_reboot(self) -> None:
        """Ask the amplifier to reboot."""
        await self.async_request(TYPE_DEVICE_REBOOT, expect_reply=False)

    async def async_poll(
        self,
        *,
        include_dsp: bool = False,
        zone_count: int | None = None,
        input_count: int | None = None,
        model: str | None = None,
    ) -> AmpState:
        """Read one configure snapshot into an AmpState."""
        async with self._lock:
            for attempt in range(2):
                try:
                    await self._async_ensure_connected()
                    snapshot = await self._async_get_configure()
                    state = self._state_from_configure(
                        snapshot,
                        zone_count=zone_count,
                        input_count=input_count,
                        model=model,
                    )
                    if include_dsp:
                        await self._async_apply_dsp(state)
                    return state
                except asyncio.CancelledError:
                    await self.async_disconnect()
                    raise
                except (TimeoutError, ConnectionError, OSError, ConnectionClosed) as err:
                    await self.async_disconnect()
                    if attempt == 0 and not isinstance(err, TimeoutError):
                        _LOGGER.debug("Retrying amplifier read after connection failure: %s", err)
                        continue
                    if isinstance(err, ConnectionClosed):
                        raise ConnectionError("Amplifier closed the websocket") from err
                    raise
        raise ConnectionError("Amplifier read failed")

    async def async_discover_identity(self) -> AmpIdentity:
        """Read amp name, model, and topology from one configure snapshot."""
        state = await self.async_poll()
        deviceinfo = self._section("deviceinfo")
        reported = str(deviceinfo.get("devicemodel", "")).strip()
        detected = reported if reported in KNOWN_MODELS else model_for_zone_count(len(state.zones))
        return AmpIdentity(
            name=state.name or "Episode Amp",
            detected_model=detected,
            zone_count=len(state.zones),
            input_count=len(state.inputs),
        )

    async def async_set_dsp_field(self, msg_type: str, index: int, value: str) -> None:
        """Set a zone or DSP field through the websocket API."""
        await self.async_set_indexed(msg_type, index, value)

    async def async_set_input_trim(self, index: int, value: int) -> None:
        """Set the input level trim for one input."""
        await self.async_set_indexed(TYPE_SET_INPUTVOL, index, str(value))

    async def _async_ensure_connected(self) -> None:
        if self._ws is None or self._socket_closed():
            if self._ws is not None:
                await self.async_disconnect()
            await self._async_open()
            try:
                await self.async_login()
            except Exception:
                await self.async_disconnect()
                raise
            self._start_heartbeat()

    def _socket_closed(self) -> bool:
        ws = self._ws
        if ws is None:
            return True
        state = getattr(ws, "state", None)
        return state is not None and getattr(state, "name", "") in {"CLOSING", "CLOSED"}

    def _start_heartbeat(self) -> None:
        if self.heartbeat_interval <= 0 or self._ws is None:
            return
        if self._heartbeat_task is not None and not self._heartbeat_task.done():
            return
        self._heartbeat_task = asyncio.create_task(
            self._async_heartbeat_loop(),
            name="aioepisode-heartbeat",
        )

    async def _stop_heartbeat(self) -> None:
        task = self._heartbeat_task
        self._heartbeat_task = None
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def _async_heartbeat_loop(self) -> None:
        """Send the web UI heartbeat and read messages that arrive between requests."""
        while self._ws is not None:
            await asyncio.sleep(self.heartbeat_interval)
            if self._ws is None:
                return
            async with self._lock:
                if self._ws is None:
                    return
                try:
                    await self._async_drain_incoming()
                    await self._async_exchange(
                        {ATTR_TYPE: TYPE_HEARTBEAT},
                        expect_type=TYPE_HEARTBEAT,
                        allow_missing=True,
                    )
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, ConnectionError, OSError, ConnectionClosed, EpisodeError) as err:
                    _LOGGER.debug("Episode heartbeat failed: %s", err)
                    ws = self._ws
                    self._ws = None
                    if ws is not None:
                        try:
                            await ws.close()
                        except (OSError, WebSocketException):
                            pass
                    return

    async def _async_drain_incoming(self) -> None:
        """Read queued messages and answer a heartbeat sent by the amplifier."""
        ws = self._ws
        if ws is None:
            return
        while True:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=0.01)
            except TimeoutError:
                return
            except ConnectionClosed as err:
                raise ConnectionError("Amplifier closed the websocket") from err
            text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
            self._log_frame("rx", text, None)
            try:
                message = json.loads(text)
            except json.JSONDecodeError:
                continue
            if (
                isinstance(message, dict)
                and str(message.get(ATTR_TYPE, "")).replace(" ", "") == TYPE_HEARTBEAT
                and ATTR_STATUS not in message
            ):
                await self._async_send({ATTR_TYPE: TYPE_HEARTBEAT, ATTR_STATUS: STATUS_OK})

    def _section(self, name: str) -> dict[str, Any]:
        if not isinstance(self._configure, dict):
            return {}
        configures = self._configure.get("configures")
        if not isinstance(configures, dict):
            return {}
        section = configures.get(name)
        return section if isinstance(section, dict) else {}

    async def _async_get_configure(self) -> dict[str, Any]:
        payload = {"type": "configure", "direction": "get", "section": "all"}
        response = await self._async_exchange(
            payload,
            expect_type="configure",
            accept=lambda item: isinstance(item.get("configures"), dict),
        )
        status = _status_of(response)
        if status in RELOGIN_STATUSES:
            await self.async_login()
            response = await self._async_exchange(
                payload,
                expect_type="configure",
                accept=lambda item: isinstance(item.get("configures"), dict),
            )
            status = _status_of(response)
        self._check_status(status, response)
        if not isinstance(response.get("configures"), dict):
            raise EpisodeCommandError("Configure response did not include amplifier state")
        self._configure = response
        if status is not None and status not in RELOGIN_STATUSES:
            self._power_status = status
        return response

    async def _async_put_configure(self, key: str, index: int | None, value: str) -> dict[str, Any]:
        item: Any
        if index is None:
            item = value
        else:
            item = {"index": str(index), "value": value}
        payload = {
            "type": "configure",
            "direction": "put",
            "section": "all",
            "changed_item": [key],
            "items": {key: item},
        }
        response = await self._async_exchange(
            payload,
            expect_type="configure",
            accept=lambda item: isinstance(item.get("configures"), dict),
        )
        status = _status_of(response)
        if status in RELOGIN_STATUSES:
            await self.async_login()
            response = await self._async_exchange(
                payload,
                expect_type="configure",
                accept=lambda item: isinstance(item.get("configures"), dict),
            )
            status = _status_of(response)
        self._check_status(status, response)
        if not isinstance(response.get("configures"), dict):
            raise EpisodeCommandError(
                f"Amplifier rejected configure change for {key}",
                status=status,
            )
        self._configure = response
        if status is not None and status not in RELOGIN_STATUSES:
            self._power_status = status
        return response

    async def _async_put_eq(self, key: str, preset: int, value: str) -> None:
        payload = {
            "type": "eq_settings",
            "direction": "put",
            "section": "all",
            "changed_item": [key],
            "items": {key: {"index": str(preset), "value": value}},
        }
        response = await self._async_exchange(payload, expect_type="eq_settings")
        status = _status_of(response)
        if status in RELOGIN_STATUSES:
            await self.async_login()
            response = await self._async_exchange(payload, expect_type="eq_settings")
            status = _status_of(response)
        if not response:
            raise EpisodeCommandError(f"Amplifier rejected EQ change for {key}")
        self._check_status(status, response)
        self._eq_presets.pop(preset, None)

    async def _async_set_power(self, on: bool) -> None:
        payload = {"type": "power_status", "status": "poweron" if on else "poweroff"}
        previous_timeout = self.command_timeout
        if on:
            self.command_timeout = max(previous_timeout, POWER_WAKE_TIMEOUT_SECONDS)
        try:
            response = await self._async_exchange(
                payload,
                expect_type="power_status",
                allow_missing=True,
            )
        finally:
            self.command_timeout = previous_timeout
        if response:
            raw = str(response.get("status", "")).lower()
            if raw == "poweron":
                self._power_status = STATUS_OK
            elif raw == "poweroff":
                self._power_status = STATUS_STANDBY
            else:
                code = _status_of(response)
                if code is not None:
                    self._check_status(code, response)
        if on:
            await asyncio.sleep(POWER_WAKE_SECONDS)

    async def _async_apply_indexed_set(self, msg_type: str, value: Any) -> None:
        if not isinstance(value, list):
            raise EpisodeCommandError(f"{msg_type} requires an indexed value")
        for item in value:
            if not isinstance(item, dict) or "index" not in item:
                continue
            index = int(item["index"])
            raw = str(item.get("value", ""))
            if msg_type in _CONFIGURE_SET_KEYS:
                key = _CONFIGURE_SET_KEYS[msg_type]
                await self._async_put_configure(key, index, self._encode_value(key, raw))
            else:
                key = _EQ_SET_KEYS[msg_type]
                preset = await self._async_preset_for_zone(index)
                await self._async_put_eq(key, preset, self._encode_value(key, raw))

    async def _async_volume_sign(self, value: Any) -> None:
        if not isinstance(value, list):
            raise EpisodeCommandError("Volume step requires an indexed value")
        # Read the current volume so a change made by another client is included.
        await self._async_get_configure()
        volumes = self._section("amp_setttings").get("output_volume")
        for item in value:
            if not isinstance(item, dict) or "index" not in item:
                continue
            index = int(item["index"])
            current = _as_int(_list_at(volumes, index, 0), 0)
            direction = str(item.get("value", ""))
            if direction == VOL_UP:
                current = min(VOLUME_MAX, current + 1)
            elif direction == VOL_DOWN:
                current = max(VOLUME_MIN, current - 1)
            response = await self._async_put_configure("output_volume", index, str(current))
            volumes = (
                response.get("configures", {})
                .get("amp_setttings", {})
                .get("output_volume", volumes)
            )

    async def _async_preset_for_zone(self, zone_index: int) -> int:
        if self._configure is None:
            await self._async_get_configure()
        presets = self._section("amp_setttings").get("dsp_preset")
        return _as_int(_list_at(presets, zone_index, zone_index), zone_index)

    @staticmethod
    def _encode_value(key: str, raw: str) -> str:
        if key in _ON_OFF_KEYS:
            return "on" if parse_bool01(raw) or raw.strip().lower() == "on" else "off"
        if key == "stereo_or_mono":
            return "mono" if parse_stereo_mono(raw) == "1" else "stereo"
        return raw

    async def _async_read_named_value(self, msg_type: str) -> dict[str, Any]:
        snapshot = await self._async_get_configure()
        status = _status_of(snapshot)
        deviceinfo = self._section("deviceinfo")
        settings = self._section("amp_setttings")
        if msg_type == TYPE_GET_AMPNAME:
            value: Any = deviceinfo.get("devicename", "")
        elif msg_type == TYPE_GET_POWERSTATUS:
            value = "0" if status in STANDBY_STATUSES else "1"
        elif msg_type == TYPE_GET_AUTOMODE:
            value = str(deviceinfo.get("autoonmethod", AUTO_MODE_POWER_BUTTON))
        elif msg_type == TYPE_GET_IP:
            value = self._section("networkinfo")
        elif msg_type == TYPE_GET_INPUTNAME:
            names = settings.get("input_name", [])
            value = [
                {"index": i, "name": str(name)}
                for i, name in enumerate(names if isinstance(names, list) else [])
            ]
        elif msg_type == TYPE_GET_TEMPERATURE:
            value = snapshot.get("temperature")
            if value is None:
                return {"type": msg_type, "status": STATUS_STANDBY, "value": None}
        elif msg_type in _GET_TO_SETTING:
            values = settings.get(_GET_TO_SETTING[msg_type], [])
            value = [
                {"index": i, "value": self._named_value(msg_type, item)}
                for i, item in enumerate(values if isinstance(values, list) else [])
            ]
        else:
            state = self._state_from_configure(snapshot)
            await self._async_apply_dsp(state)
            attr = {
                TYPE_GET_LOWTILTENABLE: "low_tilt_enable",
                TYPE_GET_LOWTILTFREQ: "low_tilt_freq",
                TYPE_GET_LOWTILTGAIN: "low_tilt_gain",
                TYPE_GET_HIGHTILTENABLE: "high_tilt_enable",
                TYPE_GET_HIGHTILTFREQ: "high_tilt_freq",
                TYPE_GET_HIGHTILTGAIN: "high_tilt_gain",
                TYPE_GET_LOWPASSENABLE: "lowpass_enable",
                TYPE_GET_LOWPASSFREQ: "lowpass_freq",
                TYPE_GET_LOWPASSFILTER: "lowpass_filter",
                TYPE_GET_HIGHPASSENABLE: "highpass_enable",
                TYPE_GET_HIGHPASSFREQ: "highpass_freq",
                TYPE_GET_HIGHPASSFILTER: "highpass_filter",
                TYPE_GET_DELAYMS: "delay_ms",
                TYPE_GET_LIMITER: "limiter",
            }.get(msg_type)
            if attr is None:
                raise EpisodeCommandError(f"Unsupported read {msg_type}")
            value = []
            for zone in state.zones:
                raw = getattr(zone, attr)
                if isinstance(raw, bool):
                    raw = "1" if raw else "0"
                value.append({"index": zone.index, "value": str(raw)})
        return {
            "type": msg_type,
            "status": status if status is not None else STATUS_OK,
            "value": value,
        }

    @staticmethod
    def _named_value(msg_type: str, item: Any) -> str:
        if msg_type == TYPE_GET_MUTEOUTPUT:
            return "1" if parse_ws_switch(item) else "0"
        if msg_type == TYPE_GET_BRIDGEMODE:
            return "1" if parse_ws_switch(item) else "0"
        if msg_type == TYPE_GET_STEREOMONO:
            return parse_stereo_mono(str(item))
        return "" if item is None else str(item)

    def _state_from_configure(
        self,
        snapshot: dict[str, Any],
        *,
        zone_count: int | None = None,
        input_count: int | None = None,
        model: str | None = None,
    ) -> AmpState:
        deviceinfo = self._section("deviceinfo")
        settings = self._section("amp_setttings")
        status = _status_of(snapshot)
        standby = status in STANDBY_STATUSES

        input_names = settings.get("input_name", [])
        if not isinstance(input_names, list):
            input_names = []
        output_names = settings.get("output_name", [])
        if not isinstance(output_names, list):
            output_names = []
        trims = settings.get("input_level_trim", [])

        if input_count is None:
            input_indexes = list(range(len(input_names)))
        else:
            input_indexes = list(range(input_count))
        if zone_count is None:
            zone_indexes = list(range(len(output_names)))
        else:
            zone_indexes = list(range(zone_count))

        inputs = [
            InputState(
                index=i,
                name=str(_list_at(input_names, i, f"Input {i + 1}")),
                trim=_as_int(_list_at(trims, i, 0), 0),
            )
            for i in input_indexes
        ]

        zones: list[ZoneState] = []
        for i in zone_indexes:
            source = _as_int(_list_at(settings.get("output_source1"), i, SOURCE_DISCONNECTED), SOURCE_DISCONNECTED)
            zone = ZoneState(
                index=i,
                name=str(_list_at(output_names, i, f"Zone {i + 1}")),
                volume=_as_int(_list_at(settings.get("output_volume"), i, 20), 20),
                muted=parse_ws_switch(_list_at(settings.get("output_mute"), i, "off")),
                source=source,
                last_source=source if source >= 0 else 0,
                stereo_mono=parse_stereo_mono(str(_list_at(settings.get("stereo_or_mono"), i, "stereo"))),
                bridged=parse_ws_switch(_list_at(settings.get("bridge_mode"), i, "off")),
                max_vol=_as_int(_list_at(settings.get("max_volume"), i, 100), 100),
                turn_on_vol=_as_int(_list_at(settings.get("turnon_volume"), i, 20), 20),
                dsp_preset=_as_int(_list_at(settings.get("dsp_preset"), i, 0), 0),
                output_group=max(
                    0,
                    min(
                        OUTPUT_GROUP_MAX,
                        _as_int(_list_at(settings.get("output_group"), i, 0), 0),
                    ),
                ),
                source2=_as_int(_list_at(settings.get("output_source2"), i, -1), -1),
                source2_mode=str(_list_at(settings.get("output_source2_mode"), i, "0")),
                gain_offset=_as_int(_list_at(settings.get("gain_offset"), i, 0), 0),
            )
            zones.append(zone)

        reported = str(deviceinfo.get("devicemodel", "")).strip()
        detected = reported if reported in KNOWN_MODELS else model_for_zone_count(len(zones))
        preset_names = settings.get("dsp_preset_item", [])
        self._preset_names = [str(name) for name in preset_names] if isinstance(preset_names, list) else []

        network = self._section("networkinfo")
        temperature = snapshot.get("temperature")
        return AmpState(
            name=str(deviceinfo.get("devicename") or "Episode Amp"),
            model=model or detected,
            power_on=not standby,
            standby=standby,
            auto_mode=_as_int(deviceinfo.get("autoonmethod"), AUTO_MODE_POWER_BUTTON),
            last_status=status,
            last_type=str(snapshot.get("type", "configure")),
            temperature=None if temperature is None else str(temperature),
            ip={str(k): str(v) for k, v in network.items()},
            inputs=inputs,
            zones=zones,
        )

    async def _async_apply_dsp(self, state: AmpState) -> None:
        # Read presets again on each poll so edits made in the web UI appear.
        self._eq_presets.clear()
        for zone in state.zones:
            preset = zone.dsp_preset
            params = self._eq_presets.get(preset)
            if params is None:
                params = await self._async_read_preset(preset)
                # Remember a missing preset too, so each zone using it does not
                # repeat the same request during one poll.
                self._eq_presets[preset] = params if params is not None else {}
            if not params:
                continue
            tilt = params.get("tilt")
            crossover = params.get("crossover")
            delay = params.get("delay")
            low_tilt = _list_at(tilt, 0, {})
            high_tilt = _list_at(tilt, 1, {})
            low_pass = _list_at(crossover, 0, {})
            high_pass = _list_at(crossover, 1, {})
            if isinstance(low_tilt, dict):
                zone.low_tilt_enable = parse_ws_switch(low_tilt.get("low_tilt_enable"))
                zone.low_tilt_freq = _as_int(low_tilt.get("low_tilt_freq"), zone.low_tilt_freq)
                zone.low_tilt_gain = _as_int(low_tilt.get("low_tilt_filter"), zone.low_tilt_gain)
            if isinstance(high_tilt, dict):
                zone.high_tilt_enable = parse_ws_switch(high_tilt.get("high_tilt_enable"))
                zone.high_tilt_freq = _as_int(high_tilt.get("high_tilt_freq"), zone.high_tilt_freq)
                zone.high_tilt_gain = _as_int(high_tilt.get("high_tilt_filter"), zone.high_tilt_gain)
            if isinstance(low_pass, dict):
                zone.lowpass_enable = parse_ws_switch(low_pass.get("low_pass_enable"))
                zone.lowpass_freq = _as_int(low_pass.get("low_pass_freq"), zone.lowpass_freq)
                zone.lowpass_filter = str(low_pass.get("low_pass_filter", zone.lowpass_filter))
            if isinstance(high_pass, dict):
                zone.highpass_enable = parse_ws_switch(high_pass.get("high_pass_enable"))
                zone.highpass_freq = _as_int(high_pass.get("high_pass_freq"), zone.highpass_freq)
                zone.highpass_filter = str(high_pass.get("high_pass_filter", zone.highpass_filter))
            if isinstance(delay, dict):
                zone.delay_ms = _as_float(delay.get("delay_sec"), zone.delay_ms)
            if "limiter_level" in params:
                zone.limiter = str(params["limiter_level"])

    async def _async_read_preset(self, preset: int) -> dict[str, Any] | None:
        payload = {
            "type": "eq_settings",
            "direction": "get",
            "section": "dsp_preset",
            "dspItem": str(preset),
        }
        response = await self._async_exchange(payload, expect_type="eq_settings")
        settings = response.get("dsp_settings")
        if not isinstance(settings, dict):
            return None
        info = settings.get("dsp_preset_info")
        if not isinstance(info, dict) or not info:
            return None
        expected_name = (
            self._preset_names[preset].strip().upper()
            if 0 <= preset < len(self._preset_names)
            else None
        )
        if expected_name is not None:
            for name, params in info.items():
                if str(name).strip().upper() == expected_name and isinstance(params, dict):
                    return params
            # The amplifier returned a different preset than the one requested.
            _LOGGER.debug(
                "EQ preset %s (%s) was not present in response %s",
                preset,
                expected_name,
                list(info),
            )
            return None
        params = next(iter(info.values()))
        return params if isinstance(params, dict) else None

    def _check_status(self, status: int | None, response: dict[str, Any]) -> None:
        if status is None or status in (STATUS_OK, STATUS_REPEAT) or status in STANDBY_STATUSES:
            return
        if status in (STATUS_AUTH, STATUS_LOCKED) or status in RELOGIN_STATUSES:
            raise EpisodeAuthError(f"Authentication failed ({status})")
        if status == STATUS_DEFAULT_PASSWORD:
            raise EpisodeDefaultPasswordError(
                "Default password must be changed in the amplifier web UI"
            )
        raise EpisodeCommandError(
            f"Command failed: type={response.get(ATTR_TYPE)} status={status}",
            status=status,
        )

    def _record(self, response: dict[str, Any]) -> None:
        self.last_type = str(response.get(ATTR_TYPE, "")).replace(" ", "")
        status = _status_of(response)
        if status is not None:
            self.last_status = status
        self.last_payloads[self.last_type or "response"] = _redact_payload(response)

    async def _async_exchange(
        self,
        payload: dict[str, Any],
        *,
        expect_type: str,
        accept: Callable[[dict[str, Any]], bool] | None = None,
        allow_missing: bool = False,
    ) -> dict[str, Any]:
        await self._async_send(payload)
        deadline = asyncio.get_running_loop().time() + self.command_timeout
        skipped = 0
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                if allow_missing:
                    return {}
                raise TimeoutError(f"Timed out waiting for amplifier {expect_type} response")
            if self._ws is None:
                raise ConnectionError("Not connected")
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=remaining)
            except TimeoutError:
                if allow_missing:
                    return {}
                raise TimeoutError(
                    f"Timed out waiting for amplifier {expect_type} response"
                ) from None
            except ConnectionClosed as err:
                raise ConnectionError("Amplifier closed the websocket") from err
            if isinstance(raw, bytes):
                text = raw.decode("utf-8", errors="replace")
            else:
                text = raw
            self._log_frame("rx", text, None)
            try:
                response = json.loads(text)
            except json.JSONDecodeError:
                continue
            if not isinstance(response, dict):
                continue
            if not response:
                self._record({"type": expect_type})
                return {}
            got = str(response.get(ATTR_TYPE, "")).replace(" ", "")
            if got == TYPE_HEARTBEAT and expect_type != TYPE_HEARTBEAT:
                if ATTR_STATUS not in response:
                    await self._async_send(
                        {ATTR_TYPE: TYPE_HEARTBEAT, ATTR_STATUS: STATUS_OK}
                    )
                continue
            if got != expect_type:
                skipped += 1
                _LOGGER.debug("Skipping websocket message type %s (wanted %s)", got, expect_type)
                if skipped > 10:
                    raise EpisodeCommandError(
                        f"Did not receive matching reply for {expect_type}"
                    )
                continue
            if accept is not None and not accept(response):
                status = _status_of(response)
                if status in RELOGIN_STATUSES or (
                    status is not None
                    and status not in (STATUS_OK, STATUS_REPEAT)
                    and status not in STANDBY_STATUSES
                ):
                    self._record(response)
                    return response
                continue
            self._schedule_next_send()
            self._record(response)
            return response

    def _schedule_next_send(self) -> None:
        if self.min_command_interval > 0:
            self._next_send_at = (
                asyncio.get_running_loop().time() + self.min_command_interval
            )

    async def _async_send(self, payload: dict[str, Any]) -> None:
        if self._ws is None or self._socket_closed():
            raise UnsentConnectionError("Amplifier closed the websocket")
        if self.min_command_interval > 0:
            delay = self._next_send_at - asyncio.get_running_loop().time()
            if delay > 0:
                await asyncio.sleep(delay)
        if self._ws is None or self._socket_closed():
            raise UnsentConnectionError("Amplifier closed the websocket")
        data = json.dumps(payload, separators=(",", ":"))
        _LOGGER.debug("Episode TX %s", payload.get(ATTR_TYPE))
        self._log_frame("tx", data, payload)
        try:
            await self._ws.send(data)
        except ConnectionClosed as err:
            # The frame may have reached the amplifier before the close.
            raise ConnectionError("Amplifier closed the websocket") from err
        self._request_sent = True
        self._schedule_next_send()

    def _log_frame(self, direction: str, text: str, payload: dict[str, Any] | None) -> None:
        if payload is not None:
            safe = _redact_payload(payload)
            text = json.dumps(safe, separators=(",", ":"))
            msg_type = str(payload.get(ATTR_TYPE, ""))
        else:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                text = json.dumps(_redact_payload(parsed), separators=(",", ":"))
                msg_type = str(parsed.get(ATTR_TYPE, ""))
            else:
                msg_type = ""
            if self.password:
                text = text.replace(self.password, "***")
        encoded = text.encode("utf-8", errors="replace")
        self.frame_log.append(
            {
                "dir": direction,
                "hex": encoded.hex(),
                "utf8": text,
                "type": msg_type,
            }
        )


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

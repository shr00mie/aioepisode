"""In-process fake EA-RSP websocket server for off-LAN tests."""

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any

from websockets.asyncio.server import ServerConnection, serve

from aioepisode.const import (
    AUTO_MODE_POWER_BUTTON,
    STATUS_DEFAULT_PASSWORD,
    STATUS_LOGIN_REQUIRED,
    STATUS_OK,
    STATUS_REPEAT,
    STATUS_STANDBY,
    ZONE_COUNT,
)


def _repeat(value: str, count: int) -> list[str]:
    return [value] * count


def _preset() -> dict[str, Any]:
    return {
        "parametric_eq": [],
        "tilt": [
            {"low_tilt_enable": "off", "low_tilt_freq": "100", "low_tilt_filter": "0"},
            {"high_tilt_enable": "off", "high_tilt_freq": "10000", "high_tilt_filter": "0"},
        ],
        "crossover": [
            {"low_pass_enable": "off", "low_pass_freq": "20000", "low_pass_filter": "12"},
            {"high_pass_enable": "off", "high_pass_freq": "20", "high_pass_filter": "12"},
        ],
        "delay": {"delay_sec": "0", "delay_feet": "0", "delay_meters": "0"},
        "limiter_level": "0",
    }


class FakeEpisodeAmp:
    """WebSocket amplifier simulator shaped like the web UI API."""

    def __init__(
        self,
        *,
        username: str = "episode",
        password: str = "episode",
        require_login: bool = True,
        default_password_mode: bool = False,
        zone_count: int = ZONE_COUNT,
        input_count: int | None = None,
    ) -> None:
        self.username = username
        self.password = password
        self.require_login = require_login
        self.default_password_mode = default_password_mode
        self.zone_count = zone_count
        self.input_count = input_count if input_count is not None else zone_count
        self.amp_name = "Lab Amp"
        self.model = {
            1: "EA-RSP-2D-200",
            4: "EA-RSP-8D-100",
            6: "EA-RSP-12D-100",
            8: "EA-RSP-16D-100",
        }.get(zone_count, "EA-RSP")
        self.power = "1"
        self.standby = False
        self.standby_status = STATUS_STANDBY
        self.automode = str(AUTO_MODE_POWER_BUTTON)
        self.inject_status: int | None = None
        self.logged_in = not require_login
        n = self.zone_count
        ni = self.input_count
        self.input_names = [f"Input {i + 1}" for i in range(ni)]
        self.input_vol = _repeat("0", ni)
        self.output_names = [f"Zone {i + 1}" for i in range(n)]
        self.output_vol = _repeat("20", n)
        self.mute = _repeat("off", n)
        self.source1 = _repeat("-1", n)
        self.source2 = _repeat("-1", n)
        self.source2_mode = _repeat("0", n)
        self.bridge = _repeat("0", n)
        stereo = _repeat("stereo", n)
        if n > 1:
            stereo[1] = "mono"
        self.stereo = stereo
        self.dsp = _repeat("0", n)
        self.output_group = [str(i % 6) for i in range(n)]
        self.maxvol = _repeat("100", n)
        self.turnon = _repeat("20", n)
        self.gain = _repeat("0", n)
        self.preset_names = ["FLAT", "CLASSICAL", "POP", "ROCK"]
        self.presets = {name: _preset() for name in self.preset_names}
        self.temperature: str | None = "42"
        self.prepend_unsol = False
        self.drop_replies = False
        self.reject_puts = False
        self.return_flat_preset = False
        self.requests: list[dict[str, Any]] = []
        self.ip = {
            "ipaddress": "192.168.1.50",
            "gateway": "192.168.1.1",
            "subnetmask": "255.255.255.0",
            "dnsserver": "1.1.1.1",
            "dhcp_enable": "on",
        }
        self._server: Any = None
        self._connections: set[ServerConnection] = set()
        self.host = "127.0.0.1"
        self.port = 0

    async def start(self) -> tuple[str, int]:
        self._server = await serve(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self.host, self.port

    async def stop(self) -> None:
        for connection in list(self._connections):
            await connection.close()
        self._connections.clear()
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    async def __aenter__(self) -> FakeEpisodeAmp:
        await self.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()

    async def _handle(self, connection: ServerConnection) -> None:
        self._connections.add(connection)
        try:
            async for raw in connection:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                self.requests.append(msg)
                replies = self._dispatch(msg)
                if self.drop_replies:
                    continue
                for reply in replies:
                    await connection.send(json.dumps(reply, separators=(",", ":")))
                if msg.get("type") == "device_reboot":
                    return
        finally:
            self._connections.discard(connection)

    def _status(self) -> int:
        if self.require_login and not self.logged_in:
            return STATUS_LOGIN_REQUIRED
        if self.standby or self.power == "0":
            return self.standby_status
        return STATUS_OK

    def configure_snapshot(self) -> dict[str, Any]:
        snapshot: dict[str, Any] = {
            "type": "configure",
            "status": self._status(),
            "configures": {
                "deviceinfo": {
                    "devicename": self.amp_name,
                    "devicemodel": self.model,
                    "autoonmethod": self.automode,
                    "serialnumber": "TEST-SERIAL-0001",
                },
                "networkinfo": {**self.ip, "macaddress": "00:11:22:33:44:55"},
                "amp_setttings": {
                    "input_name": list(self.input_names),
                    "input_level_trim": list(self.input_vol),
                    "output_name": list(self.output_names),
                    "output_source1": list(self.source1),
                    "output_source2": list(self.source2),
                    "output_source2_mode": list(self.source2_mode),
                    "bridge_mode": list(self.bridge),
                    "stereo_or_mono": list(self.stereo),
                    "dsp_preset_item": list(self.preset_names),
                    "dsp_preset": list(self.dsp),
                    "output_group": list(self.output_group),
                    "output_mute": list(self.mute),
                    "output_volume": list(self.output_vol),
                    "turnon_volume": list(self.turnon),
                    "max_volume": list(self.maxvol),
                    "gain_offset": list(self.gain),
                },
            },
        }
        if self.temperature is not None:
            snapshot["temperature"] = self.temperature
        return snapshot

    def _dispatch(self, msg: dict[str, Any]) -> list[dict[str, Any]]:
        msg_type = str(msg.get("type", ""))
        replies: list[dict[str, Any]]
        if msg_type == "login":
            if self.default_password_mode:
                replies = [{"type": "login", "status": STATUS_DEFAULT_PASSWORD}]
            elif msg.get("username") == self.username and msg.get("password") == self.password:
                status = STATUS_REPEAT if self.logged_in else STATUS_OK
                self.logged_in = True
                replies = [{"type": "login", "status": status}]
            else:
                replies = [{"type": "login", "status": 400}]
        elif msg_type == "heartbeat_request":
            replies = [{"type": "heartbeat_request", "status": STATUS_OK}]
        elif self.inject_status is not None and msg_type == "configure":
            status = self.inject_status
            self.inject_status = None
            if status == STATUS_LOGIN_REQUIRED:
                self.logged_in = False
            snapshot = self.configure_snapshot()
            snapshot["status"] = status
            replies = [snapshot]
        elif msg_type == "configure" and msg.get("direction") == "put":
            if "changed-item" in msg or self.reject_puts:
                replies = [{}]
            else:
                self._apply_configure(msg)
                replies = [self.configure_snapshot()]
        elif msg_type == "configure":
            replies = [self.configure_snapshot()]
        elif msg_type == "eq_settings" and msg.get("direction") == "put":
            self._apply_eq(msg)
            replies = [{"type": "eq_settings", "status": self._status()}]
        elif msg_type == "eq_settings":
            index = int(msg.get("dspItem", 0) or 0)
            name = self.preset_names[index] if 0 <= index < len(self.preset_names) else self.preset_names[0]
            if self.return_flat_preset:
                name = "FLAT"
            replies = [
                {
                    "type": "eq_settings",
                    "status": STATUS_OK,
                    "dsp_settings": {"dsp_preset_info": {name: copy.deepcopy(self.presets[name])}},
                }
            ]
        elif msg_type == "power_status":
            requested = str(msg.get("status", ""))
            if requested == "poweron":
                self.power = "1"
                self.standby = False
            elif requested == "poweroff":
                self.power = "0"
                self.standby = True
            replies = [{"type": "power_status", "status": requested}]
        elif msg_type == "device_reboot":
            replies = []
        else:
            replies = [{}]

        if self.prepend_unsol and replies:
            replies = [{"type": "power_status", "status": "poweron"}, *replies]
            self.prepend_unsol = False
        return replies

    def _apply_configure(self, msg: dict[str, Any]) -> None:
        items = msg.get("items")
        if not isinstance(items, dict):
            return
        tables = {
            "output_volume": self.output_vol,
            "output_mute": self.mute,
            "output_source1": self.source1,
            "output_source2": self.source2,
            "output_source2_mode": self.source2_mode,
            "bridge_mode": self.bridge,
            "stereo_or_mono": self.stereo,
            "dsp_preset": self.dsp,
            "output_group": self.output_group,
            "max_volume": self.maxvol,
            "turnon_volume": self.turnon,
            "input_level_trim": self.input_vol,
            "gain_offset": self.gain,
            "output_name": self.output_names,
        }
        for key, item in items.items():
            if key == "devicename":
                self.amp_name = str(item)
                continue
            table = tables.get(key)
            if table is None or not isinstance(item, dict):
                continue
            index = int(item.get("index", -1))
            if 0 <= index < len(table):
                table[index] = str(item.get("value", ""))

    def _apply_eq(self, msg: dict[str, Any]) -> None:
        items = msg.get("items")
        if not isinstance(items, dict):
            return
        for key, item in items.items():
            if not isinstance(item, dict):
                continue
            index = int(item.get("index", 0))
            if not 0 <= index < len(self.preset_names):
                continue
            preset = self.presets[self.preset_names[index]]
            value = str(item.get("value", ""))
            if key.startswith("low_tilt"):
                preset["tilt"][0][key] = value
            elif key.startswith("high_tilt"):
                preset["tilt"][1][key] = value
            elif key.startswith("low_pass"):
                preset["crossover"][0][key] = value
            elif key.startswith("high_pass"):
                preset["crossover"][1][key] = value
            elif key == "delay_sec":
                preset["delay"]["delay_sec"] = value
            elif key == "limiter_level":
                preset["limiter_level"] = value

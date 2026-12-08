"""In-process fake EA-RSP TCP JSON server for off-LAN tests."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from aioepisode.client import extract_json_objects
from aioepisode.const import (
    ATTR_STATUS,
    ATTR_TYPE,
    ATTR_VALUE,
    STATUS_DEFAULT_PASSWORD,
    STATUS_LOGIN_REQUIRED,
    STATUS_OK,
    STATUS_STANDBY,
    TYPE_DEVICE_REBOOT,
    AUTO_MODE_POWER_BUTTON,
    TYPE_GET_AMPNAME,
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
    ZONE_COUNT,
)


def default_indexed(values: list[str] | None = None, *, count: int = ZONE_COUNT) -> list[dict[str, Any]]:
    if values is None:
        values = ["0"] * count
    return [{"index": i, "value": values[i] if i < len(values) else "0"} for i in range(count)]


def _repeat(value: str, count: int) -> list[str]:
    return [value] * count


class FakeEpisodeAmp:
    """Driver-shaped TCP JSON amplifier simulator."""

    def __init__(
        self,
        *,
        username: str = "episode",
        password: str = "episode",
        require_login: bool = True,
        default_password_mode: bool = False,
        terminator: bytes = b"",
        zone_count: int = ZONE_COUNT,
        input_count: int | None = None,
    ) -> None:
        self.username = username
        self.password = password
        self.require_login = require_login
        self.default_password_mode = default_password_mode
        self.terminator = terminator
        self.zone_count = zone_count
        self.input_count = input_count if input_count is not None else zone_count
        self.amp_name = "Lab Amp"
        self.power = "1"
        self.standby = False
        self.automode = str(AUTO_MODE_POWER_BUTTON)
        self.inject_status: int | None = None
        n = self.zone_count
        ni = self.input_count
        self.input_names = [{"index": i, "name": f"Input {i + 1}"} for i in range(ni)]
        self.input_vol = default_indexed(_repeat("0", ni), count=ni)
        self.output_names = default_indexed(
            [f"Zone {i + 1}" for i in range(n)],
            count=n,
        )
        self.output_vol = default_indexed(_repeat("20", n), count=n)
        self.mute = default_indexed(_repeat("0", n), count=n)
        self.source1 = default_indexed(_repeat("-1", n), count=n)
        self.source2 = default_indexed(_repeat("-1", n), count=n)
        self.source2_mode = default_indexed(_repeat("0", n), count=n)
        self.bridge = default_indexed(_repeat("0", n), count=n)
        stereo = _repeat("0", n)
        if n > 1:
            stereo[1] = "Off"
        self.stereo = default_indexed(stereo, count=n)
        self.dsp = default_indexed(_repeat("0", n), count=n)
        self.output_group = default_indexed(
            [str(i % 6) for i in range(n)],
            count=n,
        )
        self.maxvol = default_indexed(_repeat("100", n), count=n)
        self.turnon = default_indexed(_repeat("20", n), count=n)
        self.gain = default_indexed(_repeat("0", n), count=n)
        self.low_tilt_en = default_indexed(_repeat("0", n), count=n)
        self.low_tilt_freq = default_indexed(_repeat("100", n), count=n)
        self.low_tilt_gain = default_indexed(_repeat("0", n), count=n)
        self.high_tilt_en = default_indexed(_repeat("0", n), count=n)
        self.high_tilt_freq = default_indexed(_repeat("10000", n), count=n)
        self.high_tilt_gain = default_indexed(_repeat("0", n), count=n)
        self.lp_en = default_indexed(_repeat("0", n), count=n)
        self.lp_freq = default_indexed(_repeat("20000", n), count=n)
        self.lp_filter = default_indexed(_repeat("12", n), count=n)
        self.hp_en = default_indexed(_repeat("0", n), count=n)
        self.hp_freq = default_indexed(_repeat("20", n), count=n)
        self.hp_filter = default_indexed(_repeat("12", n), count=n)
        self.delay = default_indexed(_repeat("0", n), count=n)
        self.limiter = default_indexed(_repeat("0", n), count=n)
        self.temperature = "42"
        self.prepend_unsol = False
        # When set, next GET reply is preceded by a wrong-typed frame (e.g. get_maxvol).
        self.prepend_wrong_type: str | None = None
        # When True, get_turnonvol returns a copy of maxvol (firmware quirk).
        self.turnon_mirrors_maxvol = False
        # When True, accept/login but never write replies (timeout / hung API).
        self.drop_replies = False
        self.ip = {
            "ipaddress": "192.168.1.50",
            "gateway": "192.168.1.1",
            "subnetmask": "255.255.255.0",
            "dnsserver": "1.1.1.1",
            "dhcp": "on",
        }
        self._server: asyncio.Server | None = None
        self._writers: list[asyncio.StreamWriter] = []
        self.host = "127.0.0.1"
        self.port = 0

    async def start(self) -> tuple[str, int]:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sockets = self._server.sockets
        assert sockets
        self.port = sockets[0].getsockname()[1]
        return self.host, self.port

    async def stop(self) -> None:
        for writer in list(self._writers):
            writer.close()
        self._writers.clear()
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

    async def _handle(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        logged_in = not self.require_login
        buffer = ""
        self._writers.append(writer)
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="replace")
                messages, buffer = extract_json_objects(buffer)
                for msg in messages:
                    replies = self._dispatch(msg, logged_in)
                    if msg.get(ATTR_TYPE) == TYPE_LOGIN and replies:
                        status = replies[0].get(ATTR_STATUS)
                        logged_in = status == STATUS_OK
                    if self.drop_replies:
                        continue
                    for reply in replies:
                        data = json.dumps(reply, separators=(",", ":")).encode("utf-8")
                        writer.write(data + self.terminator)
                        await writer.drain()
                    if msg.get(ATTR_TYPE) == TYPE_DEVICE_REBOOT:
                        return
        finally:
            if writer in self._writers:
                self._writers.remove(writer)
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    def _dispatch(self, msg: dict[str, Any], logged_in: bool) -> list[dict[str, Any]]:
        msg_type = str(msg.get(ATTR_TYPE, ""))
        replies: list[dict[str, Any]]
        if self.inject_status is not None:
            status = self.inject_status
            self.inject_status = None
            replies = [{ATTR_TYPE: msg_type, ATTR_STATUS: status}]
        elif self.default_password_mode and msg_type == TYPE_LOGIN:
            replies = [{ATTR_TYPE: TYPE_LOGIN, ATTR_STATUS: STATUS_DEFAULT_PASSWORD}]
        elif msg_type == TYPE_LOGIN:
            user = msg.get("username")
            password = msg.get("password")
            status = STATUS_OK if user == self.username and password == self.password else 400
            replies = [{ATTR_TYPE: TYPE_LOGIN, ATTR_STATUS: status}]
        elif self.require_login and not logged_in:
            replies = [{ATTR_TYPE: msg_type, ATTR_STATUS: STATUS_LOGIN_REQUIRED}]
        elif self.standby and msg_type != TYPE_SET_POWERSTATUS:
            replies = [{ATTR_TYPE: msg_type, ATTR_STATUS: STATUS_STANDBY, ATTR_VALUE: self._get_value(msg_type)}]
        elif msg_type == TYPE_DEVICE_REBOOT:
            replies = []
        elif msg_type.startswith("set_"):
            self._apply_set(msg_type, msg.get(ATTR_VALUE))
            replies = [{ATTR_TYPE: msg_type, ATTR_STATUS: STATUS_OK}]
        else:
            replies = [
                {
                    ATTR_TYPE: msg_type,
                    ATTR_STATUS: STATUS_OK,
                    ATTR_VALUE: self._get_value(msg_type),
                }
            ]
        if self.prepend_unsol and replies:
            replies = [{ATTR_TYPE: "unsol_outputvol", ATTR_STATUS: STATUS_OK}, *replies]
            self.prepend_unsol = False
        if self.prepend_wrong_type and replies:
            wrong = {
                ATTR_TYPE: self.prepend_wrong_type,
                ATTR_STATUS: STATUS_OK,
                ATTR_VALUE: self._get_value(self.prepend_wrong_type),
            }
            replies = [wrong, *replies]
            self.prepend_wrong_type = None
        return replies

    def _apply_set(self, msg_type: str, value: Any) -> None:
        if msg_type == TYPE_SET_POWERSTATUS:
            self.power = str(value)
            self.standby = self.power == "0"
            return
        if not isinstance(value, list):
            return
        table = self._table_for_set(msg_type)
        if table is None:
            return
        for item in value:
            if not isinstance(item, dict):
                continue
            index = int(item["index"])
            if index < 0 or index >= len(table):
                continue
            if msg_type == TYPE_SET_OUTPUTVOLSIGN:
                step = str(item.get("value", ""))
                current = int(table[index]["value"])
                if step == VOL_UP:
                    current = min(VOLUME_MAX, current + 1)
                elif step == VOL_DOWN:
                    current = max(VOLUME_MIN, current - 1)
                table[index]["value"] = str(current)
                continue
            table[index]["value"] = str(item.get("value", ""))

    def _table_for_set(self, msg_type: str) -> list[dict[str, Any]] | None:
        mapping = {
            TYPE_SET_OUTPUTVOL: self.output_vol,
            TYPE_SET_OUTPUTVOLSIGN: self.output_vol,
            TYPE_SET_MUTEOUTPUT: self.mute,
            TYPE_SET_OUTPUTSOURCE1: self.source1,
            TYPE_SET_OUTPUTSOURCE2: self.source2,
            TYPE_SET_OUTPUTSOURCE2MODE: self.source2_mode,
            TYPE_SET_BRIDGEMODE: self.bridge,
            TYPE_SET_STEREOMONO: self.stereo,
            TYPE_SET_DSPPRESET: self.dsp,
            TYPE_SET_OUTPUTGROUP: self.output_group,
            TYPE_SET_MAXVOL: self.maxvol,
            TYPE_SET_TURNONVOL: self.turnon,
            TYPE_SET_INPUTVOL: self.input_vol,
            TYPE_SET_GAINOFFSET: self.gain,
            TYPE_SET_LOWTILTENABLE: self.low_tilt_en,
            TYPE_SET_LOWTILTFREQ: self.low_tilt_freq,
            TYPE_SET_LOWTILTGAIN: self.low_tilt_gain,
            TYPE_SET_HIGHTILTENABLE: self.high_tilt_en,
            TYPE_SET_HIGHTILTFREQ: self.high_tilt_freq,
            TYPE_SET_HIGHTILTGAIN: self.high_tilt_gain,
            TYPE_SET_LOWPASSENABLE: self.lp_en,
            TYPE_SET_LOWPASSFREQ: self.lp_freq,
            TYPE_SET_LOWPASSFILTER: self.lp_filter,
            TYPE_SET_HIGHPASSENABLE: self.hp_en,
            TYPE_SET_HIGHPASSFREQ: self.hp_freq,
            TYPE_SET_HIGHPASSFILTER: self.hp_filter,
            TYPE_SET_DELAYMS: self.delay,
            TYPE_SET_LIMITER: self.limiter,
        }
        return mapping.get(msg_type)

    def _get_value(self, msg_type: str) -> Any:
        if msg_type == TYPE_GET_AMPNAME:
            return self.amp_name
        if msg_type == TYPE_GET_POWERSTATUS:
            return self.power
        if msg_type == TYPE_GET_AUTOMODE:
            return self.automode
        if msg_type == TYPE_GET_IP:
            return self.ip
        if msg_type == TYPE_GET_TEMPERATURE:
            return self.temperature
        if msg_type == TYPE_GET_INPUTNAME:
            return self.input_names
        tables = {
            TYPE_GET_INPUTVOL: self.input_vol,
            TYPE_GET_OUTPUTNAME: self.output_names,
            TYPE_GET_OUTPUTVOL: self.output_vol,
            TYPE_GET_MUTEOUTPUT: self.mute,
            TYPE_GET_OUTPUTSOURCE1: self.source1,
            TYPE_GET_OUTPUTSOURCE2: self.source2,
            TYPE_GET_OUTPUTSOURCE2MODE: self.source2_mode,
            TYPE_GET_BRIDGEMODE: self.bridge,
            TYPE_GET_STEREOMONO: self.stereo,
            TYPE_GET_DSPPRESET: self.dsp,
            TYPE_GET_OUTPUTGROUP: self.output_group,
            TYPE_GET_MAXVOL: self.maxvol,
            TYPE_GET_TURNONVOL: (
                [dict(item) for item in self.maxvol]
                if self.turnon_mirrors_maxvol
                else self.turnon
            ),
            TYPE_GET_GAINOFFSET: self.gain,
            TYPE_GET_LOWTILTENABLE: self.low_tilt_en,
            TYPE_GET_LOWTILTFREQ: self.low_tilt_freq,
            TYPE_GET_LOWTILTGAIN: self.low_tilt_gain,
            TYPE_GET_HIGHTILTENABLE: self.high_tilt_en,
            TYPE_GET_HIGHTILTFREQ: self.high_tilt_freq,
            TYPE_GET_HIGHTILTGAIN: self.high_tilt_gain,
            TYPE_GET_LOWPASSENABLE: self.lp_en,
            TYPE_GET_LOWPASSFREQ: self.lp_freq,
            TYPE_GET_LOWPASSFILTER: self.lp_filter,
            TYPE_GET_HIGHPASSENABLE: self.hp_en,
            TYPE_GET_HIGHPASSFREQ: self.hp_freq,
            TYPE_GET_HIGHPASSFILTER: self.hp_filter,
            TYPE_GET_DELAYMS: self.delay,
            TYPE_GET_LIMITER: self.limiter,
        }
        return tables.get(msg_type, [])

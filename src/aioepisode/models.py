"""State models built from the amplifier's websocket configure snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field

from .const import AUTO_MODE_POWER_BUTTON, MODEL_GENERIC


@dataclass
class InputState:
    """Name and input level trim for one amplifier input."""


    index: int
    name: str
    trim: int = 0


@dataclass
class ZoneState:
    """Settings and DSP values for one stereo output zone."""


    index: int
    name: str
    volume: int = 20
    muted: bool = False
    source: int = -1
    last_source: int = 0
    stereo_mono: str = "0"
    bridged: bool = False
    max_vol: int = 100
    turn_on_vol: int = 20
    dsp_preset: int = 0
    output_group: int = 0
    source2: int = -1
    source2_mode: str = "0"
    gain_offset: int = 0
    low_tilt_enable: bool = False
    low_tilt_freq: int = 100
    low_tilt_gain: int = 0
    high_tilt_enable: bool = False
    high_tilt_freq: int = 10000
    high_tilt_gain: int = 0
    lowpass_enable: bool = False
    lowpass_freq: int = 20000
    lowpass_filter: str = "12"
    highpass_enable: bool = False
    highpass_freq: int = 20
    highpass_filter: str = "12"
    delay_ms: float = 0.0
    limiter: str = "0"

    @property
    def is_connected(self) -> bool:
        """Return whether this zone has a primary input selected."""
        return self.source >= 0


@dataclass
class AmpIdentity:
    """Topology discovered after login (used by config flow)."""

    name: str
    detected_model: str
    zone_count: int
    input_count: int


@dataclass
class AmpState:
    """Amplifier state read from one websocket configure snapshot."""


    name: str = "Episode Amp"
    model: str = MODEL_GENERIC
    power_on: bool = True
    standby: bool = False
    # Web UI Power Mode: 0=Power Button, 1=Voltage Trigger, 2=Audio Sense.
    auto_mode: int = AUTO_MODE_POWER_BUTTON
    last_status: int | None = None
    last_type: str | None = None
    temperature: str | None = None
    ip: dict[str, str] = field(default_factory=dict)
    inputs: list[InputState] = field(default_factory=list)
    zones: list[ZoneState] = field(default_factory=list)

    @property
    def manual_power_controls(self) -> bool:
        """True when amp/zone power should be exposed (Power Button mode only)."""
        return self.auto_mode == AUTO_MODE_POWER_BUTTON

    def zone(self, index: int) -> ZoneState:
        for item in self.zones:
            if item.index == index:
                return item
        raise IndexError(index)

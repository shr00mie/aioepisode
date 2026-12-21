"""Protocol constants for the Episode EA-RSP websocket JSON API.

The client talks to ``ws://<host>/ws``. Field names match the keys used by websocket ``configure`` and
``eq_settings`` messages.

Zone and input indexes start at 0. Volume is a percentage from 0 to 100.
"""

from typing import Final

DEFAULT_PORT: Final = 8080
DEFAULT_USERNAME: Final = "episode"

# Defaults match EA-RSP-8D-100 (primary freeze target).
ZONE_COUNT: Final = 4
INPUT_COUNT: Final = 4

MODEL_2D: Final = "EA-RSP-2D-200"
MODEL_8D: Final = "EA-RSP-8D-100"
MODEL_12D: Final = "EA-RSP-12D-100"
MODEL_16D: Final = "EA-RSP-16D-100"
MODEL_GENERIC: Final = "EA-RSP"

KNOWN_MODELS: Final[tuple[str, ...]] = (
    MODEL_2D,
    MODEL_8D,
    MODEL_12D,
    MODEL_16D,
)

MODEL_BY_ZONE_COUNT: Final[dict[int, str]] = {
    1: MODEL_2D,
    4: MODEL_8D,
    6: MODEL_12D,
    8: MODEL_16D,
}

ZONE_COUNT_BY_MODEL: Final[dict[str, int]] = {
    MODEL_2D: 1,
    MODEL_8D: 4,
    MODEL_12D: 6,
    MODEL_16D: 8,
}

INPUT_COUNT_BY_MODEL: Final[dict[str, int]] = {
    MODEL_2D: 1,
    MODEL_8D: 4,
    MODEL_12D: 6,
    MODEL_16D: 8,
}


def model_for_zone_count(zone_count: int) -> str:
    """Infer SKU from discovered zone count; unknown counts → generic."""
    return MODEL_BY_ZONE_COUNT.get(zone_count, MODEL_GENERIC)


def topology_for_model(model: str) -> tuple[int, int]:
    """Return (zone_count, input_count) for a known SKU.

    Unknown models fall back to 8D topology.
    """
    zones = ZONE_COUNT_BY_MODEL.get(model, ZONE_COUNT)
    inputs = INPUT_COUNT_BY_MODEL.get(model, INPUT_COUNT)
    return zones, inputs

COMMAND_TIMEOUT_SECONDS: Final = 8.0
# The amplifier web UI sends this application heartbeat every 5 seconds.
HEARTBEAT_INTERVAL_SECONDS: Final = 5.0
TYPE_HEARTBEAT: Final = "heartbeat_request"
# Minimum quiet gap after a reply (or fire-and-forget send) before the next TX,
# matching the Control4 driver's 50 ms queue pacing timer.
MIN_COMMAND_INTERVAL_SECONDS: Final = 0.05
POWER_WAKE_SECONDS: Final = 1.5
POWER_WAKE_TIMEOUT_SECONDS: Final = 15.0
MESSAGE_LOG_MAX: Final = 100

SOURCE_DISCONNECTED: Final = -1

VOLUME_MIN: Final = 0
VOLUME_MAX: Final = 100

ATTR_STATUS: Final = "status"
ATTR_TYPE: Final = "type"
ATTR_VALUE: Final = "value"

TYPE_LOGIN: Final = "login"
TYPE_DEVICE_REBOOT: Final = "device_reboot"

FIELD_DEVICE_NAME: Final = "devicename"
FIELD_POWER_STATUS: Final = "power_status"
FIELD_AUTO_MODE: Final = "autoonmethod"
FIELD_NETWORK_INFO: Final = "networkinfo"
FIELD_INPUT_NAME: Final = "input_name"
FIELD_INPUT_LEVEL_TRIM: Final = "input_level_trim"
FIELD_OUTPUT_NAME: Final = "output_name"
FIELD_OUTPUT_VOLUME: Final = "output_volume"
FIELD_OUTPUT_MUTE: Final = "output_mute"
FIELD_OUTPUT_SOURCE1: Final = "output_source1"
FIELD_OUTPUT_SOURCE2: Final = "output_source2"
FIELD_OUTPUT_SOURCE2_MODE: Final = "output_source2_mode"
FIELD_BRIDGE_MODE: Final = "bridge_mode"
FIELD_STEREO_OR_MONO: Final = "stereo_or_mono"
FIELD_DSP_PRESET: Final = "dsp_preset"
FIELD_OUTPUT_GROUP: Final = "output_group"
FIELD_MAX_VOLUME: Final = "max_volume"
FIELD_TURNON_VOLUME: Final = "turnon_volume"
FIELD_GAIN_OFFSET: Final = "gain_offset"
FIELD_LOW_TILT_ENABLE: Final = "low_tilt_enable"
FIELD_LOW_TILT_FREQ: Final = "low_tilt_freq"
FIELD_LOW_TILT_GAIN: Final = "low_tilt_filter"
FIELD_HIGH_TILT_ENABLE: Final = "high_tilt_enable"
FIELD_HIGH_TILT_FREQ: Final = "high_tilt_freq"
FIELD_HIGH_TILT_GAIN: Final = "high_tilt_filter"
FIELD_LOW_PASS_ENABLE: Final = "low_pass_enable"
FIELD_LOW_PASS_FREQ: Final = "low_pass_freq"
FIELD_LOW_PASS_FILTER: Final = "low_pass_filter"
FIELD_HIGH_PASS_ENABLE: Final = "high_pass_enable"
FIELD_HIGH_PASS_FREQ: Final = "high_pass_freq"
FIELD_HIGH_PASS_FILTER: Final = "high_pass_filter"
FIELD_DELAY: Final = "delay_sec"
FIELD_LIMITER: Final = "limiter_level"
FIELD_TEMPERATURE: Final = "temperature"

FIELD_OUTPUT_VOLUME_STEP: Final = "output_volume_step"

VOL_UP: Final = "vol_up"
VOL_DOWN: Final = "vol_down"

STATUS_OK: Final = 200
STATUS_REPEAT: Final = 300
STATUS_AUTH: Final = 400
STATUS_ILLEGAL: Final = 401
STATUS_LOGIN_REQUIRED: Final = 402
STATUS_DEFAULT_PASSWORD: Final = 403
STATUS_SIGNED_OUT: Final = 405
STATUS_LOCKED: Final = 406
STATUS_STANDBY: Final = 700
STATUS_VOLTAGE_TRIGGER: Final = 701

# Web UI Power Mode from deviceinfo.autoonmethod.
AUTO_MODE_POWER_BUTTON: Final = 0
AUTO_MODE_VOLTAGE_TRIGGER: Final = 1
AUTO_MODE_AUDIO_SENSE: Final = 2
AUTO_MODE_LABELS: Final[dict[int, str]] = {
    AUTO_MODE_POWER_BUTTON: "Power Button",
    AUTO_MODE_VOLTAGE_TRIGGER: "Voltage Trigger",
    AUTO_MODE_AUDIO_SENSE: "Audio Sense",
}

# DSP preset values include Rock, Jazz, and Custom1–8.
DSP_PRESETS: Final[dict[str, int]] = {
    "Flat": 0,
    "Classical": 1,
    "Pop": 2,
    "Rock": 3,
    "Jazz": 4,
    "Custom1": 39,
    "Custom2": 40,
    "Custom3": 41,
    "Custom4": 42,
    "Custom5": 43,
    "Custom6": 44,
    "Custom7": 45,
    "Custom8": 46,
}

STEREO_MONO_OPTIONS: Final[dict[str, str]] = {
    "Stereo": "0",
    "Mono": "1",
}

SOURCE2_MODE_OPTIONS: Final[dict[str, str]] = {
    "Off": "0",
    "Mix": "1",
    "Mute": "2",
}

# Output groups A–F use indexes 0–5.
OUTPUT_GROUPS: Final[dict[str, int]] = {
    "A": 0,
    "B": 1,
    "C": 2,
    "D": 3,
    "E": 4,
    "F": 5,
}
OUTPUT_GROUP_MAX: Final = max(OUTPUT_GROUPS.values())

HPF_LPF_SLOPES: Final[tuple[str, ...]] = ("12", "16", "18", "24")
LIMITER_OPTIONS: Final[tuple[str, ...]] = ("0", "-1", "-2", "-3", "-4", "-5")

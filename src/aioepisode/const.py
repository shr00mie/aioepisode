"""Protocol constants for the Episode EA-RSP websocket JSON API.

The client talks to ``ws://<host>/ws``. Command names that begin with
``get_`` or ``set_`` identify fields for the public methods. The client
maps them to websocket ``configure`` and ``eq_settings`` messages and
does not send those command names to the amplifier.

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
FRAME_LOG_MAX: Final = 100

SOURCE_DISCONNECTED: Final = -1

VOLUME_MIN: Final = 0
VOLUME_MAX: Final = 100

ATTR_STATUS: Final = "status"
ATTR_TYPE: Final = "type"
ATTR_VALUE: Final = "value"

TYPE_LOGIN: Final = "login"
TYPE_DEVICE_REBOOT: Final = "device_reboot"

TYPE_GET_AMPNAME: Final = "get_ampname"
TYPE_GET_POWERSTATUS: Final = "get_powerstatus"
TYPE_GET_AUTOMODE: Final = "get_automode"
TYPE_GET_IP: Final = "get_ip"
TYPE_GET_INPUTNAME: Final = "get_inputname"
TYPE_GET_INPUTVOL: Final = "get_inputvol"
TYPE_GET_OUTPUTNAME: Final = "get_outputname"
TYPE_GET_OUTPUTVOL: Final = "get_outputvol"
TYPE_GET_MUTEOUTPUT: Final = "get_muteoutput"
TYPE_GET_OUTPUTSOURCE1: Final = "get_outputsource1"
TYPE_GET_OUTPUTSOURCE2: Final = "get_outputsource2"
TYPE_GET_OUTPUTSOURCE2MODE: Final = "get_outputsource2mode"
TYPE_GET_BRIDGEMODE: Final = "get_bridgemode"
TYPE_GET_STEREOMONO: Final = "get_stereomono"
TYPE_GET_DSPPRESET: Final = "get_dsppreset"
TYPE_GET_OUTPUTGROUP: Final = "get_outputgroup"
TYPE_GET_MAXVOL: Final = "get_maxvol"
TYPE_GET_TURNONVOL: Final = "get_turnonvol"
TYPE_GET_GAINOFFSET: Final = "get_gainoffset"
TYPE_GET_LOWTILTENABLE: Final = "get_lowtiltenable"
TYPE_GET_LOWTILTFREQ: Final = "get_lowtiltfreq"
TYPE_GET_LOWTILTGAIN: Final = "get_lowtiltgain"
TYPE_GET_HIGHTILTENABLE: Final = "get_hightiltenable"
TYPE_GET_HIGHTILTFREQ: Final = "get_hightiltfreq"
TYPE_GET_HIGHTILTGAIN: Final = "get_hightiltgain"
TYPE_GET_LOWPASSENABLE: Final = "get_lowpassenable"
TYPE_GET_LOWPASSFREQ: Final = "get_lowpassfreq"
TYPE_GET_LOWPASSFILTER: Final = "get_lowpassfilter"
TYPE_GET_HIGHPASSENABLE: Final = "get_highpassenable"
TYPE_GET_HIGHPASSFREQ: Final = "get_highpassfreq"
TYPE_GET_HIGHPASSFILTER: Final = "get_highpassfilter"
TYPE_GET_DELAYMS: Final = "get_delayms"
TYPE_GET_LIMITER: Final = "get_limiter"
TYPE_GET_TEMPERATURE: Final = "get_temperature"

TYPE_SET_POWERSTATUS: Final = "set_powerstatus"
TYPE_SET_AUTOMODE: Final = "set_automode"
TYPE_SET_OUTPUTVOL: Final = "set_outputvol"
TYPE_SET_OUTPUTVOLSIGN: Final = "set_outputvolsign"
TYPE_SET_MUTEOUTPUT: Final = "set_muteoutput"
TYPE_SET_OUTPUTSOURCE1: Final = "set_outputsource1"
TYPE_SET_OUTPUTSOURCE2: Final = "set_outputsource2"
TYPE_SET_OUTPUTSOURCE2MODE: Final = "set_outputsource2mode"
TYPE_SET_BRIDGEMODE: Final = "set_bridgemode"
TYPE_SET_STEREOMONO: Final = "set_stereomono"
TYPE_SET_DSPPRESET: Final = "set_dsppreset"
TYPE_SET_OUTPUTGROUP: Final = "set_outputgroup"
TYPE_SET_MAXVOL: Final = "set_maxvol"
TYPE_SET_TURNONVOL: Final = "set_turnonvol"
TYPE_SET_INPUTVOL: Final = "set_inputvol"
TYPE_SET_GAINOFFSET: Final = "set_gainoffset"
TYPE_SET_LOWTILTENABLE: Final = "set_lowtiltenable"
TYPE_SET_LOWTILTFREQ: Final = "set_lowtiltfreq"
TYPE_SET_LOWTILTGAIN: Final = "set_lowtiltgain"
TYPE_SET_HIGHTILTENABLE: Final = "set_hightiltenable"
TYPE_SET_HIGHTILTFREQ: Final = "set_hightiltfreq"
TYPE_SET_HIGHTILTGAIN: Final = "set_hightiltgain"
TYPE_SET_LOWPASSENABLE: Final = "set_lowpassenable"
TYPE_SET_LOWPASSFREQ: Final = "set_lowpassfreq"
TYPE_SET_LOWPASSFILTER: Final = "set_lowpassfilter"
TYPE_SET_HIGHPASSENABLE: Final = "set_highpassenable"
TYPE_SET_HIGHPASSFREQ: Final = "set_highpassfreq"
TYPE_SET_HIGHPASSFILTER: Final = "set_highpassfilter"
TYPE_SET_DELAYMS: Final = "set_delayms"
TYPE_SET_LIMITER: Final = "set_limiter"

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

# Control4 DSP map (GET integers include Rock/Jazz/Custom1–8 beyond docs 0–2).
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

# GET docs list A–F (0–5); SET docs only document A–D. Use the wider GET range.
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

"""Async WebSocket JSON client for Episode EA-RSP amplifiers."""

from .client import (
    EpisodeClient,
    async_discover,
    async_validate_login,
    extract_json_objects,
    parse_bool01,
    parse_indexed_map,
    parse_stereo_mono,
    volume_from_ha,
    volume_to_ha,
)
from .const import (
    INPUT_COUNT_BY_MODEL,
    KNOWN_MODELS,
    MODEL_12D,
    MODEL_16D,
    MODEL_2D,
    MODEL_8D,
    MODEL_BY_ZONE_COUNT,
    MODEL_GENERIC,
    ZONE_COUNT_BY_MODEL,
    model_for_zone_count,
    topology_for_model,
)
from .exceptions import (
    EpisodeAuthError,
    EpisodeCommandError,
    EpisodeDefaultPasswordError,
    EpisodeError,
    EpisodeVoltageTriggerError,
)
from .models import AmpIdentity, AmpState, InputState, ZoneState

__all__ = [
    "AmpIdentity",
    "AmpState",
    "EpisodeAuthError",
    "EpisodeClient",
    "EpisodeCommandError",
    "EpisodeDefaultPasswordError",
    "EpisodeError",
    "EpisodeVoltageTriggerError",
    "INPUT_COUNT_BY_MODEL",
    "InputState",
    "KNOWN_MODELS",
    "MODEL_12D",
    "MODEL_16D",
    "MODEL_2D",
    "MODEL_8D",
    "MODEL_BY_ZONE_COUNT",
    "MODEL_GENERIC",
    "ZONE_COUNT_BY_MODEL",
    "ZoneState",
    "async_discover",
    "async_validate_login",
    "extract_json_objects",
    "model_for_zone_count",
    "parse_bool01",
    "parse_indexed_map",
    "parse_stereo_mono",
    "topology_for_model",
    "volume_from_ha",
    "volume_to_ha",
]

__version__ = "0.2.0"

"""Errors raised by the Episode EA-RSP websocket client."""

from __future__ import annotations


class EpisodeError(Exception):
    """Base error for the Episode client."""


class EpisodeAuthError(EpisodeError):
    """Invalid credentials or login required after retry."""


class EpisodeDefaultPasswordError(EpisodeError):
    """Amp requires the default web-UI password to be changed (status 403)."""


class EpisodeVoltageTriggerError(EpisodeError):
    """Exception name kept for callers that still import it.

    The websocket client treats status 701 as standby and does not raise this.
    """


class EpisodeCommandError(EpisodeError):
    """Amp returned a non-success status."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

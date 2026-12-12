from dataclasses import dataclass


@dataclass(frozen=True)
class ChannelResponse:
    """Overall sensitivity of one recording channel."""

    sensor: str
    sensitivity: float
    units: str

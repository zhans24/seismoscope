from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from seismoscope.core.time import as_utc

MAX_STATIONS = 10


class EventInput(BaseModel):
    id: str = Field(min_length=1, max_length=255)
    time: datetime
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    magnitude: float | None = None
    magnitude_type: str | None = Field(default=None, max_length=16)
    depth_km: float | None = None
    place: str = Field(default="", max_length=512)

    @field_validator("time")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return as_utc(value)


class StationInput(BaseModel):
    network: str = Field(pattern=r"^[A-Za-z0-9]{1,8}$")
    station: str = Field(pattern=r"^[A-Za-z0-9]{1,8}$")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float | None = None
    site_name: str = Field(default="", max_length=255)


class AnalysisInput(BaseModel):
    event: EventInput
    stations: list[StationInput] = Field(min_length=1, max_length=MAX_STATIONS)
    channel: str = Field(default="BHZ", pattern=r"^[A-Z0-9?*]{3}$")
    seconds_before: int = Field(default=60, ge=10, le=600)
    seconds_after: int = Field(default=300, ge=30, le=1800)
    filter_low_hz: float = Field(default=0.5, gt=0, le=20)
    filter_high_hz: float = Field(default=8.0, gt=0, le=40)
    normalize: bool = False
    denoise: bool = False

    @model_validator(mode="after")
    def check_consistency(self) -> AnalysisInput:
        if self.filter_low_hz >= self.filter_high_hz:
            raise ValueError("filter_low_hz must be less than filter_high_hz")
        if len({(s.network, s.station) for s in self.stations}) != len(self.stations):
            raise ValueError("stations must be unique")
        return self

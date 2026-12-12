from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from seismoscope.core.time import as_utc

MAX_EVENTS = 5000


class EventQuery(BaseModel):
    """Catalogue filters. Region is either a bounding box or a circle around a place."""

    start: datetime = Field(description="Start of the period, ISO 8601; naive values are UTC")
    end: datetime = Field(description="End of the period, ISO 8601; naive values are UTC")
    min_magnitude: float | None = Field(default=None, ge=-2, le=10)
    max_magnitude: float | None = Field(default=None, ge=-2, le=10)
    min_depth_km: float | None = Field(default=None, ge=-100, le=1000)
    max_depth_km: float | None = Field(default=None, ge=-100, le=1000)
    min_latitude: float | None = Field(default=None, ge=-90, le=90)
    max_latitude: float | None = Field(default=None, ge=-90, le=90)
    min_longitude: float | None = Field(default=None, ge=-180, le=180)
    max_longitude: float | None = Field(default=None, ge=-180, le=540, description="May exceed 180 when the box crosses the antimeridian")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=20000)
    limit: int = Field(default=100, ge=1, le=MAX_EVENTS)

    @field_validator("start", "end")
    @classmethod
    def normalize_time(cls, value: datetime) -> datetime:
        return as_utc(value)

    @model_validator(mode="after")
    def check_ranges(self) -> EventQuery:
        if self.start >= self.end:
            raise ValueError("start must be earlier than end")
        for low, high, name in (
            (self.min_magnitude, self.max_magnitude, "magnitude"),
            (self.min_depth_km, self.max_depth_km, "depth"),
        ):
            if low is not None and high is not None and low > high:
                raise ValueError(f"minimum {name} must not exceed maximum {name}")
        box = (self.min_latitude, self.max_latitude, self.min_longitude, self.max_longitude)
        circle = (self.latitude, self.longitude, self.radius_km)
        if any(value is not None for value in box) and None in box:
            raise ValueError("all region bounds must be provided together")
        if any(value is not None for value in circle) and None in circle:
            raise ValueError("latitude, longitude and radius_km must be provided together")
        if None not in box and None not in circle:
            raise ValueError("use either region bounds or a circle, not both")
        if None not in box and (self.min_latitude >= self.max_latitude or self.min_longitude >= self.max_longitude):
            raise ValueError("region bounds are inverted")
        return self

    def to_fdsn(self) -> dict[str, str | int | float]:
        names = {
            "min_magnitude": "minmagnitude", "max_magnitude": "maxmagnitude",
            "min_depth_km": "mindepth", "max_depth_km": "maxdepth",
            "min_latitude": "minlatitude", "max_latitude": "maxlatitude",
            "min_longitude": "minlongitude", "max_longitude": "maxlongitude",
            "latitude": "latitude", "longitude": "longitude", "radius_km": "maxradiuskm", "limit": "limit",
        }
        params: dict[str, str | int | float] = {
            # USGS reads timestamps without an offset as UTC.
            "starttime": self.start.replace(tzinfo=None).isoformat(),
            "endtime": self.end.replace(tzinfo=None).isoformat(),
        }
        for field, parameter in names.items():
            value = getattr(self, field)
            if value is not None:
                params[parameter] = value
        # A USGS box may span the antimeridian only as -180..180 shifted by at most one turn.
        if self.max_longitude is not None and self.max_longitude > 360:
            params["minlongitude"] = self.min_longitude - 360
            params["maxlongitude"] = self.max_longitude - 360
        return params

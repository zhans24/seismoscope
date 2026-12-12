from datetime import datetime

from fastapi import APIRouter, Query, Response

from seismoscope.core.cache import cached_json
from seismoscope.core.config import settings
from seismoscope.core.time import as_utc
from seismoscope.stations.client import StationServiceUnavailable, recording_stations

router = APIRouter(prefix="/stations", tags=["stations"])


@router.get("/nearby")
async def nearby(
    response: Response,
    latitude: float = Query(ge=-90, le=90), longitude: float = Query(ge=-180, le=180),
    at: datetime = Query(), radius_km: int = Query(default=800, ge=10, le=20000),
    limit: int = Query(default=8, ge=1, le=60),
    channel: str = Query(default="BHZ", pattern=r"^[A-Z0-9]{3}$"),
) -> dict:
    """Stations around a point, whether an epicentre or a settlement, that have records for the given time."""
    moment = as_utc(at).replace(tzinfo=None)
    parameters = {
        "latitude": latitude, "longitude": longitude, "at": moment.isoformat(),
        "radius_km": radius_km, "limit": limit, "channel": channel,
    }
    items, response.headers["X-Cache"] = await cached_json(
        "recording-stations", parameters, lambda: recording_stations(latitude, longitude, moment, radius_km, limit, channel),
        fresh_ttl=settings.station_cache_ttl_seconds, stale_ttl=settings.stale_cache_ttl_seconds,
        stale_if=(StationServiceUnavailable,),
    )
    return {"source": "EarthScope FDSN Station", "count": len(items), "items": items}

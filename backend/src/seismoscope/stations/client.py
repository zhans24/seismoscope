"""EarthScope FDSN station service: where instruments stand and how sensitive they are."""
from __future__ import annotations

import asyncio
import io
import logging
from datetime import datetime, timedelta

import httpx
from obspy import read

from seismoscope.core.config import settings
from seismoscope.core.errors import UpstreamUnavailable
from seismoscope.core.geo import KM_PER_DEGREE, distance_km
from seismoscope.stations.instrument import ChannelResponse

logger = logging.getLogger(__name__)

PROBE_SECONDS = 10
MAX_CANDIDATES = 100


class StationServiceUnavailable(UpstreamUnavailable):
    code = "stations_unavailable"


async def _query(params: dict) -> list[list[str]]:
    url = f"{settings.earthscope_base_url}/fdsnws/station/1/query"
    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
            response = await client.get(url, params={**params, "format": "text", "nodata": 404})
            if response.status_code in (204, 404):
                return []
            response.raise_for_status()
    except httpx.HTTPError as error:
        raise StationServiceUnavailable("EarthScope station service is temporarily unavailable") from error
    return [line.split("|") for line in response.text.splitlines() if line and not line.startswith("#")]


async def nearby_stations(latitude: float, longitude: float, at: datetime, radius_km: int, limit: int, channel: str = "BHZ") -> list[dict]:
    rows = await _query({
        "latitude": latitude, "longitude": longitude, "maxradius": min(radius_km / KM_PER_DEGREE, 180),
        "starttime": at.isoformat(), "endtime": (at + timedelta(seconds=1)).isoformat(),
        "channel": channel, "level": "station", "includerestricted": "false",
    })
    stations: dict[tuple[str, str], dict] = {}
    for fields in rows:
        if len(fields) < 6:
            continue
        try:
            lat, lon, elevation = float(fields[2]), float(fields[3]), float(fields[4])
        except ValueError:
            continue
        # A station may be listed once per operating epoch.
        stations[(fields[0], fields[1])] = {
            "network": fields[0], "station": fields[1], "latitude": lat, "longitude": lon, "elevation_m": elevation,
            "site_name": fields[5], "distance_km": round(distance_km(latitude, longitude, lat, lon), 1),
        }
    return sorted(stations.values(), key=lambda item: item["distance_km"])[:limit]


async def recording_stations(latitude: float, longitude: float, at: datetime, radius_km: int, limit: int, channel: str = "BHZ") -> list[dict]:
    """Nearest stations whose records for this moment are really in the archive.

    EarthScope retired its availability service, so a short bulk request for all
    candidates stands in for it. If the probe fails, `has_data` is None.
    """
    candidates = await nearby_stations(latitude, longitude, at, radius_km, MAX_CANDIDATES, channel)
    if not candidates:
        return []
    recorded = await _probe_records(candidates, channel, at)
    if recorded is None:
        return [{**station, "has_data": None} for station in candidates[:limit]]
    return [{**station, "has_data": True} for station in candidates if (station["network"], station["station"]) in recorded][:limit]


async def _probe_records(stations: list[dict], channel: str, at: datetime) -> set[tuple[str, str]] | None:
    period = f"{at.isoformat()} {(at + timedelta(seconds=PROBE_SECONDS)).isoformat()}"
    body = "\n".join(["nodata=404", *(f"{item['network']} {item['station']} * {channel} {period}" for item in stations)])
    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=True) as client:
            response = await client.post(f"{settings.earthscope_base_url}/fdsnws/dataselect/1/query", content=body)
            if response.status_code in (204, 404):
                return set()
            response.raise_for_status()
        stream = await asyncio.to_thread(read, io.BytesIO(response.content), format="MSEED", headonly=True)
    except Exception as error:
        logger.warning("record probe failed: %s", error)
        return None
    return {(trace.stats.network, trace.stats.station) for trace in stream}


async def channel_responses(network: str, station: str, channel: str, at: datetime) -> dict[tuple[str, str], ChannelResponse]:
    """Sensitivities keyed by (location code, channel code) at the given moment."""
    rows = await _query({
        "network": network, "station": station, "channel": channel, "level": "channel",
        "starttime": at.isoformat(), "endtime": (at + timedelta(seconds=1)).isoformat(),
    })
    responses = {}
    for fields in rows:
        try:
            sensitivity = float(fields[11])
        except (IndexError, ValueError):
            continue
        if sensitivity > 0:
            responses[(fields[2].strip(), fields[3])] = ChannelResponse(sensor=fields[10], sensitivity=sensitivity, units=fields[13].strip().lower())
    return responses

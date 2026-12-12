"""Settlement lookup. Open-Meteo serves GeoNames data and answers in the requested language."""
from __future__ import annotations

import httpx

from seismoscope.core.config import settings
from seismoscope.core.errors import UpstreamUnavailable


LANGUAGES = ("ru", "en")


class PlaceSearchUnavailable(UpstreamUnavailable):
    code = "places_unavailable"


async def search_places(name: str, language: str, limit: int) -> list[dict]:
    """The service matches names only in the requested language, so the other one is tried when nothing is found."""
    for candidate in (language, *(code for code in LANGUAGES if code != language)):
        if items := await _request(name, candidate, limit):
            return items
    return []


async def _request(name: str, language: str, limit: int) -> list[dict]:
    params = {"name": name, "language": language, "count": limit, "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{settings.geocoding_base_url}/v1/search", params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise PlaceSearchUnavailable("place search is temporarily unavailable") from error
    return [
        {
            "id": item["id"], "name": item["name"], "region": item.get("admin1"), "country": item.get("country"),
            "latitude": item["latitude"], "longitude": item["longitude"], "population": item.get("population"),
        }
        for item in payload.get("results", [])
    ]

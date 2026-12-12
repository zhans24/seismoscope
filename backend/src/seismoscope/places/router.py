from typing import Literal

from fastapi import APIRouter, Query, Response

from seismoscope.core.cache import cached_json
from seismoscope.core.config import settings
from seismoscope.places.client import PlaceSearchUnavailable, search_places

router = APIRouter(prefix="/places", tags=["places"])


@router.get("")
async def places(
    response: Response,
    query: str = Query(min_length=2, max_length=80),
    language: Literal["ru", "en"] = "ru",
    limit: int = Query(default=6, ge=1, le=10),
) -> dict:
    """Find a settlement to use as the centre of a region."""
    name = " ".join(query.split())
    items, response.headers["X-Cache"] = await cached_json(
        "places", {"name": name.casefold(), "language": language, "limit": limit}, lambda: search_places(name, language, limit),
        fresh_ttl=settings.place_cache_ttl_seconds, stale_ttl=settings.stale_cache_ttl_seconds, stale_if=(PlaceSearchUnavailable,),
    )
    return {"source": "Open-Meteo / GeoNames", "items": items}

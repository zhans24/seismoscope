from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from seismoscope.catalogue.schemas import EventQuery
from seismoscope.catalogue.statistics import describe_catalogue
from seismoscope.catalogue.usgs import CatalogueUnavailable, EventCatalogueClient
from seismoscope.core.cache import CacheStatus, cached_json
from seismoscope.core.config import settings


def _fresh_ttl(end: datetime) -> int:
    is_historical = end < datetime.now(timezone.utc) - timedelta(days=1)
    return settings.historical_event_cache_ttl_seconds if is_historical else settings.event_cache_ttl_seconds


async def search_events(query: EventQuery) -> tuple[dict, CacheStatus]:
    return await cached_json(
        "events", query.model_dump(mode="json"), lambda: EventCatalogueClient().search_events(query),
        fresh_ttl=_fresh_ttl(query.end), stale_ttl=settings.stale_cache_ttl_seconds, stale_if=(CatalogueUnavailable,),
    )


async def get_event(event_id: str) -> tuple[dict, CacheStatus]:
    return await cached_json(
        "event", {"id": event_id}, lambda: EventCatalogueClient().get_event(event_id),
        fresh_ttl=settings.station_cache_ttl_seconds, stale_ttl=settings.stale_cache_ttl_seconds, stale_if=(CatalogueUnavailable,),
    )


async def catalogue_statistics(query: EventQuery) -> tuple[dict, CacheStatus]:
    async def build() -> dict:
        result, _ = await search_events(query)
        statistics = await asyncio.to_thread(describe_catalogue, result["items"], query.start, query.end)
        return {"source": result["source"], "truncated": len(result["items"]) >= query.limit, **statistics}

    return await cached_json(
        "event-statistics", query.model_dump(mode="json"), build,
        fresh_ttl=_fresh_ttl(query.end), stale_ttl=settings.stale_cache_ttl_seconds, stale_if=(CatalogueUnavailable,),
    )

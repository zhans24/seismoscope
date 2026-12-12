from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx

from seismoscope.catalogue.schemas import EventQuery
from seismoscope.core.config import settings
from seismoscope.core.errors import NotFound, UpstreamUnavailable


class CatalogueUnavailable(UpstreamUnavailable):
    code = "catalogue_unavailable"


class EventNotFound(NotFound):
    code = "event_not_found"


class EventCatalogueClient:
    """Boundary around the selected global event catalogue."""

    _RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

    _RESOURCE = "/fdsnws/event/1/query"

    async def search_events(self, query: EventQuery) -> dict:
        url = f"{settings.usgs_event_base_url}{self._RESOURCE}"
        payload = await self._request_payload(url, {"format": "geojson", "orderby": "time", **query.to_fdsn()})
        return {
            "source": "USGS FDSN Event API",
            "items": [self._to_event(feature) for feature in payload.get("features", []) if self._is_located(feature)],
        }

    async def get_event(self, event_id: str) -> dict:
        url = f"{settings.usgs_event_base_url}{self._RESOURCE}"
        payload = await self._request_payload(url, {"format": "geojson", "eventid": event_id}, missing_statuses={204, 400, 404})
        if not payload.get("geometry"):
            raise EventNotFound("event is absent from the USGS catalogue")
        return self._to_event(payload)

    async def _request_payload(self, url: str, params: dict[str, str | int | float], *, missing_statuses: frozenset[int] | set[int] = frozenset({204})) -> dict:
        """Fetch the public catalogue, retrying only transient upstream failures."""
        error: Exception | None = None
        headers = {"User-Agent": "SeismoScope/0.1 (seismic catalogue research application)"}
        try:
            async with asyncio.timeout(42):
                async with httpx.AsyncClient(timeout=httpx.Timeout(28.0, connect=5.0), follow_redirects=True, headers=headers) as client:
                    for attempt in range(2):
                        try:
                            response = await client.get(url, params=params)
                            if response.status_code in missing_statuses:
                                return {"features": []}
                            response.raise_for_status()
                            payload = response.json()
                            if not isinstance(payload, dict):
                                raise ValueError("USGS returned an unexpected response")
                            return payload
                        except httpx.HTTPStatusError as caught:
                            if caught.response.status_code not in self._RETRYABLE_STATUS_CODES:
                                raise CatalogueUnavailable(str(caught)) from caught
                            error = caught
                        except (httpx.RequestError, ValueError) as caught:
                            error = caught

                        if attempt == 0:
                            await asyncio.sleep(0.5)
        except TimeoutError as caught:
            raise CatalogueUnavailable("USGS catalogue request timed out") from caught

        raise CatalogueUnavailable(str(error or "USGS catalogue request failed")) from error

    @staticmethod
    def _is_located(feature: dict) -> bool:
        coordinates = (feature.get("geometry") or {}).get("coordinates") or []
        return len(coordinates) >= 2 and None not in coordinates[:2] and (feature.get("properties") or {}).get("time") is not None

    @staticmethod
    def _to_event(feature: dict) -> dict:
        properties = feature.get("properties", {})
        coordinates = feature.get("geometry", {}).get("coordinates", [None, None, None])
        return {
            "id": feature.get("id"),
            "time": datetime.fromtimestamp(properties["time"] / 1000, tz=timezone.utc).isoformat(),
            "place": properties.get("place") or "",
            "magnitude": properties.get("mag"),
            "magnitude_type": properties.get("magType"),
            "depth_km": coordinates[2] if len(coordinates) > 2 else None,
            "longitude": coordinates[0],
            "latitude": coordinates[1],
            "url": properties.get("url"),
        }

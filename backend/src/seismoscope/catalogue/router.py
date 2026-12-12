from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from seismoscope.catalogue import service
from seismoscope.catalogue.schemas import EventQuery

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
async def search_events(query: Annotated[EventQuery, Query()], response: Response) -> dict:
    """Search the USGS event catalogue by time, magnitude, depth and region."""
    result, response.headers["X-Cache"] = await service.search_events(query)
    return {"source": result["source"], "count": len(result["items"]), "truncated": len(result["items"]) >= query.limit, "items": result["items"]}


@router.get("/statistics")
async def catalogue_statistics(query: Annotated[EventQuery, Query()], response: Response) -> dict:
    """Distributions, Gutenberg-Richter fit, spatial clusters and unusual events."""
    result, response.headers["X-Cache"] = await service.catalogue_statistics(query)
    return result


@router.get("/{event_id}")
async def get_event(event_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$")], response: Response) -> dict:
    result, response.headers["X-Cache"] = await service.get_event(event_id)
    return result

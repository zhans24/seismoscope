from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(prefix="/layers", tags=["map layers"])

# The boundaries do not change, so they ship with the application instead of being requested from a remote service.
PLATE_BOUNDARIES = Path(__file__).with_name("plate_boundaries.json")


@router.get("/plate-boundaries")
async def plate_boundaries() -> FileResponse:
    """Plate boundaries of the PB2002 model grouped into convergent, divergent and transform."""
    return FileResponse(PLATE_BOUNDARIES, media_type="application/json", headers={"Cache-Control": "public, max-age=86400"})

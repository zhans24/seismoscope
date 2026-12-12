from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from seismoscope.analysis import service
from seismoscope.analysis.schemas import AnalysisInput
from seismoscope.core.database import get_session

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.post("", status_code=202)
async def create_analysis(body: AnalysisInput, session: AsyncSession = Depends(get_session)) -> dict:
    """Queue download and processing of the event records from the chosen stations."""
    return await service.create_analysis(session, body)


@router.get("")
async def list_analyses(limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), session: AsyncSession = Depends(get_session)) -> dict:
    return await service.list_analyses(session, limit, offset)


@router.get("/statistics")
async def measurement_statistics(response: Response, session: AsyncSession = Depends(get_session)) -> dict:
    """Attenuation model, station bias and unusual records over all stored results."""
    result, response.headers["X-Cache"] = await service.measurement_statistics(session)
    return result


@router.get("/{job_id}")
async def get_analysis(job_id: UUID, session: AsyncSession = Depends(get_session)) -> dict:
    return await service.get_analysis(session, job_id)


@router.get("/{job_id}/export.csv")
async def export_csv(job_id: UUID, session: AsyncSession = Depends(get_session)) -> Response:
    content = await service.export_csv(session, job_id)
    return Response(content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="seismoscope-{job_id}.csv"'})


@router.get("/{job_id}/waveforms/{waveform_id}/original")
async def download_original(job_id: UUID, waveform_id: UUID, session: AsyncSession = Depends(get_session)) -> FileResponse:
    path, name = await service.get_original(session, job_id, waveform_id)
    return FileResponse(path, media_type="application/vnd.fdsn.mseed", filename=name)

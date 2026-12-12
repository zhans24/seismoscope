"""Use cases behind the analysis endpoints."""
from __future__ import annotations

import asyncio
import csv
import io
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from seismoscope.analysis import repository
from seismoscope.analysis.models import ProcessingJob
from seismoscope.analysis.schemas import AnalysisInput
from seismoscope.analysis.statistics import describe_measurements
from seismoscope.analysis.waveforms import original_path
from seismoscope.core.cache import CacheStatus, cached_json
from seismoscope.core.config import settings
from seismoscope.core.errors import NotFound

MAX_MEASUREMENTS = 5000
CSV_METRICS = (
    "distance_km", "azimuth_deg", "unit", "peak_amplitude", "peak_time_seconds", "rms", "noise_rms", "snr_db", "arrival_from_origin_seconds",
    "predicted_p_seconds", "predicted_s_seconds", "p_residual_seconds", "dominant_frequency_hz", "spectral_centroid_hz",
    "significant_duration_seconds", "duration_seconds", "gap_seconds",
)


class AnalysisNotFound(NotFound):
    code = "analysis_not_found"


class RecordNotFound(NotFound):
    code = "record_not_found"


async def create_analysis(session: AsyncSession, body: AnalysisInput) -> dict:
    event = await repository.get_or_create_event(session, body.event)
    stations = [await repository.get_or_create_station(session, item) for item in body.stations]
    job = await repository.add_job(session, {
        "event_id": str(event.id), "station_ids": [str(station.id) for station in stations], "options": body.model_dump(mode="json"),
    })
    await session.commit()
    return {"id": str(job.id), "status": job.status}


async def list_analyses(session: AsyncSession, limit: int, offset: int) -> dict:
    jobs, total = await repository.list_jobs(session, limit, offset)
    items = []
    for job in jobs:
        options = job.payload.get("options", {})
        items.append({
            "id": str(job.id), "status": job.status, "created_at": job.created_at.isoformat(), "event": options.get("event"),
            "stations": [f"{s['network']}.{s['station']}" for s in options.get("stations", [])],
            "available": len(job.payload.get("waveform_ids", [])),
        })
    return {"total": total, "items": items}


async def get_analysis(session: AsyncSession, job_id: UUID) -> dict:
    job = await _require_job(session, job_id)
    traces = [
        {
            "waveform_id": str(waveform.id), "station": f"{station.network_code}.{station.station_code}",
            "site_name": station.station_metadata.get("site_name", ""), "latitude": station.latitude, "longitude": station.longitude,
            "channel": waveform.channel_code, "sample_rate_hz": waveform.sample_rate_hz, "start_time": waveform.start_time.isoformat(),
            "parameters": result.parameters, "metrics": result.metrics, "series": result.series, "checksum_sha256": waveform.checksum_sha256,
        }
        for waveform, station, result in await repository.get_results(session, _waveform_ids(job))
    ]
    traces.sort(key=lambda trace: trace["metrics"].get("distance_km") or 0)
    return {
        "id": str(job.id), "status": job.status, "created_at": job.created_at.isoformat(), "attempts": job.attempts, "error": job.last_error,
        "options": job.payload.get("options"), "station_results": job.payload.get("station_results", []),
        "comparison": job.payload.get("comparison"), "traces": traces,
    }


async def export_csv(session: AsyncSession, job_id: UUID) -> str:
    analysis = await get_analysis(session, job_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["event_id", "station", "channel", "latitude", "longitude", "start_time", "sample_rate_hz", *CSV_METRICS, "checksum_sha256"])
    for trace in analysis["traces"]:
        writer.writerow([
            analysis["options"]["event"]["id"], trace["station"], trace["channel"], trace["latitude"], trace["longitude"], trace["start_time"],
            trace["sample_rate_hz"], *(trace["metrics"].get(name) for name in CSV_METRICS), trace["checksum_sha256"],
        ])
    return buffer.getvalue()


async def get_original(session: AsyncSession, job_id: UUID, waveform_id: UUID) -> tuple[Path, str]:
    """Path to the untouched MiniSEED file and a readable download name."""
    job = await _require_job(session, job_id)
    if waveform_id in _waveform_ids(job):
        for waveform, station, _ in await repository.get_results(session, [waveform_id]):
            if path := original_path(waveform.storage_key):
                return path, f"{station.network_code}.{station.station_code}.{waveform.channel_code}.mseed"
    raise RecordNotFound("original record is not stored")


async def measurement_statistics(session: AsyncSession) -> tuple[dict, CacheStatus]:
    async def build() -> dict:
        records = await repository.get_measurements(session, MAX_MEASUREMENTS)
        return await asyncio.to_thread(describe_measurements, records)

    return await cached_json("analysis-statistics", {}, build, fresh_ttl=settings.statistics_cache_ttl_seconds, stale_ttl=settings.statistics_cache_ttl_seconds, stale_if=())


async def _require_job(session: AsyncSession, job_id: UUID) -> ProcessingJob:
    job = await repository.get_job(session, job_id)
    if job is None:
        raise AnalysisNotFound("analysis not found")
    return job


def _waveform_ids(job: ProcessingJob) -> list[UUID]:
    return [UUID(value) for value in job.payload.get("waveform_ids", [])]

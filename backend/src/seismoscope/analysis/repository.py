"""All SQL of the analysis feature lives here."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from seismoscope.analysis.models import (
    AnalysisResult,
    Event,
    JobStatus,
    ProcessingJob,
    Station,
    Waveform,
)
from seismoscope.analysis.schemas import EventInput, StationInput

JOB_TYPE = "waveform_analysis"
EVENT_SOURCE = "USGS"


async def get_or_create_event(session: AsyncSession, data: EventInput) -> Event:
    event = await session.scalar(select(Event).where(Event.source == EVENT_SOURCE, Event.source_event_id == data.id))
    if event is None:
        event = Event(
            source=EVENT_SOURCE, source_event_id=data.id, occurred_at=data.time, latitude=data.latitude, longitude=data.longitude,
            magnitude=data.magnitude, magnitude_type=data.magnitude_type, depth_km=data.depth_km, place=data.place, raw_payload=data.model_dump(mode="json"),
        )
        session.add(event)
        await session.flush()
    return event


async def get_or_create_station(session: AsyncSession, data: StationInput) -> Station:
    station = await session.scalar(select(Station).where(Station.network_code == data.network, Station.station_code == data.station))
    if station is None:
        station = Station(
            network_code=data.network, station_code=data.station, latitude=data.latitude, longitude=data.longitude,
            elevation_m=data.elevation_m, station_metadata={"site_name": data.site_name},
        )
        session.add(station)
        await session.flush()
    return station


async def add_job(session: AsyncSession, payload: dict) -> ProcessingJob:
    job = ProcessingJob(job_type=JOB_TYPE, status=JobStatus.PENDING, payload=payload, attempts=0)
    session.add(job)
    await session.flush()
    return job


async def get_job(session: AsyncSession, job_id: UUID) -> ProcessingJob | None:
    return await session.scalar(select(ProcessingJob).where(ProcessingJob.id == job_id, ProcessingJob.job_type == JOB_TYPE))


async def list_jobs(session: AsyncSession, limit: int, offset: int) -> tuple[Sequence[ProcessingJob], int]:
    condition = ProcessingJob.job_type == JOB_TYPE
    jobs = (await session.scalars(select(ProcessingJob).where(condition).order_by(ProcessingJob.created_at.desc()).limit(limit).offset(offset))).all()
    total = await session.scalar(select(func.count()).select_from(ProcessingJob).where(condition))
    return jobs, total or 0


async def claim_job(session: AsyncSession, now: datetime, stale_after: timedelta) -> UUID | None:
    """Take the oldest pending job; jobs abandoned by a dead worker are marked failed."""
    await session.execute(
        update(ProcessingJob)
        .where(ProcessingJob.job_type == JOB_TYPE, ProcessingJob.status == JobStatus.RUNNING, ProcessingJob.locked_at < now - stale_after)
        .values(status=JobStatus.FAILED, locked_at=None, last_error="Worker stopped before analysis completed")
    )
    job = await session.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.job_type == JOB_TYPE, ProcessingJob.status == JobStatus.PENDING, ProcessingJob.available_at <= now)
        .order_by(ProcessingJob.created_at).with_for_update(skip_locked=True).limit(1)
    )
    if job is None:
        return None
    job.status, job.locked_at, job.attempts = JobStatus.RUNNING, now, job.attempts + 1
    return job.id


async def get_stations(session: AsyncSession, ids: list[UUID]) -> list[Station]:
    found = {station.id: station for station in await session.scalars(select(Station).where(Station.id.in_(ids)))}
    return [found[value] for value in ids if value in found]


async def add_result(session: AsyncSession, waveform: Waveform, *, parameters: dict, metrics: dict, series: dict) -> None:
    session.add(waveform)
    await session.flush()
    session.add(AnalysisResult(waveform_id=waveform.id, parameters=parameters, metrics=metrics, series=series))


async def get_results(session: AsyncSession, waveform_ids: list[UUID]) -> Sequence[tuple[Waveform, Station, AnalysisResult]]:
    if not waveform_ids:
        return []
    statement = (
        select(Waveform, Station, AnalysisResult)
        .join(Station, Waveform.station_id == Station.id)
        .join(AnalysisResult, AnalysisResult.waveform_id == Waveform.id)
        .where(Waveform.id.in_(waveform_ids))
    )
    return (await session.execute(statement)).tuples().all()


async def get_measurements(session: AsyncSession, limit: int) -> list[dict]:
    """Latest result per event, station and channel, without the bulky series."""
    statement = (
        select(
            Event.source_event_id, Event.magnitude, Event.depth_km, Event.place, Station.network_code, Station.station_code,
            AnalysisResult.metrics,
        )
        .join(Waveform, AnalysisResult.waveform_id == Waveform.id)
        .join(Station, Waveform.station_id == Station.id)
        .join(Event, Waveform.event_id == Event.id)
        .distinct(Waveform.event_id, Waveform.station_id, Waveform.channel_code)
        .order_by(Waveform.event_id, Waveform.station_id, Waveform.channel_code, AnalysisResult.created_at.desc())
        .limit(limit)
    )
    return [
        {"event_id": row[0], "magnitude": row[1], "depth_km": row[2], "place": row[3], "station": f"{row[4]}.{row[5]}", "metrics": row[6]}
        for row in (await session.execute(statement)).all()
    ]

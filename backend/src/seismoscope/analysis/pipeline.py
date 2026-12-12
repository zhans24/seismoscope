"""Background use case: fetch records of one event, measure them, compare stations, store everything."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from seismoscope.analysis import repository
from seismoscope.analysis.models import Event, JobStatus, Station, Waveform
from seismoscope.analysis.signals.comparison import StationRecord, compare
from seismoscope.analysis.signals.features import (
    ARRIVAL_METHOD,
    envelope_per_second,
    measure,
)
from seismoscope.analysis.signals.processing import ProcessingOptions, preview, process
from seismoscope.analysis.signals.travel_times import first_arrivals
from seismoscope.analysis.waveforms import (
    WaveformNotFound,
    download_waveform,
    save_original,
)
from seismoscope.core.database import SessionLocal
from seismoscope.core.errors import AppError
from seismoscope.core.geo import azimuth_deg, distance_km
from seismoscope.stations.client import StationServiceUnavailable, channel_responses
from seismoscope.stations.instrument import ChannelResponse

logger = logging.getLogger(__name__)

PARALLEL_DOWNLOADS = 4


@dataclass
class Download:
    data: bytes
    responses: dict[tuple[str, str], ChannelResponse]


async def run_analysis(job_id: UUID) -> None:
    async with SessionLocal() as session:
        job = await repository.get_job(session, job_id)
        options = job.payload["options"]
        event = await session.get(Event, UUID(job.payload["event_id"]))
        stations = await repository.get_stations(session, [UUID(value) for value in job.payload["station_ids"]])
        # Loaded objects stay usable without holding a connection during the downloads.
        session.expunge_all()

    downloads = await _download_all(stations, options, event.occurred_at)
    records: list[StationRecord] = []
    waveform_ids: list[str] = []
    station_results: list[dict] = []
    for station, outcome in zip(stations, downloads, strict=True):
        code = f"{station.network_code}.{station.station_code}"
        try:
            if isinstance(outcome, Exception):
                raise outcome
            record, waveform_id = await _analyse_station(event, station, code, outcome, options)
            records.append(record)
            waveform_ids.append(waveform_id)
            station_results.append({"station": code, "status": "available"})
        except WaveformNotFound as error:
            station_results.append({"station": code, "status": "no_data", "code": error.code, "message": str(error)})
        except AppError as error:
            logger.warning("station %s rejected: %s", code, error)
            station_results.append({"station": code, "status": "error", "code": error.code, "message": str(error)})
        except Exception:
            logger.exception("station %s failed", code)
            station_results.append({"station": code, "status": "error", "code": "internal_error", "message": "unexpected processing error"})

    comparison = await asyncio.to_thread(compare, records) if records else None
    failures = [f"{item['station']}: {item['message']}" for item in station_results if item["status"] != "available"]
    async with SessionLocal() as session:
        job = await repository.get_job(session, job_id)
        job.payload = {**job.payload, "waveform_ids": waveform_ids, "station_results": station_results, "comparison": comparison}
        job.status = JobStatus.SUCCEEDED if records else JobStatus.FAILED
        job.last_error = "; ".join(failures)[:4000] or None
        job.locked_at = None
        await session.commit()


async def mark_failed(job_id: UUID, reason: str) -> None:
    async with SessionLocal() as session:
        job = await repository.get_job(session, job_id)
        if job is not None:
            job.status, job.locked_at, job.last_error = JobStatus.FAILED, None, reason
            await session.commit()


async def _download_all(stations: list[Station], options: dict, origin_time: datetime) -> list[Download | BaseException]:
    limiter = asyncio.Semaphore(PARALLEL_DOWNLOADS)
    start = origin_time - timedelta(seconds=options["seconds_before"])
    end = origin_time + timedelta(seconds=options["seconds_after"])

    async def fetch(station: Station) -> Download:
        async with limiter:
            data = await download_waveform(station.network_code, station.station_code, options["channel"], start, end)
            try:
                responses = await channel_responses(station.network_code, station.station_code, options["channel"], origin_time.replace(tzinfo=None))
            except StationServiceUnavailable:
                logger.warning("no instrument response for %s.%s, amplitudes stay in counts", station.network_code, station.station_code)
                responses = {}
            return Download(data, responses)

    return await asyncio.gather(*(fetch(station) for station in stations), return_exceptions=True)


async def _analyse_station(event: Event, station: Station, code: str, download: Download, options: dict) -> tuple[StationRecord, str]:
    processing = ProcessingOptions(
        filter_low_hz=options["filter_low_hz"], filter_high_hz=options["filter_high_hz"],
        normalize=options["normalize"], denoise=options.get("denoise", False),
    )
    trace, metrics, series = await asyncio.to_thread(_measure_station, event, station, download, processing)
    key, checksum = await asyncio.to_thread(save_original, download.data, str(event.id), str(station.id))
    waveform = Waveform(
        event_id=event.id, station_id=station.id, channel_code=trace.channel, start_time=trace.start, end_time=trace.end,
        sample_rate_hz=trace.sample_rate_hz, storage_key=key, checksum_sha256=checksum, source="EarthScope",
    )
    async with SessionLocal() as session:
        await repository.add_result(session, waveform, parameters={**trace.parameters, "arrival_method": ARRIVAL_METHOD}, metrics=metrics, series=series)
        await session.commit()
    return StationRecord(code, metrics["distance_km"], trace, metrics), str(waveform.id)


def _measure_station(event: Event, station: Station, download: Download, options: ProcessingOptions):
    trace = process(download.data, event.occurred_at, options, download.responses)
    distance = distance_km(event.latitude, event.longitude, station.latitude, station.longitude)
    predicted = first_arrivals(distance, event.depth_km)
    metrics = measure(trace, predicted["p"])
    arrival = metrics["arrival_from_origin_seconds"]
    metrics |= {
        "distance_km": round(distance, 1), "azimuth_deg": round(azimuth_deg(event.latitude, event.longitude, station.latitude, station.longitude), 1),
        "predicted_p_seconds": predicted["p"], "predicted_s_seconds": predicted["s"],
        "p_residual_seconds": round(arrival - predicted["p"], 2) if arrival is not None and predicted["p"] is not None else None,
    }
    peak = metrics["peak_amplitude"]
    display = trace.display / peak if options.normalize and peak else trace.display
    values, step = preview(display, trace.sample_rate_hz)
    series = {"step_seconds": step, "values": values, "normalized": options.normalize, "envelope": envelope_per_second(trace)}
    return trace, metrics, series

"""Original MiniSEED records: download from EarthScope and storage on disk."""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import httpx

from seismoscope.core.config import settings
from seismoscope.core.errors import UpstreamUnavailable

MAX_RECORD_BYTES = 30_000_000


class WaveformUnavailable(UpstreamUnavailable):
    code = "waveform_unavailable"


class WaveformNotFound(WaveformUnavailable):
    """The archive has no samples for this channel and time window."""

    code = "no_data"


async def download_waveform(network: str, station: str, channel: str, start: datetime, end: datetime) -> bytes:
    params = {
        "net": network, "sta": station, "loc": "*", "cha": channel,
        "start": start.replace(tzinfo=None).isoformat(), "end": end.replace(tzinfo=None).isoformat(),
        "format": "miniseed", "nodata": 404,
    }
    url = f"{settings.earthscope_base_url}/fdsnws/dataselect/1/query"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15), follow_redirects=True) as client:
            response = await client.get(url, params=params)
            if response.status_code in (204, 404):
                raise WaveformNotFound("EarthScope has no record for this interval")
            response.raise_for_status()
    except httpx.HTTPStatusError as error:
        raise WaveformUnavailable(f"EarthScope returned HTTP {error.response.status_code}") from error
    except httpx.RequestError as error:
        raise WaveformUnavailable("could not connect to EarthScope") from error
    if len(response.content) > MAX_RECORD_BYTES:
        raise WaveformUnavailable("the record exceeds the 30 MB limit", code="waveform_too_large")
    return response.content


def save_original(data: bytes, event_id: str, station_id: str) -> tuple[str, str]:
    """Write the untouched record atomically; return its storage key and checksum."""
    root = Path(settings.waveform_storage_path)
    key = f"{event_id}/{station_id}-{uuid4().hex}.mseed"
    target = root / key
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_bytes(data)
    temporary.replace(target)
    return key, hashlib.sha256(data).hexdigest()


def original_path(storage_key: str) -> Path | None:
    root = Path(settings.waveform_storage_path).resolve()
    path = (root / storage_key).resolve()
    return path if path.is_relative_to(root) and path.is_file() else None

"""From raw MiniSEED to a clean, physically scaled time series."""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np
from obspy import Stream, Trace, read
from scipy import signal as dsp

from seismoscope.core.errors import AppError
from seismoscope.stations.instrument import ChannelResponse

TAPER_SHARE = 0.05
MAX_TAPER_SECONDS = 15.0
MIN_SAMPLES = 100
VELOCITY_UNIT = "um/s"
COUNTS_UNIT = "counts"


class SignalError(AppError):
    """The record exists but cannot be analysed with the chosen parameters."""

    code = "signal_unusable"


@dataclass(frozen=True)
class ProcessingOptions:
    filter_low_hz: float
    filter_high_hz: float
    normalize: bool = False
    denoise: bool = False


@dataclass
class ProcessedTrace:
    values: np.ndarray  # band-passed signal, the basis of every measurement
    causal: np.ndarray  # one-pass filter: no ringing ahead of an onset, used only to pick arrivals
    display: np.ndarray  # the same signal after the optional noise suppression
    sample_rate_hz: float
    start: datetime
    channel: str
    location: str
    unit: str
    gap_seconds: float
    noise_range: tuple[int, int] | None  # sample range before the origin time
    origin_index: int
    parameters: dict = field(default_factory=dict)

    @property
    def duration_seconds(self) -> float:
        return len(self.values) / self.sample_rate_hz

    @property
    def end(self) -> datetime:
        return self.start + timedelta(seconds=self.duration_seconds)

    @property
    def start_offset(self) -> float:
        """Seconds from the first sample to the origin time."""
        return self.origin_index / self.sample_rate_hz


def process(data: bytes, origin_time: datetime, options: ProcessingOptions, responses: dict[tuple[str, str], ChannelResponse] | None = None) -> ProcessedTrace:
    trace, gap_seconds = _select_trace(read(io.BytesIO(data), format="MSEED"))
    sample_rate = float(trace.stats.sampling_rate)
    if trace.stats.npts < MIN_SAMPLES:
        raise SignalError("waveform is too short", code="signal_too_short")
    if options.filter_high_hz >= sample_rate / 2:
        raise SignalError(f"filter high cutoff must be below the Nyquist frequency ({sample_rate / 2:.2f} Hz)", code="filter_above_nyquist")

    trace.detrend("demean")
    trace.detrend("linear")
    trace.taper(max_percentage=TAPER_SHARE, max_length=MAX_TAPER_SECONDS)
    band = {"freqmin": options.filter_low_hz, "freqmax": options.filter_high_hz, "corners": 4}
    causal = np.asarray(trace.copy().filter("bandpass", **band, zerophase=False).data, dtype=np.float64)
    trace.filter("bandpass", **band, zerophase=True)
    values = np.asarray(trace.data, dtype=np.float64)

    response = (responses or {}).get((trace.stats.location.strip(), trace.stats.channel))
    unit = COUNTS_UNIT
    if response and response.units == "m/s":
        values = values / response.sensitivity * 1e6
        unit = VELOCITY_UNIT

    start = trace.stats.starttime.datetime.replace(tzinfo=timezone.utc)
    origin_index = round((origin_time - start).total_seconds() * sample_rate)
    noise_range = _noise_range(len(values), origin_index, sample_rate)
    denoised = options.denoise and noise_range is not None
    return ProcessedTrace(
        values=values, causal=causal, display=suppress_noise(values, sample_rate, noise_range) if denoised else values,
        sample_rate_hz=sample_rate, start=start, channel=trace.stats.channel, location=trace.stats.location.strip(),
        unit=unit, gap_seconds=gap_seconds, noise_range=noise_range, origin_index=origin_index,
        parameters={
            "detrend": "demean+linear", "taper": TAPER_SHARE, "filter": "bandpass, 4 corners, zero phase",
            "low_hz": options.filter_low_hz, "high_hz": options.filter_high_hz, "normalize": options.normalize,
            "denoise": "spectral gating" if denoised else None, "unit": unit,
            "sensitivity": response.sensitivity if response else None, "sensor": response.sensor if response else None,
        },
    )


def _select_trace(stream: Stream) -> tuple[Trace, float]:
    """Join segments of each channel and keep the most complete one, vertical component first."""
    if not stream:
        raise SignalError("empty MiniSEED stream", code="signal_too_short")
    gaps: dict[str, float] = {}
    for gap in stream.get_gaps():
        key = ".".join(gap[:4])
        gaps[key] = gaps.get(key, 0.0) + max(0.0, gap[6])
    for trace in stream:
        trace.data = trace.data.astype(np.float64)
    stream.merge(method=1, fill_value="interpolate")
    trace = max(stream, key=lambda item: (
        item.stats.channel.endswith("Z"),
        round((item.stats.endtime - item.stats.starttime) - gaps.get(item.id, 0.0)),
        item.stats.sampling_rate,
    ))
    return trace.copy(), round(gaps.get(trace.id, 0.0), 2)


def _noise_range(samples: int, origin_index: int, sample_rate: float) -> tuple[int, int] | None:
    first = int(min(samples * TAPER_SHARE, MAX_TAPER_SECONDS * sample_rate))
    last = min(origin_index, samples)
    return (first, last) if last - first >= 3 * sample_rate else None


def suppress_noise(values: np.ndarray, sample_rate: float, noise_range: tuple[int, int]) -> np.ndarray:
    """Attenuate time-frequency cells that do not rise above the pre-event noise level."""
    window = min(int(2 * sample_rate), noise_range[1] - noise_range[0])
    _, _, spectrum = dsp.stft(values, sample_rate, nperseg=window)
    _, _, noise = dsp.stft(values[noise_range[0]:noise_range[1]], sample_rate, nperseg=window, boundary=None, padded=False)
    noise_power = np.mean(np.abs(noise) ** 2, axis=1, keepdims=True)
    power = np.abs(spectrum) ** 2
    gain = np.clip(1 - 2.5 * noise_power / np.maximum(power, np.finfo(float).tiny), 0.05, 1.0)
    _, restored = dsp.istft(spectrum * gain, sample_rate, nperseg=window)
    return np.resize(restored, len(values)) if len(restored) >= len(values) else np.pad(restored, (0, len(values) - len(restored)))


def preview(values: np.ndarray, sample_rate: float, max_bins: int = 900) -> tuple[list[float], float]:
    """Min/max decimation: keeps every peak visible, unlike picking each n-th sample."""
    if len(values) <= max_bins * 2:
        return [_round(value) for value in values], 1 / sample_rate
    size = int(np.ceil(len(values) / max_bins))
    bins = len(values) // size
    blocks = values[: bins * size].reshape(bins, size)
    low_first = blocks.argmin(axis=1) < blocks.argmax(axis=1)
    low, high = blocks.min(axis=1), blocks.max(axis=1)
    pairs = np.column_stack([np.where(low_first, low, high), np.where(low_first, high, low)])
    return [_round(value) for value in pairs.ravel()], size / 2 / sample_rate


def _round(value: float) -> float:
    return float(f"{value:.5g}")

"""Measurements taken from one processed record."""
from __future__ import annotations

import math

import numpy as np
from obspy.signal.filter import envelope
from obspy.signal.trigger import recursive_sta_lta

from seismoscope.analysis.signals.processing import VELOCITY_UNIT, ProcessedTrace

STA_SECONDS = 1.0
LTA_SECONDS = 15.0
TRIGGER_RATIO = 4.0
SEARCH_BEFORE_PREDICTED = 15.0
SEARCH_AFTER_PREDICTED = 30.0
LOW_SNR_DB = 6.0
ARRIVAL_METHOD = "recursive STA/LTA (1 s / 15 s, ratio 4)"


def measure(trace: ProcessedTrace, predicted_p: float | None) -> dict:
    """Every value is relative to the origin time of the event, in seconds, unless named otherwise."""
    values, rate = trace.values, trace.sample_rate_hz
    origin = min(max(trace.origin_index, 0), len(values))
    signal = values[origin:]
    metrics = {
        "unit": trace.unit, "duration_seconds": round(trace.duration_seconds, 2), "sample_count": len(values), "gap_seconds": trace.gap_seconds,
        "peak_amplitude": None, "peak_time_seconds": None, "rms": None, "noise_rms": None, "snr_db": None,
        "arrival_from_origin_seconds": pick_arrival(trace, predicted_p),
        "dominant_frequency_hz": None, "spectral_centroid_hz": None, "significant_duration_seconds": None,
    }
    if trace.noise_range:
        metrics["noise_rms"] = _significant(_rms(values[slice(*trace.noise_range)]))
    if len(signal) < rate:
        return metrics
    peak_index = int(np.argmax(np.abs(signal)))
    metrics["peak_amplitude"] = _significant(abs(signal[peak_index]))
    metrics["peak_time_seconds"] = round((origin + peak_index) / rate - trace.start_offset, 2)

    # Significant duration: the interval that carries 5 to 95 % of the energy.
    energy = np.cumsum(signal ** 2)
    if energy[-1] <= 0:
        return metrics
    first, last = np.searchsorted(energy, [0.05 * energy[-1], 0.95 * energy[-1]])
    strong = signal[first:last + 1]
    metrics["significant_duration_seconds"] = round((last - first) / rate, 2)
    metrics["rms"] = _significant(_rms(strong))
    if metrics["noise_rms"]:
        metrics["snr_db"] = round(20 * math.log10(_rms(strong) / metrics["noise_rms"]), 1)
    if len(strong) >= 16:
        power = np.abs(np.fft.rfft(strong * np.hanning(len(strong)))) ** 2
        frequencies = np.fft.rfftfreq(len(strong), 1 / rate)
        # Smooth over 0.1 Hz so one noisy line does not define the dominant frequency.
        width = max(1, int(0.1 / frequencies[1]))
        smooth = np.convolve(power, np.ones(width) / width, mode="same")
        metrics["dominant_frequency_hz"] = round(float(frequencies[int(np.argmax(smooth))]), 2)
        metrics["spectral_centroid_hz"] = round(float(np.sum(frequencies * power) / np.sum(power)), 2)
    return metrics


def pick_arrival(trace: ProcessedTrace, predicted_p: float | None) -> float | None:
    """First strong onset after the origin, searched near the theoretical P arrival when it is known."""
    values, rate = trace.causal, trace.sample_rate_hz
    if len(values) < (LTA_SECONDS + 5) * rate:
        return None
    ratio = recursive_sta_lta(values, int(STA_SECONDS * rate), int(LTA_SECONDS * rate))
    first = trace.origin_index
    last = len(values)
    if predicted_p is not None:
        first = max(first, trace.origin_index + int((predicted_p - SEARCH_BEFORE_PREDICTED) * rate))
        last = min(last, trace.origin_index + int((predicted_p + SEARCH_AFTER_PREDICTED) * rate))
    first = max(first, int(LTA_SECONDS * rate))
    if first >= last:
        return None
    triggered = np.flatnonzero(ratio[first:last] >= TRIGGER_RATIO)
    if not len(triggered):
        return None
    onset = first + int(triggered[0])
    # Step back from the trigger to the moment the ratio started to rise.
    while onset > first and ratio[onset - 1] < ratio[onset] and ratio[onset] > 1.5:
        onset -= 1
    return round(onset / rate - trace.start_offset, 2)


def envelope_per_second(trace: ProcessedTrace) -> dict:
    """Coarse signal strength for the wave propagation view, one value per second."""
    size = max(1, round(trace.sample_rate_hz))
    count = len(trace.values) // size
    strength = envelope(trace.values)[: count * size].reshape(count, size).max(axis=1)
    return {"start_offset_seconds": round(-trace.start_offset, 2), "step_seconds": round(size / trace.sample_rate_hz, 4), "values": [_significant(value) for value in strength]}


def is_velocity(metrics: dict) -> bool:
    return metrics.get("unit") == VELOCITY_UNIT


def has_usable_amplitude(metrics: dict) -> bool:
    """Physical units and a signal that stands above the noise: otherwise the peak says nothing about the event."""
    snr = metrics.get("snr_db")
    return is_velocity(metrics) and bool(metrics.get("peak_amplitude")) and (snr is None or snr >= LOW_SNR_DB)


def _rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(values ** 2)))


def _significant(value: float) -> float:
    return float(f"{value:.4g}")

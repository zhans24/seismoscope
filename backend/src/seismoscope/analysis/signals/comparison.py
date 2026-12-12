"""How one event differs between stations: timing, amplitude, waveform shape."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from obspy.signal.cross_correlation import correlate, xcorr_max
from scipy.signal import resample

from seismoscope.analysis.signals.features import LOW_SNR_DB, has_usable_amplitude
from seismoscope.analysis.signals.processing import ProcessedTrace

CORRELATION_BEFORE_SECONDS = 3.0
CORRELATION_AFTER_SECONDS = 27.0
CORRELATION_SHIFT_SECONDS = 5.0
MIN_STATIONS_FOR_FIT = 3
MIN_STATIONS_FOR_OUTLIERS = 5
MIN_DISTANCE_RATIO = 1.5  # a narrower range of distances cannot show a decay
MIN_TREND_R2 = 0.3
LATE_ARRIVAL_SECONDS = 5.0
AMPLITUDE_OUTLIER_LOG10 = 0.5


@dataclass
class StationRecord:
    station: str
    distance_km: float
    trace: ProcessedTrace
    metrics: dict


def compare(records: list[StationRecord]) -> dict:
    records = sorted(records, key=lambda record: record.distance_km)
    similarity = waveform_similarity(records)
    moveout = fit_moveout(records)
    attenuation = fit_attenuation(records)
    return {
        "similarity": similarity, "moveout": moveout, "attenuation": attenuation,
        "findings": findings(records, similarity, moveout, attenuation),
    }


def waveform_similarity(records: list[StationRecord]) -> list[dict]:
    """Peak normalized cross-correlation of every pair, with records aligned on the P onset."""
    windows = {record.station: window for record in records if (window := _p_window(record)) is not None}
    pairs = []
    names = list(windows)
    for index, first in enumerate(names):
        for second in names[index + 1:]:
            (a, rate_a), (b, rate_b) = windows[first], windows[second]
            rate = min(rate_a, rate_b)
            length = round((CORRELATION_BEFORE_SECONDS + CORRELATION_AFTER_SECONDS) * rate)
            function = correlate(_resampled(a, length), _resampled(b, length), int(CORRELATION_SHIFT_SECONDS * rate))
            _, value = xcorr_max(function, abs_max=False)
            pairs.append({"a": first, "b": second, "correlation": round(float(value), 2)})
    return pairs


def _p_window(record: StationRecord) -> tuple[np.ndarray, float] | None:
    onset = record.metrics["arrival_from_origin_seconds"]
    if onset is None:
        onset = record.metrics.get("predicted_p_seconds")
    if onset is None:
        return None
    trace = record.trace
    first = trace.origin_index + round((onset - CORRELATION_BEFORE_SECONDS) * trace.sample_rate_hz)
    last = first + round((CORRELATION_BEFORE_SECONDS + CORRELATION_AFTER_SECONDS) * trace.sample_rate_hz)
    if first < 0 or last > len(trace.values) or not np.any(trace.values[first:last]):
        return None
    return trace.values[first:last], trace.sample_rate_hz


def _resampled(values: np.ndarray, length: int) -> np.ndarray:
    return values if len(values) == length else resample(values, length)


def fit_moveout(records: list[StationRecord]) -> dict | None:
    """Apparent velocity from arrival time against distance."""
    points = [(r.distance_km, r.metrics["arrival_from_origin_seconds"]) for r in records if r.metrics["arrival_from_origin_seconds"] is not None]
    fit = _line(points)
    if fit is None or fit["slope"] <= 0:
        return None
    return {"velocity_km_s": round(1 / fit["slope"], 2), "intercept_seconds": round(fit["intercept"], 2), "r2": fit["r2"], "stations": len(points)}


def fit_attenuation(records: list[StationRecord]) -> dict | None:
    """Power-law decay of peak ground velocity with distance."""
    usable = [r for r in records if has_usable_amplitude(r.metrics) and r.distance_km > 1]
    if not usable or max(r.distance_km for r in usable) < MIN_DISTANCE_RATIO * min(r.distance_km for r in usable):
        return None
    fit = _line([(np.log10(r.distance_km), np.log10(r.metrics["peak_amplitude"])) for r in usable])
    if fit is None:
        return None
    return {
        "exponent": round(fit["slope"], 2), "intercept": round(fit["intercept"], 3), "r2": fit["r2"], "stations": len(usable),
        "residuals": {r.station: round(float(value), 2) for r, value in zip(usable, fit["residuals"], strict=True)},
    }


def _line(points: list[tuple[float, float]]) -> dict | None:
    if len(points) < MIN_STATIONS_FOR_FIT:
        return None
    x, y = np.array(points, dtype=float).T
    if np.ptp(x) < 1e-6:
        return None
    slope, intercept = np.polyfit(x, y, 1)
    residuals = y - (slope * x + intercept)
    total = float(np.sum((y - y.mean()) ** 2))
    return {"slope": float(slope), "intercept": float(intercept), "residuals": residuals, "r2": round(1 - float(np.sum(residuals ** 2)) / total, 2) if total > 0 else None}


def findings(records: list[StationRecord], similarity: list[dict], moveout: dict | None, attenuation: dict | None) -> list[dict]:
    """Observations as codes with parameters, so the interface can phrase them in any language."""
    result: list[dict] = []

    def add(code: str, kind: str, **params) -> None:
        result.append({"code": code, "kind": kind, "params": params})

    picked = [r for r in records if r.metrics["arrival_from_origin_seconds"] is not None]
    if len(picked) >= 2:
        first, last = min(picked, key=_arrival), max(picked, key=_arrival)
        add("arrival_spread", "pattern", first=first.station, last=last.station, seconds=round(_arrival(last) - _arrival(first), 1))
    if moveout:
        add("apparent_velocity", "pattern", velocity=moveout["velocity_km_s"], r2=moveout["r2"])
    comparable = [r for r in records if has_usable_amplitude(r.metrics)]
    if len(comparable) >= 2:
        strong, weak = max(comparable, key=_peak), min(comparable, key=_peak)
        add("amplitude_spread", "pattern", strongest=strong.station, weakest=weak.station, ratio=round(_peak(strong) / _peak(weak), 1))
    if attenuation:
        clear = attenuation["exponent"] < 0 and (attenuation["r2"] or 0) >= MIN_TREND_R2
        add("amplitude_decay" if clear else "amplitude_no_decay", "pattern", exponent=attenuation["exponent"], r2=attenuation["r2"])
    if similarity:
        best = max(similarity, key=lambda pair: pair["correlation"])
        if best["correlation"] >= 0.6:
            add("similar_pair", "pattern", a=best["a"], b=best["b"], correlation=best["correlation"])

    if attenuation and attenuation["exponent"] < 0 and attenuation["stations"] >= MIN_STATIONS_FOR_OUTLIERS:
        for station, residual in attenuation["residuals"].items():
            if abs(residual) >= AMPLITUDE_OUTLIER_LOG10:
                add("amplitude_above_trend" if residual > 0 else "amplitude_below_trend", "anomaly", station=station, ratio=round(10 ** abs(residual), 1))
    for record in records:
        metrics = record.metrics
        residual = metrics.get("p_residual_seconds")
        if residual is not None and abs(residual) >= LATE_ARRIVAL_SECONDS:
            add("arrival_late" if residual > 0 else "arrival_early", "anomaly", station=record.station, seconds=abs(residual))
        if metrics["snr_db"] is not None and metrics["snr_db"] < LOW_SNR_DB:
            add("low_snr", "anomaly", station=record.station, snr=metrics["snr_db"])
        elif metrics["arrival_from_origin_seconds"] is None:
            add("no_arrival", "anomaly", station=record.station)
        if metrics["gap_seconds"] > 0:
            add("gaps", "anomaly", station=record.station, seconds=metrics["gap_seconds"])
    return result


def _arrival(record: StationRecord) -> float:
    return record.metrics["arrival_from_origin_seconds"]


def _peak(record: StationRecord) -> float:
    return record.metrics["peak_amplitude"]

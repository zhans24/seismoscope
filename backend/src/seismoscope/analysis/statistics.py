"""Patterns across every stored record: attenuation, station behaviour, unusual signals."""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from seismoscope.analysis.signals.features import has_usable_amplitude

MIN_RECORDS_FOR_MODEL = 12
MIN_EVENTS_FOR_MODEL = 3
MIN_RECORDS_FOR_ANOMALIES = 30
SUMMARY_METRICS = ("snr_db", "dominant_frequency_hz", "significant_duration_seconds", "p_residual_seconds", "peak_amplitude")


def describe_measurements(records: list[dict]) -> dict:
    usable = [record for record in records if has_usable_amplitude(record["metrics"]) and record["metrics"].get("distance_km")]
    model = fit_ground_motion(usable)
    return {
        "records": len(records), "usable_records": len(usable),
        "events": len({record["event_id"] for record in records}), "stations": len({record["station"] for record in records}),
        "summary": [{"metric": name, **summary} for name in SUMMARY_METRICS if (summary := _summary([record["metrics"].get(name) for record in usable]))],
        "points": [_point(record) for record in usable],
        "ground_motion": model,
        "stations_bias": station_bias(usable, model),
        "anomalies": find_anomalies(usable, model),
    }


def fit_ground_motion(records: list[dict]) -> dict:
    """log10(peak velocity) = a + b * magnitude + c * log10(distance), by least squares."""
    known = [record for record in records if record["magnitude"] is not None]
    requirements = {"required_records": MIN_RECORDS_FOR_MODEL, "required_events": MIN_EVENTS_FOR_MODEL}
    if len(known) < MIN_RECORDS_FOR_MODEL or len({record["event_id"] for record in known}) < MIN_EVENTS_FOR_MODEL:
        return {"status": "insufficient_data", **requirements}
    design = np.array([[1.0, record["magnitude"], math.log10(record["metrics"]["distance_km"])] for record in known])
    target = np.array([math.log10(record["metrics"]["peak_amplitude"]) for record in known])
    coefficients, _, rank, _ = np.linalg.lstsq(design, target, rcond=None)
    if rank < 3:
        return {"status": "insufficient_data", **requirements}
    residuals = target - design @ coefficients
    total = float(np.sum((target - target.mean()) ** 2))
    return {
        "status": "ready", "intercept": round(float(coefficients[0]), 3), "magnitude": round(float(coefficients[1]), 3), "distance": round(float(coefficients[2]), 3),
        "r2": round(1 - float(np.sum(residuals ** 2)) / total, 2) if total else None,
        "sigma": round(float(np.sqrt(np.sum(residuals ** 2) / (len(known) - 3))), 2), "records": len(known), **requirements,
    }


def _residual(record: dict, model: dict) -> float | None:
    if model["status"] != "ready" or record["magnitude"] is None:
        return None
    expected = model["intercept"] + model["magnitude"] * record["magnitude"] + model["distance"] * math.log10(record["metrics"]["distance_km"])
    return math.log10(record["metrics"]["peak_amplitude"]) - expected


def station_bias(records: list[dict], model: dict) -> list[dict]:
    """Stations that repeatedly record stronger or weaker motion than the model expects."""
    grouped: dict[str, list[float]] = defaultdict(list)
    for record in records:
        if (residual := _residual(record, model)) is not None:
            grouped[record["station"]].append(residual)
    items = [
        {"station": station, "records": len(values), "ratio": round(10 ** float(np.median(values)), 2)}
        for station, values in grouped.items() if len(values) >= 2
    ]
    return sorted(items, key=lambda item: abs(math.log10(item["ratio"])), reverse=True)[:10]


def find_anomalies(records: list[dict], model: dict, limit: int = 8) -> dict:
    complete = [
        record for record in records
        if record["magnitude"] is not None and all(record["metrics"].get(name) is not None for name in ("snr_db", "dominant_frequency_hz", "significant_duration_seconds"))
    ]
    if len(complete) < MIN_RECORDS_FOR_ANOMALIES or model["status"] != "ready":
        return {"status": "insufficient_data", "required_records": MIN_RECORDS_FOR_ANOMALIES, "items": []}
    from sklearn.ensemble import IsolationForest

    features = np.array([
        [
            _residual(record, model), record["metrics"]["snr_db"], math.log10(max(record["metrics"]["dominant_frequency_hz"], 0.01)),
            math.log10(max(record["metrics"]["significant_duration_seconds"], 0.1)),
        ]
        for record in complete
    ])
    scores = -IsolationForest(n_estimators=200, random_state=0).fit(features).score_samples(features)
    centre = np.median(features, axis=0)
    spread = np.maximum(1.4826 * np.median(np.abs(features - centre), axis=0), 1e-3)
    reasons = ("amplitude", "snr", "frequency", "duration")
    return {
        "status": "ready", "method": "IsolationForest", "required_records": MIN_RECORDS_FOR_ANOMALIES,
        "items": [
            {**_point(complete[index]), "score": round(float(scores[index]), 3), "reason": reasons[int(np.argmax(np.abs(features[index] - centre) / spread))]}
            for index in np.argsort(scores)[::-1][:limit]
        ],
    }


def _point(record: dict) -> dict:
    metrics = record["metrics"]
    return {
        "event_id": record["event_id"], "place": record["place"], "station": record["station"], "magnitude": record["magnitude"],
        "distance_km": metrics["distance_km"], "peak_amplitude": metrics["peak_amplitude"],
    }


def _summary(values: list[float | None]) -> dict | None:
    known = np.array([value for value in values if value is not None], dtype=float)
    if not len(known):
        return None
    low, median, high = np.percentile(known, [25, 50, 75])
    return {
        "count": len(known), "mean": _short(known.mean()), "std": _short(known.std(ddof=1)) if len(known) > 1 else None,
        "q1": _short(low), "median": _short(median), "q3": _short(high),
    }


def _short(value: float) -> float:
    return float(f"{value:.3g}")

"""Descriptive statistics and unsupervised learning over a list of catalogue events."""
from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timedelta

import numpy as np

from seismoscope.core.geo import EARTH_RADIUS_KM

MAGNITUDE_STEP = 0.1
MIN_EVENTS_FOR_B_VALUE = 50
MIN_EVENTS_FOR_CLUSTERS = 20
MIN_EVENTS_FOR_ANOMALIES = 50
CLUSTER_RADIUS_KM = 100.0
CLUSTER_MIN_EVENTS = 5
DEPTH_CLASSES = (("shallow", -math.inf, 70.0), ("intermediate", 70.0, 300.0), ("deep", 300.0, math.inf))


def describe_catalogue(events: list[dict], start: datetime, end: datetime) -> dict:
    magnitudes = np.array([event["magnitude"] for event in events if event["magnitude"] is not None], dtype=float)
    depths = np.array([event["depth_km"] for event in events if event["depth_km"] is not None], dtype=float)
    return {
        "count": len(events),
        "magnitude": _summary(magnitudes),
        "depth_km": _summary(depths),
        "depth_classes": [
            {"code": code, "count": int(np.sum((depths >= low) & (depths < high)))} for code, low, high in DEPTH_CLASSES
        ],
        "magnitude_frequency": magnitude_frequency(magnitudes),
        "activity": activity(events, start, end),
        "clusters": find_clusters(events),
        "anomalies": find_anomalies(events),
    }


def _summary(values: np.ndarray) -> dict | None:
    if not len(values):
        return None
    return {
        "min": round(float(values.min()), 2), "median": round(float(np.median(values)), 2),
        "mean": round(float(values.mean()), 2), "max": round(float(values.max()), 2),
        "std": round(float(values.std(ddof=1)), 2) if len(values) > 1 else None,
    }


def magnitude_frequency(magnitudes: np.ndarray) -> dict:
    """Magnitude bins plus the Gutenberg-Richter b-value (Aki-Utsu maximum likelihood)."""
    if not len(magnitudes):
        return {"bins": [], "fit": None, "required_events": MIN_EVENTS_FOR_B_VALUE}
    steps = np.round(magnitudes / MAGNITUDE_STEP).astype(int)
    counts = np.bincount(steps - steps.min())
    centres = (np.arange(len(counts)) + steps.min()) * MAGNITUDE_STEP
    cumulative = counts[::-1].cumsum()[::-1]
    bins = [
        {"magnitude": round(float(m), 1), "count": int(c), "cumulative": int(n)}
        for m, c, n in zip(centres, counts, cumulative, strict=True)
    ]
    # Completeness by maximum curvature.
    completeness = float(centres[int(np.argmax(counts))])
    complete = steps[steps >= round(completeness / MAGNITUDE_STEP)] * MAGNITUDE_STEP
    fit = None
    if len(complete) >= MIN_EVENTS_FOR_B_VALUE:
        excess = float(complete.mean()) - (completeness - MAGNITUDE_STEP / 2)
        b_value = math.log10(math.e) / excess
        fit = {
            "b": round(b_value, 2), "b_error": round(b_value / math.sqrt(len(complete)), 2),
            "a": round(math.log10(len(complete)) + b_value * completeness, 2),
            "completeness": round(completeness, 1), "events": int(len(complete)),
        }
    return {"bins": bins, "fit": fit, "required_events": MIN_EVENTS_FOR_B_VALUE}


def activity(events: list[dict], start: datetime, end: datetime) -> dict:
    """Event counts on an even time grid of at most 60 intervals."""
    span_days = (end - start).total_seconds() / 86400
    step_days = max(1, math.ceil(span_days / 60))
    buckets = Counter(int((datetime.fromisoformat(event["time"]) - start).total_seconds() // (step_days * 86400)) for event in events)
    total = max(1, math.ceil(span_days / step_days))
    return {
        "step_days": step_days,
        "bins": [{"start": (start + timedelta(days=index * step_days)).isoformat(), "count": buckets.get(index, 0)} for index in range(total)],
    }


def find_clusters(events: list[dict]) -> dict:
    """Group epicentres with DBSCAN on the sphere."""
    if len(events) < MIN_EVENTS_FOR_CLUSTERS:
        return {"status": "insufficient_data", "required_events": MIN_EVENTS_FOR_CLUSTERS, "items": []}
    from sklearn.cluster import DBSCAN

    points = np.radians([[event["latitude"], event["longitude"]] for event in events])
    labels = DBSCAN(eps=CLUSTER_RADIUS_KM / EARTH_RADIUS_KM, min_samples=CLUSTER_MIN_EVENTS, metric="haversine", algorithm="ball_tree").fit_predict(points)
    items = []
    for label in sorted(set(labels) - {-1}):
        members = [event for event, value in zip(events, labels, strict=True) if value == label]
        strongest = max(members, key=lambda event: event["magnitude"] if event["magnitude"] is not None else -math.inf)
        times = sorted(event["time"] for event in members)
        items.append({
            "count": len(members), "strongest": _reference(strongest),
            "first_time": times[0], "last_time": times[-1],
            "median_depth_km": _median([event["depth_km"] for event in members]),
        })
    items.sort(key=lambda item: item["count"], reverse=True)
    return {
        "status": "ready", "method": "DBSCAN", "radius_km": CLUSTER_RADIUS_KM, "min_events": CLUSTER_MIN_EVENTS,
        "clustered_share": round(float(np.mean(labels != -1)), 3), "total": len(items), "items": items[:10],
    }


def find_anomalies(events: list[dict], limit: int = 8) -> dict:
    """Rank events unlike the rest of the selection by magnitude, depth and isolation."""
    complete = [event for event in events if event["magnitude"] is not None and event["depth_km"] is not None]
    if len(complete) < MIN_EVENTS_FOR_ANOMALIES:
        return {"status": "insufficient_data", "required_events": MIN_EVENTS_FOR_ANOMALIES, "items": []}
    from sklearn.ensemble import IsolationForest
    from sklearn.neighbors import BallTree

    points = np.radians([[event["latitude"], event["longitude"]] for event in complete])
    nearest_km = BallTree(points, metric="haversine").query(points, k=2)[0][:, 1] * EARTH_RADIUS_KM
    features = np.column_stack([
        [event["magnitude"] for event in complete],
        np.log1p(np.clip([event["depth_km"] for event in complete], 0, None)),
        np.log1p(nearest_km),
    ])
    model = IsolationForest(n_estimators=200, random_state=0).fit(features)
    scores = -model.score_samples(features)
    centre = np.median(features, axis=0)
    spread = np.maximum(1.4826 * np.median(np.abs(features - centre), axis=0), 1e-3)
    deviations = np.abs(features - centre) / spread
    names = ("magnitude", "depth", "isolation")
    items = [
        {**_reference(complete[index]), "depth_km": complete[index]["depth_km"], "nearest_event_km": round(float(nearest_km[index]), 1),
         "score": round(float(scores[index]), 3), "reason": names[int(np.argmax(deviations[index]))]}
        for index in np.argsort(scores)[::-1][:limit]
    ]
    return {"status": "ready", "method": "IsolationForest", "items": items}


def _reference(event: dict) -> dict:
    return {key: event[key] for key in ("id", "time", "place", "magnitude", "latitude", "longitude")}


def _median(values: list[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return round(float(np.median(known)), 1) if known else None

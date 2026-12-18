"""Compare the P picker of a running SeismoScope with manual USGS arrivals.

Goes through the public API only, so it measures the whole system. Normally started by run.sh.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).parent
NETWORKS = {"KR", "KZ", "KC", "II", "IU", "IC", "G"}
MAX_STATIONS = 10
SECONDS_AFTER = 600
JOB_TIMEOUT = 300
# Values printed in the thesis, with the precision used there.
THESIS = {
    "records": (102, 0), "median_error_s": (0.39, 2), "within_1s_percent": (73, 0), "worse_than_2s_percent": (14, 0),
    "iasp91_median_error_s": (1.54, 2), "latency_median_s": (4.0, 1), "latency_max_s": (5.2, 1), "completeness_percent": (99.99, 2),
}
FIELDS = (
    "event_id", "station", "distance_km", "snr_db", "manual_p_s", "picked_p_s", "iasp91_p_s", "error_s", "iasp91_error_s",
    "duration_s", "gap_s",
)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def call(url: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data, {"Content-Type": "application/json"}), timeout=120) as response:
        return json.load(response)


def lookup(url: str) -> dict:
    """Event and station lookups depend on public services that limit the request rate. They are not part of the timing."""
    for delay in (5, 15, 30, 60, None):
        try:
            return call(url)
        except urllib.error.HTTPError as error:
            if error.code not in (502, 503, 504) or delay is None:
                raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def manual_p_arrivals() -> dict[str, dict[str, float]]:
    """Event id -> station -> seconds, nearest station first. The order of the file is kept."""
    result: dict[str, dict[str, float]] = defaultdict(dict)
    for row in read_csv(ROOT / "data" / "arrivals.csv"):
        if row["wave"] == "P" and row["mode"] == "manual" and row["network"] in NETWORKS:
            result[row["event_id"]][f"{row['network']}.{row['station']}"] = float(row["seconds_from_origin"])
    return result


def analyse(api: str, event: dict, stations: list[dict]) -> tuple[dict, float]:
    """Run one analysis; the time includes the queue, as a user of the site would see it."""
    keys = ("network", "station", "latitude", "longitude", "elevation_m", "site_name")
    body = {"event": event, "stations": [{key: station[key] for key in keys} for station in stations], "seconds_after": SECONDS_AFTER}
    started = time.monotonic()
    job = call(f"{api}/analyses", body)
    while True:
        result = call(f"{api}/analyses/{job['id']}")
        if result["status"] in ("succeeded", "failed"):
            return result, time.monotonic() - started
        if time.monotonic() - started > JOB_TIMEOUT:
            sys.exit(f"{event['id']}: analysis did not finish in {JOB_TIMEOUT} s, is the worker running?")
        time.sleep(0.25)


def evaluate_event(api: str, sample: dict, manual: dict[str, float], catalogue: dict) -> tuple[list[dict], dict]:
    event = lookup(f"{api}/events/{sample['event_id']}")
    query = f"latitude={event['latitude']}&longitude={event['longitude']}&at={event['time'][:19]}&radius_km=2400&limit=60"
    near = {f"{item['network']}.{item['station']}": item for item in lookup(f"{api}/stations/nearby?{query}")["items"]}
    wanted = sample["stations"].split() or [name for name in manual if name in near][:MAX_STATIONS]
    chosen = [name for name in wanted if name in near and name in manual]
    if not chosen:
        sys.exit(f"{event['id']}: no stations left")
    result, seconds = analyse(api, event, [near[name] for name in chosen])
    # Manual times are relative to the origin in the phase data, the system counts from the origin in the catalogue.
    shift = (datetime.fromisoformat(event["time"]) - datetime.fromisoformat(catalogue["origin_time"].replace("Z", "+00:00"))).total_seconds()
    rows = []
    for trace in result.get("traces", []):
        metrics, reference = trace["metrics"], manual[trace["station"]] - shift
        picked, model = metrics["arrival_from_origin_seconds"], metrics["predicted_p_seconds"]
        rows.append(dict(zip(FIELDS, (
            event["id"], trace["station"], metrics["distance_km"], metrics["snr_db"], round(reference, 3), picked, model,
            None if picked is None else round(picked - reference, 3), None if model is None else round(model - reference, 3),
            metrics["duration_seconds"], metrics["gap_seconds"],
        ))))
    info = {
        "event_id": event["id"], "magnitude": event["magnitude"], "place": event["place"], "requested": len(wanted), "received": len(rows),
        "missing": sorted(set(wanted) - {row["station"] for row in rows}), "seconds": round(seconds, 2),
    }
    return rows, info


def summarise(rows: list[dict], events: list[dict]) -> dict:
    errors = sorted(abs(row["error_s"]) for row in rows if row["error_s"] is not None)
    model = sorted(abs(row["iasp91_error_s"]) for row in rows if row["iasp91_error_s"] is not None)
    latency = [event["seconds"] for event in events]
    duration = sum(row["duration_s"] for row in rows)

    def share(values: list[float], limit: float) -> float:
        return round(100 * sum(value <= limit for value in values) / len(values), 2)

    return {
        "events": len(events), "requested": sum(event["requested"] for event in events), "records": len(rows), "picked": len(errors),
        "median_error_s": round(statistics.median(errors), 3), "mean_error_s": round(statistics.mean(errors), 3),
        "p90_error_s": round(errors[int(0.9 * (len(errors) - 1))], 3), "max_error_s": errors[-1],
        "within_0_5s_percent": share(errors, 0.5), "within_1s_percent": share(errors, 1), "within_2s_percent": share(errors, 2),
        "worse_than_2s_percent": round(100 - share(errors, 2), 2), "worse_than_5_5s_count": sum(value > 5.5 for value in errors),
        "iasp91_median_error_s": round(statistics.median(model), 3), "iasp91_within_1s_percent": share(model, 1),
        "iasp91_within_2s_percent": share(model, 2), "iasp91_max_error_s": model[-1],
        "latency_median_s": round(statistics.median(latency), 2), "latency_max_s": max(latency),
        "completeness_percent": round(100 * (1 - sum(row["gap_s"] for row in rows) / duration), 4),
    }


def package(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:58000/api/v1")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    arguments = parser.parse_args()

    manual = manual_p_arrivals()
    catalogue = {row["event_id"]: row for row in read_csv(ROOT / "data" / "events.csv")}
    rows, events = [], []
    for sample in read_csv(ROOT / "data" / "sample.csv"):
        event_rows, info = evaluate_event(arguments.api, sample, manual[sample["event_id"]], catalogue[sample["event_id"]])
        rows += event_rows
        events.append(info)
        print(f"{info['event_id']}  M{info['magnitude']}  {info['received']}/{info['requested']} records  {info['seconds']:.1f} s  {info['place']}", flush=True)

    summary = summarise(rows, events)
    comparison = {
        name: {"thesis": expected, "now": summary[name], "matches": round(summary[name], digits) == expected}
        for name, (expected, digits) in THESIS.items()
    }
    arguments.output.mkdir(parents=True, exist_ok=True)
    write_csv(arguments.output / "records.csv", FIELDS, rows)
    report = {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {
            "machine": f"{platform.system()} {platform.machine()}", "python": platform.python_version(),
            **{name: package(name) for name in ("obspy", "scipy", "numpy")},
        },
        "summary": summary, "comparison_with_thesis": comparison, "events": events,
    }
    (arguments.output / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n{'metric':<26}{'thesis':>10}{'now':>10}")
    for name, item in comparison.items():
        print(f"{name:<26}{item['thesis']:>10}{item['now']:>10}  {'ok' if item['matches'] else 'DIFFERS'}")


if __name__ == "__main__":
    main()

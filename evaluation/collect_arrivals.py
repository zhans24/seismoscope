"""Collect analyst-reviewed P and S arrivals of Central Asian earthquakes from the USGS catalogue.

Arrival times live in the separate `phase-data` product of each event. Writes data/events.csv and data/arrivals.csv.
"""
from __future__ import annotations

import csv
import io
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from obspy import read_events

CATALOGUE = "https://earthquake.usgs.gov/fdsnws/event/1/query"
QUERY = {
    "format": "geojson", "starttime": "2024-01-01", "endtime": "2026-12-01", "minlatitude": 34, "maxlatitude": 48,
    "minlongitude": 62, "maxlongitude": 90, "minmagnitude": 4.5, "reviewstatus": "reviewed", "orderby": "time",
}
PHASES = {"P", "Pn", "Pg", "Pb", "S", "Sn", "Sg", "Sb"}
MAX_DISTANCE_DEG = 20
KM_PER_DEGREE = 111.195
ATTEMPTS = 4
DATA = Path(__file__).parent / "data"
EVENT_FIELDS = ("event_id", "origin_time", "latitude", "longitude", "depth_km", "magnitude")
ARRIVAL_FIELDS = ("event_id", "network", "station", "distance_km", "wave", "phase", "seconds_from_origin", "mode")


def get(client: httpx.Client, url: str, **params) -> httpx.Response:
    for attempt in range(ATTEMPTS):
        try:
            response = client.get(url, params=params or None)
            response.raise_for_status()
            return response
        except httpx.HTTPError:
            if attempt == ATTEMPTS - 1:
                raise
            time.sleep(2 ** (attempt + 1))
    raise AssertionError("unreachable")


def read_event(client: httpx.Client, feature: dict) -> tuple[dict, list[dict]] | None:
    """The event and the first P and S arrival at every station, or None without phase data."""
    event_id = feature["id"]
    products = get(client, CATALOGUE, eventid=event_id, format="geojson").json()["properties"]["products"]
    if not products.get("phase-data"):
        return None
    content = get(client, products["phase-data"][0]["contents"]["quakeml.xml"]["url"]).content
    event = read_events(io.BytesIO(content))[0]
    origin = event.preferred_origin() or event.origins[0]
    picks = {pick.resource_id.id: pick for pick in event.picks}
    first: dict[tuple[str, str, str], dict] = {}
    for arrival in origin.arrivals:
        pick, phase = picks.get(arrival.pick_id.id), (arrival.phase or "").strip()
        if not pick or phase not in PHASES or arrival.distance is None or arrival.distance > MAX_DISTANCE_DEG:
            continue
        key = (pick.waveform_id.network_code or "", pick.waveform_id.station_code or "", phase[0])
        seconds = round(pick.time - origin.time, 3)
        if key not in first or seconds < first[key]["seconds_from_origin"]:
            first[key] = {
                "event_id": event_id, "network": key[0], "station": key[1], "distance_km": round(arrival.distance * KM_PER_DEGREE, 1),
                "wave": key[2], "phase": phase, "seconds_from_origin": seconds, "mode": str(pick.evaluation_mode),
            }
    row = dict(zip(EVENT_FIELDS, (
        event_id, str(origin.time), origin.latitude, origin.longitude, (origin.depth or 0) / 1000, feature["properties"]["mag"],
    )))
    return row, sorted(first.values(), key=lambda item: (item["distance_km"], item["network"], item["station"], item["wave"]))


def write(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    failed: list[str] = []

    def safe(feature: dict) -> tuple[dict, list[dict]] | None:
        try:
            return read_event(client, feature)
        except Exception as error:  # reported below: a silent skip would shrink the dataset
            failed.append(f"{feature['id']}: {error!r}"[:200])
            return None

    with httpx.Client(timeout=90, follow_redirects=True) as client:
        features = get(client, CATALOGUE, **QUERY).json()["features"]
        with ThreadPoolExecutor(4) as pool:
            found = [item for item in pool.map(safe, features) if item]
    if failed:
        sys.exit("nothing written, events failed:\n" + "\n".join(failed))

    events, arrivals = [event for event, _ in found], [row for _, rows in found for row in rows]
    DATA.mkdir(exist_ok=True)
    write(DATA / "events.csv", EVENT_FIELDS, events)
    write(DATA / "arrivals.csv", ARRIVAL_FIELDS, arrivals)
    manual = Counter(row["wave"] for row in arrivals if row["mode"] == "manual")
    print(f"catalogue events: {len(features)}, with phase data: {len(events)}")
    print(f"arrivals: {len(arrivals)}, manual: {manual.total()} (P {manual['P']}, S {manual['S']})")


if __name__ == "__main__":
    main()

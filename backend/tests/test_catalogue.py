import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
import numpy as np
from pydantic import ValidationError

from seismoscope.catalogue.schemas import EventQuery
from seismoscope.catalogue.statistics import describe_catalogue
from seismoscope.catalogue.usgs import CatalogueUnavailable, EventCatalogueClient


class FakeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, _url, params):
        self.calls += 1
        return next(self.responses)


class CatalogueTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def response(status, body=None):
        request = httpx.Request("GET", "https://earthquake.usgs.gov/fdsnws/event/1/query")
        return httpx.Response(status, json=body, request=request) if body is not None else httpx.Response(status, request=request)

    async def test_empty_usgs_response_is_not_retried(self):
        client = FakeClient([self.response(204)])
        with patch("seismoscope.catalogue.usgs.httpx.AsyncClient", return_value=client):
            result = await EventCatalogueClient()._request_payload("https://example.test", {})
        self.assertEqual(result, {"features": []})
        self.assertEqual(client.calls, 1)

    async def test_bad_request_is_not_retried(self):
        client = FakeClient([self.response(400)])
        with patch("seismoscope.catalogue.usgs.httpx.AsyncClient", return_value=client):
            with self.assertRaises(CatalogueUnavailable):
                await EventCatalogueClient()._request_payload("https://example.test", {})
        self.assertEqual(client.calls, 1)

    async def test_transient_error_is_retried_once(self):
        client = FakeClient([self.response(503), self.response(200, {"features": []})])
        with patch("seismoscope.catalogue.usgs.httpx.AsyncClient", return_value=client), patch("seismoscope.catalogue.usgs.asyncio.sleep"):
            result = await EventCatalogueClient()._request_payload("https://example.test", {})
        self.assertEqual(result, {"features": []})
        self.assertEqual(client.calls, 2)


START = datetime(2026, 11, 1, tzinfo=timezone.utc)


class EventQueryTests(unittest.TestCase):
    def query(self, **values):
        return EventQuery(**{"start": START, "end": START + timedelta(days=30), **values})

    def test_naive_time_is_utc(self):
        query = self.query(start="2026-11-01T00:00:00")
        self.assertEqual(query.start, START)
        self.assertEqual(query.to_fdsn()["starttime"], "2026-11-01T00:00:00")

    def test_circle_is_passed_to_usgs(self):
        params = self.query(latitude=43.25, longitude=76.95, radius_km=500).to_fdsn()
        self.assertEqual((params["latitude"], params["longitude"], params["maxradiuskm"]), (43.25, 76.95, 500))

    def test_box_may_cross_the_antimeridian(self):
        params = self.query(min_latitude=41, max_latitude=82, min_longitude=27, max_longitude=191).to_fdsn()
        self.assertEqual((params["minlongitude"], params["maxlongitude"]), (27, 191))

    def test_far_box_is_shifted_into_the_usgs_range(self):
        params = self.query(min_latitude=-20, max_latitude=-10, min_longitude=177, max_longitude=362).to_fdsn()
        self.assertEqual((params["minlongitude"], params["maxlongitude"]), (-183, 2))

    def test_invalid_filters_are_rejected(self):
        for values in (
            {"end": START}, {"min_magnitude": 6, "max_magnitude": 5}, {"min_depth_km": 300, "max_depth_km": 10}, {"min_latitude": 1},
            {"latitude": 1, "longitude": 1}, {"min_latitude": 5, "max_latitude": 1, "min_longitude": 0, "max_longitude": 1},
        ):
            with self.subTest(values), self.assertRaises(ValidationError):
                self.query(**values)


class CatalogueStatisticsTests(unittest.TestCase):
    @staticmethod
    def event(index, magnitude, latitude=0.0, longitude=0.0, depth=10.0):
        time = START + timedelta(minutes=index)
        return {"id": f"e{index}", "time": time.isoformat(), "place": "", "magnitude": magnitude, "latitude": latitude, "longitude": longitude, "depth_km": depth}

    def describe(self, events):
        return describe_catalogue(events, START, START + timedelta(days=30))

    def test_empty_selection(self):
        result = self.describe([])
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["magnitude"])
        self.assertIsNone(result["magnitude_frequency"]["fit"])
        self.assertEqual(result["clusters"]["status"], "insufficient_data")

    def test_b_value_is_recovered(self):
        rng = np.random.default_rng(1)
        magnitudes = np.round(3.95 + rng.exponential(1 / np.log(10), 4000), 1)
        fit = self.describe([self.event(i, float(m)) for i, m in enumerate(magnitudes)])["magnitude_frequency"]["fit"]
        self.assertAlmostEqual(fit["b"], 1.0, delta=0.06)
        self.assertEqual(fit["completeness"], 4.0)

    def test_clusters_and_anomaly(self):
        rng = np.random.default_rng(2)
        events = [self.event(i, 4 + rng.normal(0, 0.2), 10 + rng.normal(0, 0.1), 20 + rng.normal(0, 0.1)) for i in range(40)]
        events += [self.event(100 + i, 4 + rng.normal(0, 0.2), -30 + rng.normal(0, 0.1), 179.95 + rng.normal(0, 0.02)) for i in range(30)]
        events.append(self.event(500, 8.0, 60, -100, 600))
        result = self.describe(events)
        self.assertEqual([item["count"] for item in result["clusters"]["items"]], [40, 30])
        self.assertEqual(result["anomalies"]["items"][0]["id"], "e500")


if __name__ == "__main__":
    unittest.main()

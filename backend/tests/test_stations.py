import io
import unittest
from datetime import datetime
from unittest.mock import AsyncMock, patch

import httpx
import numpy as np
from obspy import Stream, Trace

from seismoscope.stations.client import channel_responses, recording_stations

AT = datetime(2026, 10, 22, 14, 33, 40)
STATIONS = "#Network|Station|Latitude|Longitude|Elevation|SiteName|StartTime|EndTime\n" + "\n".join([
    "XX|FAR|45.0|75.0|10|Far|2000|", "XX|NEAR|43.5|77.0|10|Near|2000|", "XX|NEAR|43.5|77.0|10|Near|2020|", "XX|EMPTY|43.4|77.0|10|Empty|2000|", "XX|BAD|x|y|z|Bad|2000|",
])


def miniseed(*names):
    buffer = io.BytesIO()
    Stream([Trace(np.arange(200, dtype=np.int32), {"network": "XX", "station": name, "channel": "BHZ"}) for name in names]).write(buffer, format="MSEED")
    return buffer.getvalue()


def response(status, **values):
    return httpx.Response(status, request=httpx.Request("GET", "https://service.earthscope.org"), **values)


class StationTests(unittest.IsolatedAsyncioTestCase):
    async def search(self, probe):
        with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=response(200, text=STATIONS))), patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=probe)):
            return await recording_stations(43.25, 76.95, AT, 800, 10)

    async def test_only_recording_stations_sorted_by_distance(self):
        items = await self.search(response(200, content=miniseed("NEAR", "FAR")))
        self.assertEqual([(item["station"], item["has_data"]) for item in items], [("NEAR", True), ("FAR", True)])

    async def test_failed_probe_keeps_every_station(self):
        items = await self.search(response(503))
        self.assertEqual([(item["station"], item["has_data"]) for item in items], [("EMPTY", None), ("NEAR", None), ("FAR", None)])

    async def test_nothing_recorded(self):
        self.assertEqual(await self.search(response(404)), [])

    async def test_channel_sensitivity(self):
        text = "#header\nII|AAK|00|BHZ|42.6|74.4|1633|30|0|-90|STS-1|5.66701E9|0.05|m/s|20.0|2018|\nII|AAK|10|BHZ|42.6|74.4|1633|30|0|-90|STS-2||0.05|m/s|40.0|2020|"
        with patch.object(httpx.AsyncClient, "get", AsyncMock(return_value=response(200, text=text))):
            result = await channel_responses("II", "AAK", "BHZ", AT)
        self.assertEqual(list(result), [("00", "BHZ")])
        self.assertEqual(result[("00", "BHZ")].units, "m/s")


if __name__ == "__main__":
    unittest.main()

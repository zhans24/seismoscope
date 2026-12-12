import unittest
from unittest.mock import AsyncMock, patch

import httpx

from seismoscope.places.client import PlaceSearchUnavailable, search_places

ALMATY = {"id": 1526384, "name": "Алматы", "latitude": 43.25, "longitude": 76.91, "country": "Казахстан", "admin1": "Алматы", "population": 1977011}


def response(status, payload):
    return httpx.Response(status, json=payload, request=httpx.Request("GET", "https://example.test"))


class PlaceTests(unittest.IsolatedAsyncioTestCase):
    async def search(self, *responses):
        self.get = AsyncMock(side_effect=responses)
        with patch.object(httpx.AsyncClient, "get", self.get):
            return await search_places("Алматы", "en", 5)

    async def test_name_typed_in_the_other_language_is_found(self):
        items = await self.search(response(200, {}), response(200, {"results": [ALMATY]}))
        self.assertEqual(items[0]["name"], "Алматы")
        self.assertEqual([call.kwargs["params"]["language"] for call in self.get.await_args_list], ["en", "ru"])

    async def test_service_failure_is_reported(self):
        with self.assertRaises(PlaceSearchUnavailable):
            await self.search(response(500, {}))


if __name__ == "__main__":
    unittest.main()

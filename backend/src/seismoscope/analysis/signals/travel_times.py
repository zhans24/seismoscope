"""Theoretical arrivals in the iasp91 Earth model."""
from __future__ import annotations

from functools import lru_cache

from obspy.taup import TauPyModel

from seismoscope.core.geo import KM_PER_DEGREE


@lru_cache(maxsize=1)
def _model() -> TauPyModel:
    return TauPyModel("iasp91")


def first_arrivals(distance_km: float, depth_km: float | None) -> dict[str, float | None]:
    """Seconds after the origin when the first P and S waves should reach the station."""
    degrees = distance_km / KM_PER_DEGREE
    depth = min(max(depth_km or 0.0, 0.0), 700.0)
    result: dict[str, float | None] = {}
    for wave, phases in (("p", ["ttp"]), ("s", ["tts"])):
        arrivals = _model().get_travel_times(source_depth_in_km=depth, distance_in_degree=degrees, phase_list=phases)
        result[wave] = round(float(arrivals[0].time), 2) if arrivals else None
    return result

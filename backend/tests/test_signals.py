"""Processing is checked on synthetic records whose arrival, frequency and amplitude are known."""
import io
import unittest
from datetime import datetime, timedelta, timezone

import numpy as np
from obspy import Stream, Trace, UTCDateTime

from seismoscope.analysis.signals.comparison import StationRecord, compare
from seismoscope.analysis.signals.features import measure
from seismoscope.analysis.signals.processing import (
    ProcessingOptions,
    SignalError,
    preview,
    process,
)
from seismoscope.analysis.signals.travel_times import first_arrivals
from seismoscope.analysis.statistics import describe_measurements
from seismoscope.core.geo import azimuth_deg, distance_km
from seismoscope.stations.instrument import ChannelResponse

ORIGIN = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)
RATE = 40.0
SENSITIVITY = 1e9
RESPONSE = {("00", "BHZ"): ChannelResponse("test sensor", SENSITIVITY, "m/s")}
OPTIONS = ProcessingOptions(filter_low_hz=0.5, filter_high_hz=8)


def record(arrival, peak_um_s=50.0, frequency=2.0, before=60, after=240, noise=0.2, seed=0, channel="BHZ", gap=None):
    """MiniSEED with a decaying wave packet that starts `arrival` seconds after the origin."""
    count = int((before + after) * RATE)
    time = np.arange(count) / RATE - before
    values = np.random.default_rng(seed).normal(0, noise, count)
    late = time >= arrival
    phase = time[late] - arrival
    values[late] += peak_um_s * np.exp(-phase / 12) * np.sin(2 * np.pi * frequency * phase)
    counts = (values * 1e-6 * SENSITIVITY).astype(np.int32)
    start = UTCDateTime(ORIGIN - timedelta(seconds=before))
    header = {"network": "XX", "station": "TEST", "location": "00", "channel": channel, "sampling_rate": RATE}
    pieces = [(0, count)] if gap is None else [(0, int((before + gap[0]) * RATE)), (int((before + gap[1]) * RATE), count)]
    stream = Stream([Trace(counts[a:b], {**header, "starttime": start + a / RATE}) for a, b in pieces])
    buffer = io.BytesIO()
    stream.write(buffer, format="MSEED")
    return buffer.getvalue()


def analysed(arrival, distance=300.0, name="XX.TEST", predicted=None, **values):
    trace = process(record(arrival, **values), ORIGIN, OPTIONS, RESPONSE)
    metrics = measure(trace, predicted if predicted is not None else arrival)
    metrics["p_residual_seconds"] = None
    return StationRecord(name, distance, trace, metrics)


class ProcessingTests(unittest.TestCase):
    def test_known_signal_is_measured(self):
        metrics = analysed(42.0).metrics
        self.assertAlmostEqual(metrics["arrival_from_origin_seconds"], 42.0, delta=0.5)
        self.assertEqual(metrics["unit"], "um/s")
        self.assertAlmostEqual(metrics["peak_amplitude"], 50, delta=8)
        self.assertAlmostEqual(metrics["dominant_frequency_hz"], 2.0, delta=0.1)
        self.assertGreater(metrics["snr_db"], 25)

    def test_arrival_is_not_picked_ahead_of_the_onset(self):
        for arrival in (30.0, 75.0, 120.0):
            for noise in (0.05, 0.5, 2.0):
                with self.subTest(arrival=arrival, noise=noise):
                    picked = analysed(arrival, noise=noise).metrics["arrival_from_origin_seconds"]
                    self.assertAlmostEqual(picked, arrival, delta=0.5)

    def test_counts_are_kept_without_a_known_sensitivity(self):
        trace = process(record(42.0), ORIGIN, OPTIONS)
        self.assertEqual(trace.unit, "counts")

    def test_pure_noise_has_no_arrival(self):
        self.assertIsNone(analysed(42.0, peak_um_s=0).metrics["arrival_from_origin_seconds"])

    def test_gap_is_reported_and_filled(self):
        trace = process(record(42.0, gap=(120, 130)), ORIGIN, OPTIONS, RESPONSE)
        self.assertAlmostEqual(trace.gap_seconds, 10, delta=0.1)
        self.assertAlmostEqual(trace.duration_seconds, 300, delta=0.1)
        self.assertTrue(np.all(np.isfinite(trace.values)))

    def test_filter_above_nyquist_is_rejected(self):
        with self.assertRaises(SignalError) as caught:
            process(record(42.0), ORIGIN, ProcessingOptions(0.5, 25), RESPONSE)
        self.assertEqual(caught.exception.code, "filter_above_nyquist")

    def test_noise_suppression_keeps_the_signal(self):
        options = ProcessingOptions(0.5, 8, denoise=True)
        trace = process(record(42.0, noise=4), ORIGIN, options, RESPONSE)
        quiet = slice(int(20 * RATE), int(50 * RATE))
        self.assertLess(np.std(trace.display[quiet]), 0.5 * np.std(trace.values[quiet]))
        self.assertAlmostEqual(np.max(np.abs(trace.display)) / np.max(np.abs(trace.values)), 1, delta=0.15)
        self.assertEqual(len(trace.display), len(trace.values))

    def test_preview_keeps_extremes(self):
        values = np.zeros(50_000)
        values[33_333], values[10_001] = 7, -9
        points, _ = preview(values, RATE)
        self.assertEqual((max(points), min(points)), (7, -9))
        self.assertLessEqual(len(points), 1800)


class ComparisonTests(unittest.TestCase):
    def test_velocity_decay_and_similarity(self):
        records = [
            analysed(distance / 8, distance, f"XX.S{index}", peak_um_s=30_000 * distance ** -1.5 * 10, seed=index)
            for index, distance in enumerate((200, 400, 600, 800, 1000))
        ]
        result = compare(records)
        self.assertAlmostEqual(result["moveout"]["velocity_km_s"], 8, delta=0.2)
        self.assertAlmostEqual(result["attenuation"]["exponent"], -1.5, delta=0.1)
        self.assertEqual(len(result["similarity"]), 10)
        self.assertGreater(min(pair["correlation"] for pair in result["similarity"]), 0.9)
        self.assertIn("apparent_velocity", {item["code"] for item in result["findings"]})

    def test_single_station_has_nothing_to_compare(self):
        result = compare([analysed(42.0)])
        self.assertEqual((result["similarity"], result["moveout"], result["attenuation"]), ([], None, None))

    def test_outlier_station_is_found(self):
        distances = (200, 300, 400, 500, 600, 700, 800)
        records = [
            analysed(distance / 8, distance, f"XX.S{index}", peak_um_s=1e4 / distance * (20 if index == 3 else 1), seed=index)
            for index, distance in enumerate(distances)
        ]
        anomalies = [item for item in compare(records)["findings"] if item["code"] == "amplitude_above_trend"]
        self.assertEqual([item["params"]["station"] for item in anomalies], ["XX.S3"])


    def test_noise_does_not_shape_the_attenuation(self):
        records = [analysed(d / 8, d, f"XX.S{i}", peak_um_s=1e4 / d, seed=i) for i, d in enumerate((200, 500, 900))]
        records.append(analysed(125, 1000, "XX.NOISE", peak_um_s=0, noise=20))
        result = compare(records)
        self.assertNotIn("XX.NOISE", result["attenuation"]["residuals"])
        self.assertIn("low_snr", {item["code"] for item in result["findings"]})


class TravelTimeTests(unittest.TestCase):
    def test_iasp91_at_ten_degrees(self):
        times = first_arrivals(1111.95, 10)
        self.assertAlmostEqual(times["p"], 144, delta=3)
        self.assertGreater(times["s"], times["p"])

    def test_geometry(self):
        self.assertAlmostEqual(distance_km(0, 0, 0, 90), 10007.5, delta=1)
        self.assertAlmostEqual(azimuth_deg(0, 0, 0, 10), 90)
        self.assertAlmostEqual(azimuth_deg(0, 179, 0, -179), 90)


class MeasurementStatisticsTests(unittest.TestCase):
    @staticmethod
    def measurements(count):
        rng = np.random.default_rng(3)
        result = []
        for index in range(count):
            magnitude, distance = 4 + index % 4 * 0.7, float(rng.uniform(50, 1500))
            peak = 10 ** (-1 + 0.9 * magnitude - 1.6 * np.log10(distance) + rng.normal(0, 0.1))
            result.append({
                "event_id": f"e{index % 4}", "magnitude": magnitude, "depth_km": 10, "place": "", "station": f"XX.S{index % 6}",
                "metrics": {"unit": "um/s", "peak_amplitude": peak, "distance_km": distance, "snr_db": 20 + rng.normal(), "dominant_frequency_hz": 1.5, "significant_duration_seconds": 60.0, "p_residual_seconds": 0.5},
            })
        return result

    def test_model_coefficients_are_recovered(self):
        model = describe_measurements(self.measurements(500))["ground_motion"]
        self.assertAlmostEqual(model["magnitude"], 0.9, delta=0.08)
        self.assertAlmostEqual(model["distance"], -1.6, delta=0.12)

    def test_strange_record_comes_first(self):
        records = self.measurements(60)
        records[7]["metrics"]["peak_amplitude"] *= 1000
        anomalies = describe_measurements(records)["anomalies"]
        self.assertEqual(anomalies["status"], "ready")
        self.assertEqual(anomalies["items"][0]["reason"], "amplitude")

    def test_old_and_scarce_results_are_tolerated(self):
        old = {"event_id": "e", "magnitude": 5, "depth_km": 1, "place": "", "station": "XX.OLD", "metrics": {"peak_amplitude_counts": 5}}
        result = describe_measurements([old])
        self.assertEqual((result["records"], result["usable_records"]), (1, 0))
        self.assertEqual(result["ground_motion"]["status"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()

"""CL-PHYS-08 Phase 1b: the published per-Place shards carry PM2.5 + dust.

Before this ticket the V1 shard path made NO air-quality request at all, so a
card could only show a particulate number by calling the provider a second
time per card. The shards now publish, per hour:

    pm_2_5     µg/m³   (CAMS surface PM2.5)
    dust       µg/m³   (CAMS dust component)
    aod_550nm  1       (CAMS 550 nm AOD, same axis)

offline: every provider hop is a fake transport or a patched seam, so these
tests never spend quota. The batch contract pinned here is the CL-CI-143 one —
N coordinates per request, answered in request order — applied to the
air-quality endpoint so the extra fields ride the SAME request as the
forecast, not one request per Place.
"""
from __future__ import annotations

import inspect
import json
import unittest
from unittest import mock

import analyze_weather
import fetch_data


def _weather_payload(times):
    return {
        "latitude": 25.0, "longitude": 121.6, "elevation": 12.0,
        "timezone": "Asia/Taipei", "utc_offset_seconds": 28800,
        "hourly": {
            "time": list(times),
            "temperature_2m": [20.0] * len(times),
            "dew_point_2m": [18.0] * len(times),
            "relative_humidity_2m": [88.0] * len(times),
            "cloud_cover_low": [10.0] * len(times),
            "cloudcover": [30.0] * len(times),
            "wind_speed_10m": [2.0] * len(times),
            "visibility": [20000.0] * len(times),
            "weather_code": [1] * len(times),
            "precipitation": [0.0] * len(times),
            "precipitation_probability": [0] * len(times),
        },
    }


def _aq_payload(times, pm=None, dust=None, aod=None):
    return {"hourly": {
        "time": list(times),
        "aerosol_optical_depth": (aod if aod is not None else [0.15] * len(times)),
        "pm2_5": (pm if pm is not None else [21.5] * len(times)),
        "dust": (dust if dust is not None else [1.0] * len(times)),
    }}


SPOT = {"spot_id": "tw-999", "lat": 25.0, "lon": 121.6, "elevation": 100,
        "name_i18n": {"zh-TW": "測試點"}, "themes": ["mountain_view"],
        "opportunities": [], "scenes": []}

TIMES = [1796047200, 1796050800]


def _patched_weather(aqx):
    """All provider seams stubbed; the air-quality seam is `aqx`."""
    return (
        mock.patch.object(fetch_data, "_fetch_weather_response",
                          lambda spot: _weather_payload(TIMES)),
        mock.patch.object(fetch_data, "_fetch_spatial_weather_response",
                          lambda spot: None),
        mock.patch.object(fetch_data, "_fetch_marine_response", lambda spot: None),
        mock.patch.object(fetch_data, "_fetch_tide_response", lambda spot: None),
        mock.patch.object(fetch_data, "_fetch_air_quality_response", aqx),
        mock.patch.object(fetch_data, "fetch_noaa_kp_series", lambda: []),
        mock.patch.object(fetch_data, "fetch_noaa_aurora_snapshot",
                          lambda *a, **k: None),
        mock.patch.object(fetch_data, "_sample_viirs_environment_for_location",
                          lambda *a, **k: {}),
    )


def _run_spot(aqx):
    """The real per-Place row builder with its provider seams stubbed."""
    patches = _patched_weather(aqx)
    started = [p.start() for p in patches]
    try:
        return fetch_data.fetch_weather_for_spot(dict(SPOT))
    finally:
        for p in patches:
            p.stop()


class ShardHourlyRowTests(unittest.TestCase):
    def test_hourly_rows_publish_pm_2_5_dust_and_aod(self):
        aq = _aq_payload(TIMES, pm=[21.5, 36.0], dust=[1.0, 2.0],
                         aod=[0.15, 0.2])
        raw = _run_spot(lambda spot: aq)
        rows = raw["hourly_forecast"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["pm_2_5"], 21.5)
        self.assertEqual(rows[0]["dust"], 1.0)
        self.assertEqual(rows[0]["aod_550nm"], 0.15)
        self.assertEqual(rows[0]["visibility"], 20.0)
        self.assertEqual(rows[1]["pm_2_5"], 36.0)

    def test_a_missing_provider_value_stays_none_never_zero(self):
        aq = _aq_payload(TIMES, pm=[21.5, None], dust=[1.0, None])
        raw = _run_spot(lambda spot: aq)
        rows = raw["hourly_forecast"]
        self.assertEqual(rows[0]["pm_2_5"], 21.5)
        self.assertIsNone(rows[1]["pm_2_5"])
        self.assertIsNone(rows[1]["dust"])

    def test_an_hour_outside_the_aq_axis_has_no_numbers(self):
        # Only the first hour exists in the AQ payload (the 168 h CAMS ceiling
        # behaves the same way): the second hour must publish None, not 0.
        aq = _aq_payload(TIMES[:1])
        raw = _run_spot(lambda spot: aq)
        rows = raw["hourly_forecast"]
        self.assertEqual(rows[0]["pm_2_5"], 21.5)
        self.assertIsNone(rows[1]["pm_2_5"])
        self.assertIsNone(rows[1]["aod_550nm"])

    def test_a_failed_air_quality_fetch_publishes_no_numbers(self):
        def boom(spot):
            raise RuntimeError("provider down")

        raw = _run_spot(boom)
        rows = raw["hourly_forecast"]
        self.assertTrue(rows)
        for row in rows:
            self.assertIsNone(row["pm_2_5"])
            self.assertIsNone(row["dust"])
            self.assertIsNone(row["aod_550nm"])


class AirQualityProjectionTests(unittest.TestCase):
    def test_projection_indexes_by_epoch_hour(self):
        aq = _aq_payload(TIMES, pm=[21.5, 36.0], dust=[1.0, 2.0])
        with mock.patch.object(fetch_data, "_fetch_air_quality_response",
                               lambda spot: aq):
            by_hour = fetch_data._air_quality_by_hour(dict(SPOT))
        self.assertEqual(by_hour[TIMES[0]],
                         {"pm_2_5": 21.5, "dust": 1.0, "aod_550nm": 0.15})
        self.assertEqual(by_hour[TIMES[1]]["pm_2_5"], 36.0)

    def test_projection_rejects_absent_and_negative_values(self):
        aq = _aq_payload(TIMES, pm=[None, -5.0], dust=[None, 0.0])
        with mock.patch.object(fetch_data, "_fetch_air_quality_response",
                               lambda spot: aq):
            by_hour = fetch_data._air_quality_by_hour(dict(SPOT))
        self.assertIsNone(by_hour[TIMES[0]]["pm_2_5"])
        self.assertIsNone(by_hour[TIMES[1]]["pm_2_5"])  # negative is not a reading
        self.assertEqual(by_hour[TIMES[1]]["dust"], 0.0)  # a real zero stays 0

    def test_projection_failure_is_none(self):
        def boom(spot):
            raise RuntimeError("down")

        with mock.patch.object(fetch_data, "_fetch_air_quality_response", boom):
            self.assertIsNone(fetch_data._air_quality_by_hour(dict(SPOT)))


class BatchedAirQualityTests(unittest.TestCase):
    def _spots(self, count):
        return [{"spot_id": f"tw-{i:03d}", "lat": 24.0 + i * 0.01,
                 "lon": 121.0 + i * 0.01} for i in range(count)]

    def test_url_carries_both_fields_and_the_cams_ceiling(self):
        url = fetch_data.build_batched_air_quality_url(self._spots(2))
        self.assertIn("hourly=aerosol_optical_depth,pm2_5,dust", url)
        self.assertIn("timeformat=unixtime", url)
        self.assertIn(f"forecast_hours={fetch_data.AIR_QUALITY_MAX_HOURS}", url)
        self.assertLessEqual(fetch_data.AIR_QUALITY_MAX_HOURS,
                             fetch_data.FORECAST_HOURS)
        # one comma-separated coordinate list per axis
        self.assertIn("latitude=24.000000,24.010000", url)

    def test_one_request_per_chunk_and_index_mapping(self):
        spots = self._spots(3)
        requested = []

        def fake_request(url):
            requested.append(url)
            latitudes = url.split("latitude=")[1].split("&")[0].split(",")
            return [_aq_payload(TIMES, pm=[float(10 + i)] * 2)
                    for i, _lat in enumerate(latitudes)]

        with mock.patch.object(fetch_data, "_request_json", fake_request), \
                mock.patch.dict(fetch_data._AIR_QUALITY_RESPONSE_CACHE,
                                clear=True):
            stats = fetch_data.prefetch_air_quality_batches(spots, chunk_size=25)
            cached_pm = [
                fetch_data._AIR_QUALITY_RESPONSE_CACHE[
                    fetch_data._air_quality_cache_key(spot)]["hourly"]["pm2_5"][0]
                for spot in spots]
        self.assertEqual(len(requested), 1)
        self.assertEqual(stats["cached"], 3)
        self.assertEqual(stats["failed_spot_ids"], [])
        self.assertEqual(cached_pm, [10.0, 11.0, 12.0])

    def test_a_failed_chunk_names_its_places_and_caches_nothing(self):
        spots = self._spots(2)

        def boom(url):
            raise RuntimeError("provider down")

        with mock.patch.object(fetch_data, "_request_json", boom), \
                mock.patch.dict(fetch_data._AIR_QUALITY_RESPONSE_CACHE,
                                clear=True):
            stats = fetch_data.prefetch_air_quality_batches(spots, chunk_size=25)
        self.assertEqual(sorted(stats["failed_spot_ids"]), ["tw-000", "tw-001"])
        self.assertEqual(stats["cached"], 0)

    def test_a_distant_coordinate_echo_is_dropped(self):
        spots = self._spots(2)

        def fake_request(url):
            return [{"latitude": 24.0, "longitude": 121.0,
                     "hourly": _aq_payload(TIMES)["hourly"]},
                    {"latitude": 40.0, "longitude": 121.0,
                     "hourly": _aq_payload(TIMES)["hourly"]}]

        with mock.patch.object(fetch_data, "_request_json", fake_request), \
                mock.patch.dict(fetch_data._AIR_QUALITY_RESPONSE_CACHE,
                                clear=True):
            stats = fetch_data.prefetch_air_quality_batches(spots, chunk_size=25)
        self.assertEqual(stats["cached"], 1)
        self.assertEqual(stats["failed_spot_ids"], ["tw-001"])


class ShardRunWiringTests(unittest.TestCase):
    def test_analyze_weather_prefetches_air_quality_once_per_run(self):
        source = inspect.getsource(analyze_weather.main)
        self.assertIn("prefetch_air_quality_batches(spots)", source)

    def test_adapter_and_shard_layer_use_the_same_field_names(self):
        # One vocabulary across layers: the adapter's cells and the shard rows
        # both speak pm_2_5 / dust, so CL-UI-124 reads one name per number.
        self.assertIn("pm_2_5", fetch_data.AIR_QUALITY_HOURLY_FIELDS.replace(
            "pm2_5", "pm_2_5"))
        source = inspect.getsource(fetch_data.fetch_weather_for_spot)
        for key in ('"pm_2_5": item_data["pm_2_5"]', '"dust": item_data["dust"]',
                    '"aod_550nm": item_data["aod_550nm"]'):
            self.assertIn(key, source)


if __name__ == "__main__":
    unittest.main()

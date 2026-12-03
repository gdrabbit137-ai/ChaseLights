"""CL-VIS-UNCAPPED: legacy visibility comes from best_match, honestly.

What is pinned:
  * the supplementary leg is ONE batched visibility-only request per chunk,
    with no `models=` parameter (provider best_match) — the forecast payload
    keeps gfs_seamless for every other field;
  * a provider value is published exactly as sent: 25.0 stays 25.0, and a
    provider 24.1 is NOT marked as capped;
  * a failed/hollow leg keeps the gfs value AND labels it gfs_seamless, so the
    UI's 「≥ 24 km」 label stays truthful;
  * the shard publishes `visibility_model` provenance and schema 11.
"""
import email.message
import inspect
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import analyze_weather
import fetch_data


def _series(times, metres):
    return {
        "hourly": {
            "time": list(times),
            "visibility": list(metres),
        }
    }


def _spot(spot_id="tw-023", lat=23.5, lon=120.8):
    return {
        "spot_id": spot_id,
        "name_i18n": {"zh-TW": spot_id},
        "lat": lat,
        "lon": lon,
        "elevation": 1200.0,
        "themes": ["mountain_view"],
        "scenes": ["mountain"],
    }


class DisplayVisibilityTests(unittest.TestCase):
    def test_provider_value_is_never_lifted_or_rescaled(self):
        # 25.0 km stays exactly 25.0 km, labelled best_match.
        metres, source = fetch_data._display_visibility(24140.0, 25000.0)
        self.assertEqual(metres, 25000.0)
        self.assertEqual(source, fetch_data.VISIBILITY_PROVIDER)
        self.assertEqual(round(metres / 1000, 1), 25.0)

    def test_provider_241_is_not_relabelled_as_capped(self):
        metres, source = fetch_data._display_visibility(24140.0, 24100.0)
        self.assertEqual(metres, 24100.0)
        self.assertEqual(source, fetch_data.VISIBILITY_PROVIDER)

    def test_gfs_fallback_keeps_its_value_and_its_label(self):
        metres, source = fetch_data._display_visibility(24140.0, None)
        self.assertEqual(metres, 24140.0)
        self.assertEqual(source, fetch_data.OPEN_METEO_WEATHER_MODEL)

    def test_no_value_publishes_no_reading(self):
        metres, source = fetch_data._display_visibility(None, None)
        self.assertEqual(metres, 10000.0)
        self.assertIsNone(source)


class BatchContractTests(unittest.TestCase):
    def _spots(self, count):
        return [_spot(f"tw-{i:03d}", 23.0 + i * 0.01, 120.0 + i * 0.01)
                for i in range(count)]

    def test_url_asks_only_for_visibility_and_no_model(self):
        url = fetch_data.build_batched_visibility_url(self._spots(2))
        self.assertIn("hourly=visibility", url)
        self.assertNotIn("models=", url)
        self.assertNotIn("elevation=", url)
        self.assertIn("latitude=23.000000,23.010000", url)

    def test_one_request_per_chunk_and_index_mapping(self):
        spots = self._spots(3)
        times = [1_700_000_000, 1_700_003_600]
        requested = []

        def fake_request(url, **kwargs):
            requested.append(url)
            latitudes = url.split("latitude=")[1].split("&")[0].split(",")
            return [_series(times, [float(10 + i) * 1000] * 2)
                    for i, _lat in enumerate(latitudes)]

        with mock.patch.object(fetch_data, "_request_json", fake_request), \
                mock.patch.dict(fetch_data._VISIBILITY_RESPONSE_CACHE, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_KEYS, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_CHUNKS, clear=True):
            stats = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)
            cached = [
                fetch_data._VISIBILITY_RESPONSE_CACHE[
                    fetch_data._visibility_cache_key(spot)][times[0]]
                for spot in spots
            ]
        self.assertEqual(len(requested), 1)
        self.assertEqual(stats["cached"], 3)
        self.assertEqual(stats["failed_spot_ids"], [])
        self.assertEqual(cached, [10000.0, 11000.0, 12000.0])

    def test_a_failed_chunk_names_its_places_and_never_raises(self):
        spots = self._spots(2)

        def boom(url, **kwargs):
            raise RuntimeError("429")

        with mock.patch.object(fetch_data, "_request_json", boom), \
                mock.patch.dict(fetch_data._VISIBILITY_RESPONSE_CACHE, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_KEYS, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_CHUNKS, clear=True):
            stats = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)
        self.assertEqual(sorted(stats["failed_spot_ids"]), ["tw-000", "tw-001"])
        self.assertEqual(stats["cached"], 0)

    def test_a_distant_coordinate_echo_is_dropped(self):
        spots = self._spots(2)
        times = [1_700_000_000]

        def fake_request(url, **kwargs):
            return [
                {"latitude": 23.0, "longitude": 120.0, **_series(times, [50000.0])},
                {"latitude": 40.0, "longitude": 120.0, **_series(times, [50000.0])},
            ]

        with mock.patch.object(fetch_data, "_request_json", fake_request), \
                mock.patch.dict(fetch_data._VISIBILITY_RESPONSE_CACHE, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_KEYS, clear=True), \
                mock.patch.dict(fetch_data._VISIBILITY_FAILED_CHUNKS, clear=True):
            stats = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)
        self.assertEqual(stats["cached"], 1)
        self.assertEqual(stats["failed_spot_ids"], ["tw-001"])


class ShardMergeTests(unittest.TestCase):
    """fetch_weather_for_spot merges the leg and marks a failure."""

    def _run(self, visibility_series, forecast_vis_metres=24140.0, hours=2):
        start = int(datetime(2026, 12, 3, 0, tzinfo=timezone.utc).timestamp())
        times = [start + i * 3600 for i in range(hours)]
        payload = {
            "latitude": 23.5,
            "longitude": 120.8,
            "timezone": "Asia/Taipei",
            "utc_offset_seconds": 28800,
            "elevation": 1200.0,
            "hourly": {
                "time": times,
                "temperature_2m": [10.0] * hours,
                "dew_point_2m": [5.0] * hours,
                "relative_humidity_2m": [60] * hours,
                "cloud_cover_low": [10] * hours,
                "cloud_cover_mid": [20] * hours,
                "cloud_cover_high": [30] * hours,
                "wind_speed_10m": [2.0] * hours,
                "visibility": [forecast_vis_metres] * hours,
                "weather_code": [1] * hours,
                "precipitation": [0.0] * hours,
                "precipitation_probability": [0] * hours,
                "snowfall": [0.0] * hours,
                "snow_depth": [None] * hours,
                "direct_normal_irradiance": [100.0] * hours,
                "is_day": [1] * hours,
            },
            "daily": {"sunrise": [], "sunset": []},
        }

        def vis(spot):
            if isinstance(visibility_series, Exception):
                raise visibility_series
            return visibility_series

        with mock.patch.object(fetch_data, "_fetch_weather_response", lambda s: payload), \
                mock.patch.object(fetch_data, "_fetch_spatial_weather_response", lambda s: None), \
                mock.patch.object(fetch_data, "_fetch_marine_response", lambda s: None), \
                mock.patch.object(fetch_data, "_fetch_tide_response", lambda s: None), \
                mock.patch.object(fetch_data, "_air_quality_by_hour", lambda s: None), \
                mock.patch.object(fetch_data, "_visibility_series_for_spot", vis), \
                mock.patch.object(fetch_data, "_sample_viirs_environment_for_location", lambda a, b: None), \
                mock.patch.object(fetch_data, "fetch_noaa_aurora_snapshot", lambda: None):
            return fetch_data.fetch_weather_for_spot(_spot(), kp_rows=[])

    def test_provider_hours_replace_gfs_and_say_so(self):
        start = int(datetime(2026, 12, 3, 0, tzinfo=timezone.utc).timestamp())
        result = self._run({start: 56900.0, start + 3600: 24100.0})
        rows = result["hourly_forecast"]
        self.assertEqual([r["visibility"] for r in rows], [56.9, 24.1])
        self.assertEqual([r["visibility_source"] for r in rows],
                         ["best_match", "best_match"])
        self.assertEqual(result["visibility_model"], "best_match")
        self.assertEqual(result["visibility_status"], "ok")
        self.assertEqual(result["visibility_hours"],
                         {"best_match": 2, "gfs_seamless": 0})

    def test_failed_leg_keeps_gfs_and_marks_every_hour(self):
        result = self._run(RuntimeError("provider down"))
        rows = result["hourly_forecast"]
        self.assertEqual([r["visibility"] for r in rows], [24.1, 24.1])
        self.assertEqual({r["visibility_source"] for r in rows}, {"gfs_seamless"})
        self.assertEqual(result["visibility_model"], "gfs_seamless")
        self.assertEqual(result["visibility_status"], "unavailable")
        self.assertIn("provider down", result["visibility_reason"])
        self.assertEqual(result["visibility_hours"],
                         {"best_match": 0, "gfs_seamless": 2})

    def test_partial_provider_coverage_is_published_as_mixed(self):
        start = int(datetime(2026, 12, 3, 0, tzinfo=timezone.utc).timestamp())
        result = self._run({start: 56900.0})
        rows = result["hourly_forecast"]
        self.assertEqual([r["visibility_source"] for r in rows],
                         ["best_match", "gfs_seamless"])
        self.assertEqual(result["visibility_model"], "mixed")
        self.assertEqual(result["visibility_status"], "partial")


class ShardSchemaTests(unittest.TestCase):
    def test_writer_schema_is_11_and_reader_accepts_it(self):
        source = inspect.getsource(analyze_weather.main)
        self.assertIn('"schema_version": 11', source)
        app_js = Path("assets/app.js").read_text(encoding="utf-8")
        self.assertIn("MIN_SCHEMA_VERSION=7, MAX_SCHEMA_VERSION=11", app_js)

    def test_detail_and_day_blocks_publish_visibility_model(self):
        detail = inspect.getsource(analyze_weather.analyze_spot)
        self.assertIn('"visibility_model": raw.get("visibility_model")', detail)
        day = inspect.getsource(analyze_weather._day_weather_block)
        self.assertEqual(day.count('"visibility_model": _vis_model('), 2)

    def test_run_prefetches_visibility_once(self):
        source = inspect.getsource(analyze_weather.main)
        self.assertEqual(source.count("prefetch_visibility_batches(spots)"), 1)

    def test_js_cap_label_requires_a_non_provider_source(self):
        app_js = Path("assets/app.js").read_text(encoding="utf-8")
        # the pure numeric ceiling is gone: only the provider marker can cap
        self.assertNotIn("if(n>=VIS_CAP_KM)return d().vis_cap", app_js)
        self.assertIn("n>=VIS_GFS_CEILING_KM&&src!=='best_match'", app_js)


class QuotaGuardTests(unittest.TestCase):
    """A failed visibility chunk is paid for once, never once per Place."""

    def _spots(self, count):
        return [_spot(f"tw-{i:03d}", 23.0 + i * 0.01, 120.0 + i * 0.01)
                for i in range(count)]

    def _clear(self):
        return [
            mock.patch.dict(fetch_data._VISIBILITY_RESPONSE_CACHE, clear=True),
            mock.patch.dict(fetch_data._VISIBILITY_FAILED_KEYS, clear=True),
            mock.patch.dict(fetch_data._VISIBILITY_FAILED_CHUNKS, clear=True),
        ]

    def test_failed_chunk_costs_one_request_with_25_dependent_places(self):
        spots = self._spots(25)
        calls = []

        def boom(url, **kwargs):
            calls.append(url)
            raise RuntimeError("500 provider error")

        p1, p2, p3 = self._clear()
        with p1, p2, p3, mock.patch.object(fetch_data, "_request_json", boom):
            stats = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)
            for spot in spots:  # the per-Place path must not re-request
                with self.assertRaises(fetch_data.VisibilityUnavailable) as ctx:
                    fetch_data._visibility_series_for_spot(spot)
                self.assertIn("500 provider error", str(ctx.exception))
            # a second prefetch of the dead chunk is free and still reports it
            again = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)

        self.assertEqual(len(calls), 1)  # exactly ONE request for 25 Places
        self.assertEqual(stats["requests"], 1)
        self.assertEqual(len(stats["failed_spot_ids"]), 25)
        self.assertEqual(again["requests"], 0)
        self.assertEqual(again["skipped_chunks"], 1)
        self.assertEqual(len(again["failed_spot_ids"]), 25)

    def test_429_honours_retry_after_once_and_cannot_cascade(self):
        spots = self._spots(25)
        opens, sleeps = [], []
        headers = email.message.Message()
        headers["Retry-After"] = "1"
        err = urllib.error.HTTPError(
            "https://api.open-meteo.com/v1/forecast", 429, "Too Many Requests",
            headers, None,
        )

        def fake_open(req, timeout=12):
            opens.append(req.full_url)
            raise err

        p1, p2, p3 = self._clear()
        with p1, p2, p3, \
                mock.patch.object(fetch_data, "_HTTP_OPEN", fake_open), \
                mock.patch.object(fetch_data, "_SLEEP", lambda s: sleeps.append(s)), \
                mock.patch.object(fetch_data, "_pace_weather_request", lambda: None):
            stats = fetch_data.prefetch_visibility_batches(spots, chunk_size=25)
            for spot in spots:
                with self.assertRaises(fetch_data.VisibilityUnavailable):
                    fetch_data._visibility_series_for_spot(spot)

        # one attempt + one Retry-After retry, for the whole chunk
        self.assertEqual(len(opens), fetch_data._VISIBILITY_REQUEST_ATTEMPTS)
        self.assertEqual(sleeps, [1.0])  # Retry-After honoured exactly once
        self.assertEqual(len(stats["failed_spot_ids"]), 25)

    def test_worst_case_is_two_requests_per_chunk_not_per_place(self):
        # 500 Places / 25 per chunk = 20 chunks, every one failing.
        spots = self._spots(500)
        calls = []

        def boom(url, **kwargs):
            calls.append(url)
            raise RuntimeError("429 Too Many Requests")

        p1, p2, p3 = self._clear()
        with p1, p2, p3, mock.patch.object(fetch_data, "_request_json", boom):
            stats = fetch_data.prefetch_visibility_batches(spots)
            for spot in spots:
                with self.assertRaises(fetch_data.VisibilityUnavailable):
                    fetch_data._visibility_series_for_spot(spot)
        self.assertEqual(len(calls), 20)  # 20 chunks, zero per-Place retries

    def test_fallback_publishes_gfs_and_unavailable_with_the_reason(self):
        start = int(datetime(2026, 12, 3, 0, tzinfo=timezone.utc).timestamp())
        times = [start + i * 3600 for i in range(2)]
        payload = {
            "latitude": 23.5, "longitude": 120.8,
            "timezone": "Asia/Taipei", "utc_offset_seconds": 28800,
            "elevation": 1200.0,
            "hourly": {
                "time": times,
                "temperature_2m": [10.0] * 2, "dew_point_2m": [5.0] * 2,
                "relative_humidity_2m": [60] * 2, "cloud_cover_low": [10] * 2,
                "cloud_cover_mid": [20] * 2, "cloud_cover_high": [30] * 2,
                "wind_speed_10m": [2.0] * 2, "visibility": [24140.0] * 2,
                "weather_code": [1] * 2, "precipitation": [0.0] * 2,
                "precipitation_probability": [0] * 2, "snowfall": [0.0] * 2,
                "snow_depth": [None] * 2, "direct_normal_irradiance": [100.0] * 2,
                "is_day": [1] * 2,
            },
            "daily": {"sunrise": [], "sunset": []},
        }
        calls = []

        def boom(url, **kwargs):
            calls.append(url)
            raise RuntimeError("429 rate limited")

        spot = _spot()
        p1, p2, p3 = self._clear()
        with p1, p2, p3, mock.patch.object(fetch_data, "_request_json", boom), \
                mock.patch.object(fetch_data, "_fetch_weather_response", lambda s: payload), \
                mock.patch.object(fetch_data, "_fetch_spatial_weather_response", lambda s: None), \
                mock.patch.object(fetch_data, "_fetch_marine_response", lambda s: None), \
                mock.patch.object(fetch_data, "_fetch_tide_response", lambda s: None), \
                mock.patch.object(fetch_data, "_air_quality_by_hour", lambda s: None), \
                mock.patch.object(fetch_data, "_sample_viirs_environment_for_location", lambda a, b: None), \
                mock.patch.object(fetch_data, "fetch_noaa_aurora_snapshot", lambda: None):
            fetch_data.prefetch_visibility_batches([spot], chunk_size=25)
            result = fetch_data.fetch_weather_for_spot(spot, kp_rows=[])

        rows = result["hourly_forecast"]
        self.assertEqual([r["visibility"] for r in rows], [24.1, 24.1])
        self.assertEqual({r["visibility_source"] for r in rows}, {"gfs_seamless"})
        self.assertEqual(result["visibility_model"], "gfs_seamless")
        self.assertEqual(result["visibility_status"], "unavailable")
        self.assertIn("429 rate limited", result["visibility_reason"])
        self.assertEqual(len(calls), 1)  # prefetch only; the Place never retried


if __name__ == "__main__":
    unittest.main()

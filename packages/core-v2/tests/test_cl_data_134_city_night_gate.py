"""CL-DATA-134 part 2: the CL-PHYS-05 gate on the three new city_night records.

The new opportunities (tw-020-P05 埔里盆地, tw-022-P05 嘉南平原/仁義潭,
tw-023-P04 嘉義/中埔) are ground-judged subjects: the lit town below is the
subject. The owner's standing rule for `city_night` (CL-PHYS-05) is:

  * REQUIRED `cloud_cover_low <= 30` — high cirrus must never veto an hour;
  * `cloud_cover_mid` is a QUALITY weight only;
  * `cloud_cover_total` is NOT a gate at all;
  * sun elevation <= -6 deg for the whole hour bucket (civil darkness);
  * precipitation < 0.2 mm/h.

The 31-50 % low-cloud band declared by the template (`MARGINAL_BANDS`, pinned in
test_cl_phys_05_city_night_cloud.py) still applies: a 45 % low deck fails the
REQUIRED clause and can never reach the recommend tier, but the hour survives as
○ 可拍 rather than being vetoed outright; 55 % is a hard veto. That is the
owner's band, not a loosening of the gate.

Fixtures are fixed coordinates + fixed UTC instants with a stubbed provider.
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"

spec = importlib.util.spec_from_file_location(
    "evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch"] = eb
spec.loader.exec_module(eb)

sys.path.insert(0, str(ROOT / "packages/models-v2"))
import astro_hourly  # noqa: E402

START = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)
HOURS = 48

NEW = {
    "tw-020": ("tw-020-P05", 10.0),
    "tw-022": ("tw-022-P05", 15.0),
    "tw-023": ("tw-023-P04", 26.0),
}


def available(value):
    return {"value": value, "state": "AVAILABLE", "reason_code": None}


def weather(low=0.0, mid=0.0, high=95.0, total=95.0, vis=45.0, precip=0.0):
    return {
        "temperature_2m": available(21.0),
        "dew_point_2m": available(16.0),
        "relative_humidity_2m": available(70.0),
        "cloud_cover_low": available(low),
        "cloud_cover_mid": available(mid),
        "cloud_cover_high": available(high),
        "cloud_cover_total": available(total),
        "cloud_cover_mid_and_high": available(max(mid, high)),
        "wind_speed_10m": available(2.0),
        "visibility": available(vis),
        "precipitation": available(precip),
        "precipitation_probability": available(0.0),
        "relative_humidity_925hpa": available(70.0),
        "relative_humidity_850hpa": available(60.0),
        "wind_speed_850hpa": available(3.0),
        "aod_550nm": available(0.17),
    }


def artifact(lat, lon, values):
    rows = [{"valid_at_utc": (START + timedelta(hours=i))
             .strftime("%Y-%m-%dT%H:%M:%SZ"), "values": dict(values)}
            for i in range(HOURS)]
    return {
        "adapter_version": "open-meteo-batch-0.1", "provider": "open-meteo",
        "place_coordinate": {"latitude": lat, "longitude": lon},
        "grid": {"latitude": round(lat, 2), "longitude": round(lon, 2),
                 "elevation_m": 9.0},
        "retrieved_at_utc": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [
            {"source_url": "stub://forecast", "source_sha256": "0" * 64,
             "kind": "forecast", "fields": []},
            {"source_url": "stub://air-quality", "source_sha256": "0" * 64,
             "kind": "air_quality", "fields": []}],
        "freshness_policy": {}, "notes": {}, "hours": rows,
    }


_RUNS = {}


def run_place(place_id, values):
    key = (place_id, tuple(sorted((name, cell.get("value"))
                                  for name, cell in values.items())))
    if key in _RUNS:
        return _RUNS[key]
    doc = next(d for d in eb.load_contracted() if d["place_id"] == place_id)
    coordinate = eb.coordinate_of(doc)
    assert coordinate is not None, place_id
    lat, lon = coordinate[0], coordinate[1]
    scratch = Path(tempfile.mkdtemp(prefix=f"cl-data134-{place_id}-"))

    def fake_fetch(lat_, lon_, forecast_hours):
        return artifact(lat, lon, values)

    out = scratch / "bundle.json"
    argv = ["evaluate_batch.py", "--forecast-hours", str(HOURS),
            "--only-place-id", place_id, "--out", str(out),
            "--archive", str(scratch / "archive"),
            "--details-dir", str(scratch / "details")]
    with mock.patch.object(eb.adapter, "fetch_places",
                           lambda coords, hours: [fake_fetch(lat, lon, hours)
                                                  for lat, lon in coords]), \
            mock.patch.object(eb.adapter, "fetch_trailing_precipitation",
                              lambda *a, **k: ([0.0] * 72, "stub://past",
                                               "0" * 64)), \
            mock.patch.object(sys, "argv", argv):
        eb.main()
    bundle = json.loads(out.read_text(encoding="utf-8"))
    _RUNS[key] = bundle
    return bundle


def opportunity(bundle, oid):
    return next(o for place in bundle["places"] for o in place["opportunities"]
                if o["opportunity_id"] == oid)


def day(opp, iso_date="2026-11-28"):
    return next(d for d in opp["days"] if d["local_date"] == iso_date)


def geodesic(lat1, lon1, lat2, lon2):
    """WGS84 Vincenty inverse -> (distance_m, initial_bearing_deg)."""
    a, f = 6378137.0, 1 / 298.257223563
    b = (1 - f) * a
    L = math.radians(lon2 - lon1)
    U1 = math.atan((1 - f) * math.tan(math.radians(lat1)))
    U2 = math.atan((1 - f) * math.tan(math.radians(lat2)))
    sU1, cU1 = math.sin(U1), math.cos(U1)
    sU2, cU2 = math.sin(U2), math.cos(U2)
    lam = L
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(cU2 * sl, cU1 * sU2 - sU1 * cU2 * cl)
        if ss == 0.0:
            return 0.0, None
        cs = sU1 * sU2 + cU1 * cU2 * cl
        sig = math.atan2(ss, cs)
        sa = cU1 * cU2 * sl / ss
        c2a = 1 - sa * sa
        c2sm = cs - 2 * sU1 * sU2 / c2a if c2a else 0.0
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        prev = lam
        lam = (L + (1 - C) * f * sa
               * (sig + C * ss * (c2sm + C * cs * (-1 + 2 * c2sm ** 2))))
        if abs(lam - prev) < 1e-12:
            break
    u2 = c2a * (a * a - b * b) / (b * b)
    A = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    dsig = B * ss * (c2sm + B / 4 * (cs * (-1 + 2 * c2sm ** 2)
                                     - B / 6 * c2sm * (-3 + 4 * ss ** 2)
                                     * (-3 + 4 * c2sm ** 2)))
    return b * A * (sig - dsig), math.degrees(
        math.atan2(cU2 * math.sin(lam),
                   cU1 * sU2 - sU1 * cU2 * math.cos(lam))) % 360


class HighCirrusTests(unittest.TestCase):
    """CL-PHYS-05: a 100 % cirrus / 5 % low-cloud night is NOT vetoed."""

    def test_cirrus_100_low_5_is_satisfied_and_recommended(self):
        for place, (oid, _floor) in NEW.items():
            opp = opportunity(run_place(place, weather(low=5.0, mid=0.0,
                                                       high=100.0, total=100.0)),
                              oid)
            d = day(opp)
            self.assertEqual(d["state"], "GUIDANCE_SATISFIED",
                             f"{oid}: {d['hour_counts']}")
            self.assertTrue(d["good_hours"], oid)
            tiers = {h.get("tier_v2") for h in (d.get("good_hours_v2") or [])}
            self.assertEqual(tiers, {"recommend"}, oid)
            self.assertEqual(d["marginal_hours"], [], oid)

    def test_total_cloud_is_not_a_condition_at_all(self):
        for place, (oid, _floor) in NEW.items():
            opp = opportunity(run_place(place, weather(low=5.0, total=100.0)), oid)
            metrics = {c["metric"] for c in day(opp)["conditions"]}
            self.assertNotIn("cloud_cover_total", metrics, oid)
            self.assertIn("cloud_cover_low", metrics, oid)

    def test_mid_cloud_is_a_quality_weight_only(self):
        for place, (oid, _floor) in NEW.items():
            opp = opportunity(run_place(place, weather(low=5.0, mid=100.0,
                                                       high=0.0, total=100.0)),
                              oid)
            d = day(opp)
            mid = next(c for c in d["conditions"] if c["metric"] == "cloud_cover_mid")
            self.assertEqual(mid["role"], "QUALITY", oid)
            # heavy mid cloud scores lower but never vetoes the hour
            self.assertEqual(d["state"], "GUIDANCE_SATISFIED", oid)


class LowCloudGateTests(unittest.TestCase):
    """The low deck IS the gate — with the template's 31-50 % band honoured."""

    def test_low_cloud_45_fails_the_required_clause_and_never_recommends(self):
        for place, (oid, _floor) in NEW.items():
            opp = opportunity(run_place(place, weather(low=45.0, mid=0.0,
                                                       high=0.0, total=45.0)),
                              oid)
            d = day(opp)
            low = next(c for c in d["conditions"] if c["metric"] == "cloud_cover_low")
            self.assertEqual(low["role"], "REQUIRED", oid)
            self.assertEqual(low["day_verdict"], "FAIL", oid)
            tiers = {h.get("tier_v2") for h in (d.get("good_hours_v2") or [])}
            self.assertTrue(tiers, oid)
            self.assertNotIn("recommend", tiers, oid)
            self.assertEqual(tiers, {"good"}, oid)
            # every surviving hour is a marginal ○ 可拍 hour
            self.assertEqual(sorted(d["marginal_hours"]), sorted(d["good_hours"]), oid)

    def test_low_cloud_55_is_a_hard_veto(self):
        for place, (oid, _floor) in NEW.items():
            opp = opportunity(run_place(place, weather(low=55.0, mid=0.0,
                                                       high=0.0, total=55.0)),
                              oid)
            d = day(opp)
            self.assertEqual(d["state"], "UNFAVORABLE", f"{oid}: {d['hour_counts']}")
            self.assertEqual(d["good_hours"], [], oid)
            self.assertEqual(d["marginal_hours"], [], oid)


class SunWindowTests(unittest.TestCase):
    """Sun -3 deg is not the night window; -12 deg is (civil darkness, CL-UI-23)."""

    def setUp(self):
        doc = json.loads((OPPS / "tw-020-P05.json").read_text(encoding="utf-8"))
        self.condition = next(c for c in doc["condition_contract"]["conditions"]
                              if c["metric"] == "city_night_window")
        self.lat, self.lon = 23.903848, 120.906425

    def _bucket(self, hour_utc):
        return START.replace(hour=hour_utc)

    def test_the_measured_instants_really_are_minus_3_and_minus_12(self):
        alt = astro_hourly._sun_altitude(
            START.replace(hour=9, minute=19), self.lat, self.lon)
        self.assertAlmostEqual(alt, -3.0, delta=0.2)
        alt = astro_hourly._sun_altitude(
            START.replace(hour=10, minute=1), self.lat, self.lon)
        self.assertAlmostEqual(alt, -12.0, delta=0.2)

    def test_sun_minus_3_bucket_is_not_satisfied(self):
        astro_row = astro_hourly.hour_observations(self._bucket(9), self.lat, self.lon)
        self.assertFalse(astro_row["city_night_window"])
        verdict, detail = eb.condition_verdict(self.condition, {}, astro_row)
        self.assertEqual(verdict, "FAIL", detail)

    def test_sun_minus_12_bucket_is_satisfied(self):
        astro_row = astro_hourly.hour_observations(self._bucket(10), self.lat, self.lon)
        self.assertTrue(astro_row["city_night_window"])
        verdict, detail = eb.condition_verdict(self.condition, {}, astro_row)
        self.assertEqual(verdict, "PASS", detail)

    def test_the_gate_runs_on_the_real_path(self):
        # 18:00 local (10:00Z) onward is a good hour; 17:00 local is not.
        opp = opportunity(run_place("tw-020", weather(low=5.0, total=100.0)),
                          "tw-020-P05")
        d = day(opp)
        self.assertIn("18:00", d["good_hours"])
        self.assertNotIn("17:00", d["good_hours"])
        window = next(c for c in d["conditions"] if c["metric"] == "city_night_window")
        self.assertEqual(window["day_verdict"], "PARTIAL")


class SubjectDistancePinTests(unittest.TestCase):
    """The visibility floor is the distance to the town below, not a template."""

    def test_floor_equals_ceil_of_the_recorded_distance(self):
        for place, (oid, floor) in NEW.items():
            doc = json.loads((OPPS / f"{oid}.json").read_text(encoding="utf-8"))
            distance = doc["observation_relations"][0]["distance_m"]
            cam = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            subj = doc["targets"][0]["geometry"]["geojson"]["coordinates"]
            measured, bearing = geodesic(cam[1], cam[0], subj[1], subj[0])
            self.assertAlmostEqual(distance, round(measured, 1), places=1, msg=oid)
            self.assertAlmostEqual(
                doc["observation_relations"][0]["azimuth_deg"],
                round(bearing, 1), places=1, msg=oid)
            self.assertEqual(math.ceil(distance / 1000.0), floor, oid)
            vis = next(c for c in doc["condition_contract"]["conditions"]
                       if c["metric"] == "visibility")
            self.assertEqual(vis["threshold"], floor, oid)


if __name__ == "__main__":
    unittest.main()

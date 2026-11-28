"""CL-DATA-122: the 內洞 (tw-151) camera coordinate must stay at the park.

The place carried the OSM nature_reserve centroid of 內洞國家森林遊樂區, which
lands on a ridge ~2.45 km ESE of the park and ~450 m above the valley the three
subjects are shot in. Weather for the place was sampled at that ridge point.

These tests pin the corrected shooting position (觀瀑台 platform, OSM node
8938449460) with a real tolerance, prove the superseded ridge point is gone from
every shipped surface, and pin the recomputed camera->waterfall geometry.
"""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"

TW151 = ("tw-151-P01", "tw-151-P02", "tw-151-P03")

# 觀瀑台 (tourism=viewpoint, OSM node 8938449460) — the waterfall shooting deck.
PLATFORM_LAT, PLATFORM_LON = 24.8276994, 121.5268794
# 內洞瀑布 (waterway=waterfall, OSM node 6654723592) — the subject.
FALLS_LAT, FALLS_LON = 24.8274039, 121.5275132
# Park entrance (林業署 娃娃谷46號) — where you actually drive to.
ENTRANCE_LAT, ENTRANCE_LON = 24.8344256, 121.52614

TOLERANCE = 0.002  # deg, ~220 m in latitude

# The superseded point. Asserted absent, not merely out-voted.
OLD_LAT, OLD_LON = "24.8165785", "121.5478222"


def load(name):
    return json.loads((OPPS / f"{name}.json").read_text(encoding="utf-8"))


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
        if ss == 0.0:  # coincident points
            return 0.0, 0.0
        cs = sU1 * sU2 + cU1 * cU2 * cl
        sig = math.atan2(ss, cs)
        sa = cU1 * cU2 * sl / ss
        c2a = 1 - sa * sa
        c2sm = cs - 2 * sU1 * sU2 / c2a if c2a else 0.0
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        prev = lam
        lam = L + (1 - C) * f * sa * (sig + C * ss * (c2sm + C * cs * (-1 + 2 * c2sm ** 2)))
        if abs(lam - prev) < 1e-12:
            break
    u2 = c2a * (a * a - b * b) / (b * b)
    A = 1 + u2 / 16384 * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)))
    B = u2 / 1024 * (256 + u2 * (-128 + u2 * (74 - 47 * u2)))
    dsig = B * ss * (c2sm + B / 4 * (cs * (-1 + 2 * c2sm ** 2)
                                     - B / 6 * c2sm * (-3 + 4 * ss ** 2)
                                     * (-3 + 4 * c2sm ** 2)))
    az = math.degrees(math.atan2(cU2 * math.sin(lam),
                                 cU1 * sU2 - sU1 * cU2 * math.cos(lam))) % 360
    return b * A * (sig - dsig), az


class NeidongCameraCoordinateTests(unittest.TestCase):
    def test_camera_sits_on_the_views_platform(self):
        """Every tw-151 camera context is the 觀瀑台, within +-0.002 deg."""
        for oid in TW151:
            cam = load(oid)["camera_contexts"][0]
            lon, lat = cam["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, PLATFORM_LAT, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, PLATFORM_LON, delta=TOLERANCE, msg=oid)
            # The correction must not silently drift back up the ridge.
            self.assertLess(geodesic(lat, lon, PLATFORM_LAT, PLATFORM_LON)[0], 250.0, oid)

    def test_old_ridge_point_is_gone_from_the_canonical_source(self):
        for oid in TW151:
            raw = (OPPS / f"{oid}.json").read_text(encoding="utf-8")
            self.assertFalse(OLD_LAT in raw, f"{oid} still carries the ridge latitude")
            self.assertFalse(OLD_LON in raw, f"{oid} still carries the ridge longitude")

    def test_old_ridge_point_is_gone_from_the_shipped_catalog(self):
        raw = CATALOG.read_text(encoding="utf-8")
        self.assertFalse(OLD_LAT in raw, "catalog.v2.json still ships the ridge latitude")
        self.assertFalse(OLD_LON in raw, "catalog.v2.json still ships the ridge longitude")

    def test_navigation_points_at_the_park_entrance(self):
        """You navigate to the gate; you shoot from the platform."""
        for oid in TW151:
            nav = load(oid)["navigation_targets"][0]
            self.assertAlmostEqual(nav["lat"], ENTRANCE_LAT, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(nav["lon"], ENTRANCE_LON, delta=TOLERANCE, msg=oid)
            self.assertEqual(nav["target_type"], "entrance", oid)

    def test_camera_to_waterfall_geometry_recomputed(self):
        """71.9 m at 117.1 deg, recomputed here — not carried from a fixture."""
        distance, bearing = geodesic(PLATFORM_LAT, PLATFORM_LON,
                                     FALLS_LAT, FALLS_LON)
        self.assertAlmostEqual(distance, 71.9, delta=1.0)
        self.assertAlmostEqual(bearing, 117.1, delta=0.5)
        tgt = load("tw-151-P01")["targets"][0]
        lon, lat = tgt["geometry"]["geojson"]["coordinates"]
        self.assertAlmostEqual(lat, FALLS_LAT, delta=TOLERANCE)
        self.assertAlmostEqual(lon, FALLS_LON, delta=TOLERANCE)
        rel = load("tw-151-P01")["observation_relations"][0]
        self.assertEqual(rel["geometry_mode"], "static_derived")
        self.assertAlmostEqual(rel["distance_m"], round(distance, 1), delta=0.2)
        self.assertAlmostEqual(rel["azimuth_deg"], round(bearing, 1), delta=0.2)

    def test_camera_altitude_matches_the_platform(self):
        """230 m was the valley-mouth guess; the deck itself is ~290 m."""
        for oid in ("tw-151-P01", "tw-151-P02"):
            self.assertEqual(load(oid)["camera_contexts"][0]["altitude_m"], 290.0, oid)



if __name__ == "__main__":
    unittest.main()

"""CL-DATA-125: 加羅湖, 龍頭山 and 北大武山 camera points must sit on their features.

Three records carried V1 coordinates that were kilometres off the thing they
describe — the same defect class as CL-DATA-122 (內洞). Each record's weather is
sampled at its camera_context point, so a point on the wrong ridge samples the
wrong air mass.

  tw-057 加羅湖   old 24.5218,121.4645 sat on 四季林道 5.32 km NNE of the lake,
                  ground 1,273 m; the lake is 2,242 m.
  tw-108 龍頭山   old 22.8820,120.6590 sat in 茂林谷 4.28 km SW of the 環流丘,
                  ground 161 m.
  tw-047 北大武山 old 22.6270,120.7520 sat 965 m west of the summit at ~2,264 m
                  (summit 3,092 m), and the two 喜多麗雲海 records were sampled
                  there instead of at the 3.8K cliff they are shot from.

These tests pin the corrected shooting positions, prove the superseded points
are gone from every shipped surface, and pin the recomputed geometry.
"""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"

# 加羅湖 north-bank camp flat (OSM campsite node 8937230704 / path way 264131246).
JIALUO_CAM_LAT, JIALUO_CAM_LON = 24.47557, 121.47876
# 加羅湖 lake surface centroid (OSM water way 197805452).
JIALUO_TGT_LAT, JIALUO_TGT_LON = 24.47421, 121.47897
# 龍頭山 環流丘 ridge (OSM peak node 3750474730), the stance 龍頭步道 crosses.
LONGTOU_LAT, LONGTOU_LON = 22.91127, 120.68617
# 喜多麗斷崖 (林業署 coordinates 22°36′53.2″N 120°44′18.6″E; OSM node 2299246709).
XIDUOLI_LAT, XIDUOLI_LON = 22.61478, 120.73850
# 北大武山 summit 一等三角點.
SUMMIT_LAT, SUMMIT_LON = 22.627056, 120.76139

TOLERANCE = 0.002  # deg, ~220 m in latitude

# Superseded points, asserted absent (parsed numerically: "22.627" is a prefix of
# the corrected 22.627056, so a substring check would be meaningless for tw-047).
OLD_POINTS = {
    "tw-057": (24.5218, 121.4645),
    "tw-108": (22.8820, 120.6590),
    "tw-047": (22.6270, 120.7520),
}
OLD_LITERALS = {  # coordinates that may not survive as text anywhere
    "tw-057": ("121.4645", "24.5218"),
    "tw-108": ("120.659", "22.882"),
}


def load(oid):
    return json.loads((OPPS / f"{oid}.json").read_text(encoding="utf-8"))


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
            return 0.0, None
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


def points_of(doc):
    """Every [lon, lat] pair a record carries (camera, target, navigation)."""
    out = []
    for cam in doc.get("camera_contexts", []):
        out.append(tuple(cam["geometry"]["geojson"]["coordinates"]))
    for tgt in doc.get("targets", []):
        out.append(tuple(tgt["geometry"]["geojson"]["coordinates"]))
    for nav in doc.get("navigation_targets", []):
        out.append((nav["lon"], nav["lat"]))
    return out


class JialuoCameraTests(unittest.TestCase):
    def test_camera_sits_on_the_lake_bank(self):
        for oid in ("tw-057-P01", "tw-057-P02"):
            lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, JIALUO_CAM_LAT, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, JIALUO_CAM_LON, delta=TOLERANCE, msg=oid)

    def test_target_is_the_lake_surface(self):
        for oid in ("tw-057-P01", "tw-057-P02"):
            lon, lat = load(oid)["targets"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, JIALUO_TGT_LAT, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, JIALUO_TGT_LON, delta=TOLERANCE, msg=oid)

    def test_lake_elevation_and_geometry(self):
        """2,242 m is the surveyed lake level; the stance is 152 m away at 172 deg."""
        for oid in ("tw-057-P01", "tw-057-P02"):
            doc = load(oid)
            self.assertEqual(doc["camera_contexts"][0]["altitude_m"], 2242.0, oid)
            rel = doc["observation_relations"][0]
            self.assertEqual(rel["geometry_mode"], "static_derived", oid)
            self.assertAlmostEqual(rel["distance_m"], 152.1, delta=0.5, msg=oid)
            self.assertAlmostEqual(rel["azimuth_deg"], 172.0, delta=0.5, msg=oid)
        distance, bearing = geodesic(JIALUO_CAM_LAT, JIALUO_CAM_LON,
                                     JIALUO_TGT_LAT, JIALUO_TGT_LON)
        self.assertAlmostEqual(distance, 152.1, delta=0.5)
        self.assertAlmostEqual(bearing, 172.0, delta=0.5)


class LongtoushanCameraTests(unittest.TestCase):
    def test_camera_sits_on_the_meander_hill(self):
        lon, lat = load("tw-108-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        self.assertAlmostEqual(lat, LONGTOU_LAT, delta=TOLERANCE)
        self.assertAlmostEqual(lon, LONGTOU_LON, delta=TOLERANCE)
        # And it really is the feature, not a point 4 km downstream.
        self.assertLess(geodesic(lat, lon, LONGTOU_LAT, LONGTOU_LON)[0], 250.0)

    def test_ground_elevation_is_the_ridge_not_the_valley(self):
        """161 m (茂林谷) / 300 m (guess) -> 253 m DEM at the 環流丘 ridge node."""
        self.assertEqual(load("tw-108-P01")["camera_contexts"][0]["altitude_m"], 253.0)


class BeidawuCameraTests(unittest.TestCase):
    def test_cloud_sea_records_shoot_from_the_38k_cliff(self):
        """喜多麗雲海 is framed from 喜多麗斷崖 (3.8K), not from the summit."""
        for oid in ("tw-047-P01", "tw-047-P02"):
            doc = load(oid)
            lon, lat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, XIDUOLI_LAT, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, XIDUOLI_LON, delta=TOLERANCE, msg=oid)
            self.assertEqual(doc["camera_contexts"][0]["altitude_m"], 2150.0, oid)

    def test_summit_record_shoots_from_the_triangulation_point(self):
        doc = load("tw-047-P03")
        lon, lat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        self.assertAlmostEqual(lat, SUMMIT_LAT, delta=0.002)   # 22.627056 needs ~0.0002
        self.assertAlmostEqual(lon, SUMMIT_LON, delta=0.002)
        self.assertLess(abs(lat - SUMMIT_LAT), 1e-4)
        self.assertLess(abs(lon - SUMMIT_LON), 1e-4)
        self.assertEqual(doc["camera_contexts"][0]["altitude_m"], 3092.0)

    def test_cloud_base_window_follows_the_corrected_viewpoint(self):
        """CL-DATA-71 derives the window as viewpoint - 200 m; it moved with the camera."""
        for oid, elev in (("tw-047-P01", 2150), ("tw-047-P02", 2150)):
            doc = load(oid)
            cb = [c for c in doc["condition_contract"]["conditions"]
                  if c.get("metric") == "cloud_base_height"]
            self.assertEqual(len(cb), 1, oid)
            self.assertEqual(cb[0]["threshold"], elev - 200, oid)

    def test_conditions_v2_mirror_the_corrected_threshold(self):
        """The CL-DATA-80 projection must stay byte-idempotent with conditions[]."""
        for oid in ("tw-047-P01", "tw-047-P02"):
            v2 = [c for c in load(oid)["condition_contract"]["conditions_v2"]["required"]
                  if c.get("metric") == "cloud_base_height"]
            self.assertEqual(len(v2), 1, oid)
            self.assertEqual(v2[0]["value"], 1950, oid)

    def test_cliff_to_summit_geometry(self):
        distance, bearing = geodesic(XIDUOLI_LAT, XIDUOLI_LON, SUMMIT_LAT, SUMMIT_LON)
        self.assertAlmostEqual(distance, 2717.7, delta=2.0)
        self.assertAlmostEqual(bearing, 60.0, delta=0.5)


class SupersededPointsAreGone(unittest.TestCase):
    def test_old_points_absent_from_the_canonical_records(self):
        for place, old in OLD_POINTS.items():
            for path in sorted(OPPS.glob(f"{place}-P*.json")):
                doc = json.loads(path.read_text(encoding="utf-8"))
                for lon, lat in points_of(doc):
                    self.assertFalse(abs(lat - old[0]) < 1e-4 and abs(lon - old[1]) < 1e-4,
                                     f"{path.name} still carries {old}")

    def test_old_literals_absent_from_the_records(self):
        for place, lits in OLD_LITERALS.items():
            for path in sorted(OPPS.glob(f"{place}-P*.json")):
                raw = path.read_text(encoding="utf-8")
                for lit in lits:
                    self.assertFalse(lit in raw, f"{path.name} still carries {lit}")

    def test_old_points_absent_from_the_shipped_catalog(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        wanted = {f"{p}-P0{i}" for p in OLD_POINTS for i in (1, 2, 3)}
        seen = set()
        for opp in catalog["opportunities"]:
            oid = opp.get("opportunity_id")
            if oid not in wanted:
                continue
            seen.add(oid)
            for lon, lat in points_of(opp):
                for place, old in OLD_POINTS.items():
                    if not oid.startswith(place):
                        continue
                    self.assertFalse(abs(lat - old[0]) < 1e-4 and abs(lon - old[1]) < 1e-4,
                                     f"catalog.v2.json still ships {old} for {oid}")
        self.assertTrue({"tw-057-P01", "tw-108-P01", "tw-047-P01"} <= seen,
                        "the corrected records must be present in the shipped catalog")

    def test_old_points_absent_from_the_weather_spot_registry(self):
        """regions.get_spots is what the weather sampler reads on a re-run."""
        import sys  # noqa: PLC0415
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        import regions  # noqa: PLC0415  (repo-root module)

        spots = {s["spot_id"]: s for s in regions.get_spots("tw")}
        for place, old in OLD_POINTS.items():
            spot = spots[place]
            self.assertFalse(abs(spot["lat"] - old[0]) < 1e-4 and abs(spot["lon"] - old[1]) < 1e-4,
                             f"regions.py still pins {place} at {old}")
        self.assertAlmostEqual(spots["tw-057"]["lat"], JIALUO_CAM_LAT, delta=TOLERANCE)
        self.assertAlmostEqual(spots["tw-108"]["lat"], LONGTOU_LAT, delta=TOLERANCE)
        self.assertAlmostEqual(spots["tw-047"]["lat"], SUMMIT_LAT, delta=TOLERANCE)
        self.assertEqual(spots["tw-047"]["lon"], SUMMIT_LON)


if __name__ == "__main__":
    unittest.main()

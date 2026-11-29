"""CL-DATA-126: eleven batch-3 camera points that were kilometres off their feature.

Same defect class as CL-DATA-122 (內洞) and CL-DATA-125 (加羅湖/龍頭山/北大武山).
Each record's weather is sampled at its camera_context point, so a point on the
wrong ridge, valley or cape samples the wrong air mass.

Corrected (old -> new ground elevation in brackets):
  tw-080 帆船鼻      V1 point at the water line 163 m S of the grassland (4 m)
  tw-114 赤科山      8.81 km NE on the 瑞穗 side, off the flower fields (619 m)
  tw-119 加里山      in 鹿場部落 3.69 km NW (875 m, summit 2,220 m)
  tw-100 石碇千島湖  3.45 km E of 鱷魚島觀景處 (351 m)
  tw-095 塔塔加+夫妻樹 on the 鹿林山 north slope, 2.01 / 4.43 km from the features
  tw-116 太麻里金針山 in the 太麻里溪 valley 5.69 km SSE (128 m, ridge 1,340 m)
  tw-113 白楊瀑布    on the cliff 463 m S at 817 m (fall base 586 m)
  tw-065 津沙        in 介壽村 2.76 km ENE with no view of 津沙 (73 m)
  tw-013 火炎山      on the south ridge 927 m S (483 m, summit 602 m)
  tw-093 福壽山      7.45 km E on the 合歡山–大禹嶺 ridge (2,508 m)
  tw-107 佳樂水      park-centre approximation 545 m SW inland at 131 m
"""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"

TOLERANCE = 0.002  # deg, ~220 m in latitude

# place -> (opportunity ids, camera (lat,lon), target (lat,lon), altitude_m,
#           camera->target distance_m, bearing_deg)
CASES = {
    "tw-080": (("tw-080-P01", "tw-080-P02"), (22.635107, 121.507197), (22.635107, 121.507197), 9.0, 0.0, None),
    "tw-114": (("tw-114-P01",), (23.389638, 121.39502), (23.389638, 121.39502), 900.0, 0.0, None),
    "tw-119": (("tw-119-P01",), (24.510806, 121.012426), (24.510806, 121.012426), 2220.0, 0.0, None),
    "tw-100": (("tw-100-P01",), (24.939942, 121.632838), (24.931361, 121.639727), 406.0, 1178.0, 143.8),
    "tw-095": (("tw-095-P01", "tw-095-P02"), None, None, None, None, None),  # per-opportunity, below
    "tw-116": (("tw-116-P01",), (22.643162, 120.952489), (22.643162, 120.952489), 1340.0, 0.0, None),
    "tw-113": (("tw-113-P01",), (24.178283, 121.475663), (24.177886, 121.475528), 586.0, 46.1, 197.3),
    "tw-065": (("tw-065-P01",), (26.150606, 119.923057), (26.145796, 119.913320), 222.0, 1109.9, 241.3),
    "tw-013": (("tw-013-P01", "tw-013-P02"), None, None, None, None, None),  # per-opportunity, below
    "tw-093": (("tw-093-P01", "tw-093-P02", "tw-093-P03"), (24.2468007, 121.2469545),
               (24.2468007, 121.2469545), 2230.0, 0.0, None),
    "tw-107": (("tw-107-P01",), (22.0064, 120.8772), (22.00643, 120.8781), 26.0, 93.0, 88.0),
}

# tw-095 splits: the star record shoots from 塔塔加, the tree record from 夫妻樹.
PER_OPPORTUNITY = {
    "tw-095-P01": ((23.487168, 120.889577), (23.487168, 120.889577), 2609.0, 0.0, None),
    "tw-095-P02": ((23.512229, 120.890919), (23.512592, 120.890634), 2478.0, 49.6, 324.1),
    # tw-013-P02 is the 外部遠眺 record: an off-mountain platform, not the summit.
    "tw-013-P01": ((24.377324, 120.730975), (24.377324, 120.730975), 602.0, 0.0, None),
    "tw-013-P02": ((24.330141, 120.716533), (24.377324, 120.730975), 196.0, 5427.7, 15.7),
}

# Superseded points, asserted numerically absent (and as text: no derivation
# string repeats them, so a literal check is meaningful here).
OLD_POINTS = {
    "tw-080": (22.63366, 121.5069),
    "tw-114": (23.4433, 121.4587),
    "tw-119": (24.5375, 120.9907),
    "tw-100": (24.9326, 121.666),
    "tw-095": (23.475, 120.875),
    "tw-116": (22.6113, 120.9959),
    "tw-113": (24.1742639, 121.4744167),
    "tw-065": (26.159, 119.949),
    "tw-013": (24.369396, 120.72806),
    "tw-093": (24.23, 121.318),
    "tw-107": (22.0028186, 120.873576),
}
OLD_LITERALS = {
    "tw-080": ("22.63366", "121.5069"),
    "tw-114": ("23.4433", "121.4587"),
    "tw-119": ("24.5375", "120.9907"),
    "tw-100": ("24.9326", "121.666"),
    "tw-095": ("23.475,", "120.875"),
    "tw-116": ("22.6113", "120.9959"),
    "tw-113": ("24.1742639", "121.4744167"),
    "tw-065": ("26.159,", "119.949"),
    "tw-013": ("24.369396", "120.72806"),
    "tw-093": ("24.23,", "121.318"),
    "tw-107": ("22.0028186", "120.873576"),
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


def expectations(place):
    """(oid, cam, tgt, alt, dist, brg) rows for a place."""
    oids, cam, tgt, alt, dist, brg = CASES[place]
    for oid in oids:
        if oid in PER_OPPORTUNITY:
            yield (oid, *PER_OPPORTUNITY[oid])
        else:
            yield (oid, cam, tgt, alt, dist, brg)


class CameraOnTheFeatureTests(unittest.TestCase):
    def test_camera_is_pinned_on_the_feature(self):
        for place in CASES:
            for oid, cam, _tgt, _alt, _d, _b in expectations(place):
                doc = load(oid)
                lon, lat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, cam[0], delta=TOLERANCE, msg=oid)
                self.assertAlmostEqual(lon, cam[1], delta=TOLERANCE, msg=oid)
                self.assertEqual(doc["camera_contexts"][0]["geometry"]["status"], "verified", oid)
                self.assertEqual(doc["camera_contexts"][0]["verification_status"], "verified", oid)

    def test_target_is_pinned_on_the_subject(self):
        for place in CASES:
            for oid, _cam, tgt, _alt, _d, _b in expectations(place):
                lon, lat = load(oid)["targets"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, tgt[0], delta=TOLERANCE, msg=oid)
                self.assertAlmostEqual(lon, tgt[1], delta=TOLERANCE, msg=oid)

    def test_shooting_position_altitude(self):
        """The camera altitude drives the DEM downscaling in the weather request."""
        for place in CASES:
            for oid, _cam, _tgt, alt, _d, _b in expectations(place):
                self.assertEqual(load(oid)["camera_contexts"][0]["altitude_m"], alt, oid)

    def test_geometry_is_recomputed_and_matches(self):
        for place in CASES:
            for oid, cam, tgt, _alt, dist, brg in expectations(place):
                doc = load(oid)
                rel = doc["observation_relations"][0]
                self.assertEqual(rel["geometry_mode"], "static_derived", oid)
                self.assertEqual(rel["distance_m"], dist, oid)
                self.assertEqual(rel["azimuth_deg"], brg, oid)
                d, b = geodesic(cam[0], cam[1], tgt[0], tgt[1])
                self.assertAlmostEqual(d, dist, delta=1.0, msg=oid)
                if brg is None:
                    self.assertEqual(d, 0.0, oid)
                else:
                    self.assertAlmostEqual(b, brg, delta=0.5, msg=oid)

    def test_navigation_target_follows_the_camera(self):
        for place in CASES:
            for oid, cam, _tgt, _alt, _d, _b in expectations(place):
                nav = load(oid)["navigation_targets"][0]
                self.assertAlmostEqual(nav["lat"], cam[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(nav["lon"], cam[1], delta=1e-6, msg=oid)

    def test_provenance_names_a_source_and_a_date(self):
        for place in CASES:
            for oid, _c, _t, _a, _d, _b in expectations(place):
                doc = load(oid)
                dm = doc["camera_contexts"][0]["geometry"]["derivation_method"]
                self.assertIn("CL-DATA-126", dm, oid)
                self.assertIn("2026-11-29", dm, oid)
                self.assertTrue("http" in dm or "OSM node" in dm or "OSM way" in dm, oid)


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
        wanted = {oid for ids, *_ in CASES.values() for oid in ids}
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
        self.assertEqual(seen, wanted, "every corrected record must be in the shipped catalog")

    def test_catalog_carries_the_corrected_camera(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        by_id = {o["opportunity_id"]: o for o in catalog["opportunities"]}
        for place in CASES:
            for oid, cam, _t, _a, _d, _b in expectations(place):
                lon, lat = by_id[oid]["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, cam[0], delta=TOLERANCE, msg=oid)
                self.assertAlmostEqual(lon, cam[1], delta=TOLERANCE, msg=oid)
                self.assertEqual(by_id[oid]["camera_contexts"][0]["geometry"]["status"],
                                 "verified", oid)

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
        self.assertAlmostEqual(spots["tw-119"]["lat"], 24.510806, delta=TOLERANCE)
        self.assertAlmostEqual(spots["tw-119"]["lon"], 121.012426, delta=TOLERANCE)
        self.assertAlmostEqual(spots["tw-114"]["lat"], 23.389638, delta=1e-6)
        self.assertAlmostEqual(spots["tw-093"]["lat"], 24.2468007, delta=TOLERANCE)


if __name__ == "__main__":
    unittest.main()

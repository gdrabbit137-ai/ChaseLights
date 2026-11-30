"""CL-DATA-131: four Japan batch-2a camera points that sat kilometres from their
own named feature.

Same defect class as CL-DATA-122 (內洞), CL-DATA-125 (加羅湖/龍頭山/北大武山),
CL-DATA-126 (eleven batch-3 places), CL-DATA-127 (nine batch-4 places),
CL-DATA-128 (seventeen batch-5 places) and CL-DATA-130 (five Japan batch-1
places). Each record's weather is sampled at its camera_context point, so a
point on the SW flank of 富士山 samples a 1,428 m air mass for an 852 m pagoda
deck, and a point at the 八甲田ロープウェー 山麓駅 samples 661 m air for a
1,324 m 樹氷 summit.

Adjudicated in this pass against OSM ways/nodes (re-fetched 2026-11-30),
国土地理院 地名検索 and the 標高API (DEM1A/DEM10B), ja.wikipedia coordinates and
the operators' own pages:

CHANGED (old -> new):
  jp-066 新倉山浅間公園   19,578 m NW on the SW flank of 富士山 (DEM 1,428.1 m,
                         catalog altitude 410 m) -> OSM way 242668128 忠霊塔
                         (35.501287,138.801356; DEM1A 852.2 m)
  jp-047 八甲田樹氷       3,487 m W at the ロープウェー 山麓駅 (660.9 m) ->
                         OSM way 442873116 山頂公園 / 山頂公園駅
                         (40.675856,140.858858; 1,324 m per the operator)
  jp-037 雲海テラス       2,501 m SW at the ゴンドラ山麓 / リゾートセンター
                         (571.8 m) -> OSM node 3081653946 雲海テラス
                         (43.077120,142.598886; 1,088 m per the operator)
  jp-068 立山みくりが池   1,152 m S on the pond's south slope (DEM 2,608.4 m) ->
                         国土地理院 地名 ミクリガ池 = ja.wikipedia
                         36.580556,137.597222 (湖面 2,405 m)

NOT ADOPTED from the survey (the repo point moved, but not to the survey point):
  jp-047's 40.6745,140.8725 is 1,145 m ESE of 山頂公園駅 on the 田茂萢岳自然研究路
  toward 赤倉岳 (DEM 1,331.6 m) - the 樹氷 belt, not the station the record names.
  jp-037's 43.0790,142.6023 is 300 m NE of the terrace along the summit ridge
  (DEM 1,080.1 m), not the 雲海テラス deck beside the gondola 山頂駅.

KEPT (not an offset at all):
  jp-022 弥彦山            37.710125,138.809994 is a valid ridge viewpoint 681 m
                           from the 634 m summit; the survey recorded it for
                           review only.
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

# opportunity -> (place, camera (lat,lon), target (lat,lon), altitude_m,
#                 camera->subject distance_m, bearing_deg)
CASES = {
    "jp-066-P01": ("jp-066", (35.501287, 138.801356), (35.501287, 138.801356), 852.0, 0.0, None),
    "jp-047-P01": ("jp-047", (40.675856, 140.858858), (40.675856, 140.858858), 1324.0, 0.0, None),
    "jp-037-P01": ("jp-037", (43.077120, 142.598886), (43.077120, 142.598886), 1088.0, 0.0, None),
    "jp-037-P02": ("jp-037", (43.077120, 142.598886), (43.077120, 142.598886), 1088.0, 0.0, None),
    "jp-068-P01": ("jp-068", (36.580556, 137.597222), (36.580556, 137.597222), 2405.0, 0.0, None),
    "jp-068-P02": ("jp-068", (36.580556, 137.597222), (36.580556, 137.597222), 2405.0, 0.0, None),
}

# Survey points deliberately NOT adopted (the repo moved to the named feature
# instead); (survey lat, lon, minimum distance the adopted point must keep).
SURVEY_POINTS_NOT_ADOPTED = {
    "jp-047-P01": (40.6745, 140.8725, 1000.0),
    "jp-037-P01": (43.0790, 142.6023, 200.0),
}

# Survey points deliberately NOT adopted: the repo point is the feature.
KEPT = {
    "jp-022": ((37.710125, 138.809994), ("jp-022-P01", "jp-022-P02", "jp-022-P03")),
}

# Superseded points, asserted numerically absent from every point field.
OLD_POINTS = {
    "jp-066": (35.3631, 138.6692),
    "jp-047": (40.6808, 140.8317),
    "jp-037": (43.0617, 142.6228),
    "jp-068": (36.5702, 137.5964),
}

# Superseded shooting elevations in regions.get_spots.
OLD_ELEVATIONS = {"jp-066": 410}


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
    ss = cs = sig = sa = c2a = c2sm = 0.0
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
        if nav.get("lat") is not None and nav.get("lon") is not None:
            out.append((nav["lon"], nav["lat"]))
    return out


class CameraOnTheFeatureTests(unittest.TestCase):
    def test_camera_is_pinned_on_the_feature(self):
        for oid, (_p, cam, _t, _a, _d, _b) in CASES.items():
            doc = load(oid)
            lon, lat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, cam[0], delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, cam[1], delta=TOLERANCE, msg=oid)
            self.assertEqual(doc["camera_contexts"][0]["geometry"]["status"], "verified", oid)
            self.assertEqual(doc["camera_contexts"][0]["verification_status"], "verified", oid)

    def test_target_is_pinned_on_the_subject(self):
        for oid, (_p, _c, tgt, _a, _d, _b) in CASES.items():
            lon, lat = load(oid)["targets"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, tgt[0], delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, tgt[1], delta=TOLERANCE, msg=oid)

    def test_shooting_position_altitude(self):
        """The camera altitude drives the DEM downscaling in the weather request."""
        for oid, (_p, _c, _t, alt, _d, _b) in CASES.items():
            self.assertEqual(load(oid)["camera_contexts"][0]["altitude_m"], alt, oid)

    def test_geometry_is_recomputed_and_matches(self):
        for oid, (_p, cam, tgt, _a, dist, brg) in CASES.items():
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
            self.assertIn("Vincenty", rel["derivation_method"], oid)

    def test_navigation_target_follows_the_camera(self):
        for oid, (_p, cam, _t, _a, _d, _b) in CASES.items():
            nav = load(oid)["navigation_targets"][0]
            self.assertAlmostEqual(nav["lat"], cam[0], delta=1e-6, msg=oid)
            self.assertAlmostEqual(nav["lon"], cam[1], delta=1e-6, msg=oid)

    def test_provenance_names_a_source_and_a_date(self):
        for oid in CASES:
            dm = load(oid)["camera_contexts"][0]["geometry"]["derivation_method"]
            self.assertIn("CL-DATA-131", dm, oid)
            self.assertIn("2026-11-30", dm, oid)
            self.assertTrue("http" in dm or "OSM node" in dm or "OSM way" in dm, oid)


class OffsetCorrectionsTests(unittest.TestCase):
    """Each corrected point is now on its feature, not kilometres away."""

    def test_new_camera_is_far_from_the_superseded_point(self):
        minimum = {"jp-066": 19000.0, "jp-047": 2000.0, "jp-037": 2000.0, "jp-068": 1000.0}
        for place, old in OLD_POINTS.items():
            for oid, (p, cam, _t, _a, _d, _b) in CASES.items():
                if p != place:
                    continue
                d, _ = geodesic(cam[0], cam[1], old[0], old[1])
                self.assertGreater(d, minimum[place], f"{oid} did not move off {old}")

    def test_survey_points_are_not_the_named_feature(self):
        for oid, (lat, lon, floor) in SURVEY_POINTS_NOT_ADOPTED.items():
            cam = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            d, _ = geodesic(cam[1], cam[0], lat, lon)
            self.assertGreater(d, floor, oid)

    def test_arakurayama_is_the_pagoda_not_the_fuji_flank(self):
        cam = load("jp-066-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        # 富士山 summit (剣ヶ峰) must be north-west of the pagoda deck, 8-9 km off,
        # where the classic composition has Fuji filling the frame.
        d, az = geodesic(cam[1], cam[0], 35.360833, 138.727500)
        self.assertGreater(d, 13000.0)
        self.assertLess(d, 19000.0)
        self.assertGreater(az, 180.0)

    def test_hakkoda_is_the_summit_station_not_the_base(self):
        cam = load("jp-047-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 40.6808663, 140.8318779)  # 山麓駅
        self.assertGreater(d, 2000.0, "八甲田 camera must leave the ropeway base")
        d2, _ = geodesic(cam[1], cam[0], 40.6722993, 140.8640945)  # 田茂萢岳 peak
        self.assertGreater(d2, 500.0)
        self.assertLess(d2, 800.0)

    def test_unkai_is_the_terrace_beside_the_gondola_top(self):
        cam = load("jp-037-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 43.0769125, 142.5985569)  # 山頂駅
        self.assertLess(d, 60.0, "雲海テラス sits beside the 雲海ゴンドラ 山頂駅")
        d2, _ = geodesic(cam[1], cam[0], 43.0617, 142.6228)  # リゾートセンター base
        self.assertGreater(d2, 2000.0)

    def test_mikurigaike_is_on_the_pond(self):
        cam = load("jp-068-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 36.5805798742042, 137.597207294836)  # 国土地理院 地名
        self.assertLess(d, 10.0, "camera must sit on the GSI ミクリガ池 point")


class KeptPointsTests(unittest.TestCase):
    """Records whose repo point already is the feature keep it, with a reason."""

    def test_kept_points_are_unchanged(self):
        for _place, (pt, oids) in KEPT.items():
            for oid in oids:
                lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, pt[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(lon, pt[1], delta=1e-6, msg=oid)

    def test_yahikoyama_point_is_a_viewpoint_681m_from_the_summit(self):
        cam = load("jp-022-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 37.704, 138.810)  # 弥彦山 三角点 634 m
        self.assertGreater(d, 550.0)
        self.assertLess(d, 800.0)


class SupersededPointsAreGone(unittest.TestCase):
    def test_old_points_absent_from_the_canonical_records(self):
        for place, old in OLD_POINTS.items():
            for path in sorted(OPPS.glob(f"{place}-P*.json")):
                doc = json.loads(path.read_text(encoding="utf-8"))
                for lon, lat in points_of(doc):
                    self.assertFalse(abs(lat - old[0]) < 1e-4 and abs(lon - old[1]) < 1e-4,
                                     f"{path.name} still carries {old}")

    def test_old_points_absent_from_the_shipped_catalog(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        wanted = set(CASES)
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
        for oid, (_p, cam, _t, _a, _d, _b) in CASES.items():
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

        spots = {s["spot_id"]: s for s in regions.get_spots("jp")}
        for place, old in OLD_POINTS.items():
            spot = spots[place]
            self.assertFalse(abs(spot["lat"] - old[0]) < 1e-4 and abs(spot["lon"] - old[1]) < 1e-4,
                             f"regions.py still pins {place} at {old}")
        seen_alt = {}
        for oid, (place, cam, _t, alt, _d, _b) in CASES.items():
            spot = spots[place]
            self.assertAlmostEqual(spot["lat"], cam[0], delta=TOLERANCE, msg=place)
            self.assertAlmostEqual(spot["lon"], cam[1], delta=TOLERANCE, msg=place)
            self.assertEqual(spot.get("elevation"), int(alt), place)
            seen_alt[place] = spot.get("elevation")
        for place, old_alt in OLD_ELEVATIONS.items():
            self.assertNotEqual(seen_alt[place], old_alt,
                                f"regions.py still reports the superseded {place} elevation")


if __name__ == "__main__":
    unittest.main()

"""CL-DATA-128: seventeen batch-5 camera points that were hundreds of metres to
kilometres off their feature.

Same defect class as CL-DATA-122 (內洞), CL-DATA-125 (加羅湖/龍頭山/北大武山),
CL-DATA-126 (eleven batch-3 places) and CL-DATA-127 (nine batch-4 places). Each
record's weather is sampled at its camera_context point, so a point on the wrong
ridge, valley or cape samples the wrong air mass.

Adjudicated in this pass against OSM nodes/ways (re-fetched 2026-11-30), the
林業保育署 地景保育網, 臺中/日月潭 官方 pages and a 2016 花蓮溪口 field survey:

CHANGED (old ground elevation -> new):
  tw-140 太平山森林遊樂區   9,440 m WSW into the 太平山 ridge forest -> 太平山莊 (1,950 m)
  tw-150 九天夕陽之樹      9,377 m SSW at the 南屯 望高寮 bus stop -> 九天玄女廟 (300 m)
  tw-189 郡大林道32K望洋點  2,503 m W at ~27K -> 32K 郡大山登山口 (2,865 m)
  tw-184 蓮華池研究中心     2,355 m NE at the pond/地名 node -> the research forest (665 m)
  tw-224 銀河洞瀑布        1,391 m WSW at the 北宜路 bus stop -> the cave viewpoint (220 m)
  tw-206 嶺頂岬海蝕平台    1,107 m S on the 鹽寮 shore -> the cape (14 m)
  tw-139 大武崙白沙灘      893 m S on the 大武崙砲台 ridge (231 m) -> the beach (6 m)
  tw-008 觀音山硬漢嶺      875 m SSE at the 步道 0 m marker (324 m) -> the summit (616 m)
  tw-135 五分山雷達站      864 m W on the ridge below 五分山西峰 -> the radar compound (740 m)
  tw-146 藤枝              799 m SW at the old settlement -> the 遊客中心 car park (1,564 m)
  tw-182 望高寮瞭望台      757 m NE on 望美山 -> the 台大基石 37 knoll (1,517 m)
  tw-144 東眼山三角點      721 m SSE on the 東滿步道 -> the summit trig (1,212 m)
  tw-195 飛鳳山觀日亭      688 m E on 中坑山 -> the 飛鳳山 summit (423 m)
  tw-199 卑南溪/利吉惡地   514 m E in the 卑南溪 bed -> the 地質公園 ground (61 m)
  tw-020 金龍山            462 m S on the valley floor (641 m) -> the 觀景臺 (820 m)

KEPT (the repo point already is the feature):
  tw-149 九份二山          OSM peak node 2482530189 ele 1173.63 (+ 一等三角點 and summit
                          board within 1 m). The survey's point is 傾斜屋, a separate
                          921-memorial site 3.0 km NNE.
  tw-086 淡江大橋觀景       owner-provided Google pin for the 八里 hillside viewpoint the
                          record describes; the survey's point is the 硬姐嶺 (592.6 m)
                          ridge 621 m NE, only 233 m from the tw-008 硬漢嶺 summit —
                          adopting it would merge two distinct places.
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
#           camera->subject distance_m, bearing_deg)
CASES = {
    "tw-140": (("tw-140-P01", "tw-140-P02", "tw-140-P03", "tw-140-P04"),
               (24.492299, 121.53653), (24.492299, 121.53653), 1950.0, 0.0, None),
    "tw-150": (("tw-150-P01", "tw-150-P02"),
               (24.226368, 120.602938), (24.226368, 120.602938), 300.0, 0.0, None),
    "tw-189": (("tw-189-P01",),
               (23.596055, 120.946728), (23.596055, 120.946728), 2865.0, 0.0, None),
    "tw-184": (("tw-184-P01",),
               (23.9119974, 120.8850126), (23.9119974, 120.8850126), 665.0, 0.0, None),
    "tw-224": (("tw-224-P01",),
               (24.95869, 121.583325), (24.95869, 121.583325), 220.0, 0.0, None),
    "tw-206": (("tw-206-P01",),
               (23.935833, 121.608333), (23.935833, 121.608333), 14.0, 0.0, None),
    "tw-139": (("tw-139-P01",),
               (25.16471, 121.70733), (25.16471, 121.70733), 6.0, 0.0, None),
    "tw-008": (("tw-008-P01", "tw-008-P02", "tw-008-P03"),
               (25.13595, 121.426722), (25.13595, 121.426722), 616.0, 0.0, None),
    "tw-135": (("tw-135-P01", "tw-135-P02"),
               (25.071838, 121.781285), (25.071838, 121.781285), 740.0, 0.0, None),
    "tw-146": (("tw-146-P01",),
               (23.067917, 120.7545), (23.067917, 120.7545), 1564.0, 0.0, None),
    "tw-182": (("tw-182-P01", "tw-182-P02"),
               (23.5873719, 120.8690938), (23.5873719, 120.8690938), 1517.0, 0.0, None),
    "tw-144": (("tw-144-P01", "tw-144-P02", "tw-144-P03"),
               (24.825135, 121.417492), (24.825135, 121.417492), 1212.0, 0.0, None),
    "tw-195": (("tw-195-P01", "tw-195-P02"),
               (24.765667, 121.112232), (24.765667, 121.112232), 423.0, 0.0, None),
    "tw-199": (("tw-199-P01", "tw-199-P02"),
               (22.81549, 121.13836), (22.81549, 121.13836), 61.0, 0.0, None),
    "tw-020": (("tw-020-P01", "tw-020-P02", "tw-020-P03", "tw-020-P04"),
               (23.903848, 120.906425), (23.903848, 120.906425), 820.0, 0.0, None),
}

# Survey points deliberately NOT adopted: the repo point is the feature.
KEPT = {
    "tw-149": ((23.9345856, 120.84163), ("tw-149-P01", "tw-149-P02")),
    "tw-086": ((25.140639, 121.420333), ("tw-086-P01", "tw-086-P02", "tw-086-P03")),
}

# Superseded points, asserted numerically absent from every point field.
OLD_POINTS = {
    "tw-140": (24.5242406, 121.6228895),
    "tw-150": (24.1447185, 120.5785534),
    "tw-189": (23.5954151, 120.9712389),
    "tw-184": (23.9296754, 120.8978683),
    "tw-224": (24.9561706, 121.569833),
    "tw-206": (23.9258629, 121.6075662),
    "tw-139": (25.1568, 121.7056),
    "tw-008": (25.128356, 121.42433),
    "tw-135": (25.07278, 121.77278),
    "tw-146": (23.0657536, 120.7470591),
    "tw-182": (23.5917017, 120.8748369),
    "tw-144": (24.818749, 121.4161228),
    "tw-195": (24.7665291, 121.118965),
    "tw-199": (22.8150524, 121.143347),
    "tw-020": (23.90023, 120.90869),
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
        if nav.get("lat") is not None and nav.get("lon") is not None:
            out.append((nav["lon"], nav["lat"]))
    return out


class CameraOnTheFeatureTests(unittest.TestCase):
    def test_camera_is_pinned_on_the_feature(self):
        for place, (oids, cam, _t, _a, _d, _b) in CASES.items():
            for oid in oids:
                doc = load(oid)
                lon, lat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, cam[0], delta=TOLERANCE, msg=oid)
                self.assertAlmostEqual(lon, cam[1], delta=TOLERANCE, msg=oid)
                self.assertEqual(doc["camera_contexts"][0]["geometry"]["status"], "verified", oid)
                self.assertEqual(doc["camera_contexts"][0]["verification_status"], "verified", oid)

    def test_target_is_pinned_on_the_subject(self):
        for place, (oids, _c, tgt, _a, _d, _b) in CASES.items():
            for oid in oids:
                lon, lat = load(oid)["targets"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, tgt[0], delta=TOLERANCE, msg=oid)
                self.assertAlmostEqual(lon, tgt[1], delta=TOLERANCE, msg=oid)

    def test_shooting_position_altitude(self):
        """The camera altitude drives the DEM downscaling in the weather request."""
        for place, (oids, _c, _t, alt, _d, _b) in CASES.items():
            for oid in oids:
                self.assertEqual(load(oid)["camera_contexts"][0]["altitude_m"], alt, oid)

    def test_geometry_is_recomputed_and_matches(self):
        for place, (oids, cam, tgt, _a, dist, brg) in CASES.items():
            for oid in oids:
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
        for place, (oids, cam, _t, _a, _d, _b) in CASES.items():
            for oid in oids:
                nav = load(oid)["navigation_targets"][0]
                self.assertAlmostEqual(nav["lat"], cam[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(nav["lon"], cam[1], delta=1e-6, msg=oid)

    def test_provenance_names_a_source_and_a_date(self):
        for place, (oids, _c, _t, _a, _d, _b) in CASES.items():
            for oid in oids:
                dm = load(oid)["camera_contexts"][0]["geometry"]["derivation_method"]
                self.assertIn("CL-DATA-128", dm, oid)
                self.assertIn("2026-11-30", dm, oid)
                self.assertTrue("http" in dm or "OSM node" in dm or "OSM way" in dm, oid)


class KeptPointsTests(unittest.TestCase):
    """Records whose repo point already is the feature keep it, with a reason."""

    def test_kept_points_are_unchanged(self):
        for place, (pt, oids) in KEPT.items():
            for oid in oids:
                lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, pt[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(lon, pt[1], delta=1e-6, msg=oid)

    def test_tw_149_is_the_peak_not_the_tilt_house(self):
        lon, lat = load("tw-149-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(lat, lon, 23.960683, 120.849926)  # 傾斜屋, the survey's point
        self.assertGreater(d, 2500, "tw-149 must stay on the peak, 3 km from 傾斜屋")

    def test_tw_086_is_not_swapped_with_tw_008(self):
        a = load("tw-086-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        b = load("tw-008-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(a[1], a[0], b[1], b[0])
        self.assertGreater(d, 400, "tw-086 and tw-008 must stay distinct camera points")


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
        for place, (oids, cam, _t, _a, _d, _b) in CASES.items():
            for oid in oids:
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
        for place, (oids, cam, _t, alt, _d, _b) in CASES.items():
            spot = spots[place]
            self.assertAlmostEqual(spot["lat"], cam[0], delta=TOLERANCE, msg=place)
            self.assertAlmostEqual(spot["lon"], cam[1], delta=TOLERANCE, msg=place)
            self.assertEqual(spot.get("elevation"), int(alt), place)


if __name__ == "__main__":
    unittest.main()

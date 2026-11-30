"""CL-DATA-130: five Japan batch-1 camera points that sat in the sea or kilometres
from their own named feature.

Same defect class as CL-DATA-122 (內洞), CL-DATA-125 (加羅湖/龍頭山/北大武山),
CL-DATA-126 (eleven batch-3 places), CL-DATA-127 (nine batch-4 places) and
CL-DATA-128 (seventeen batch-5 places). Each record's weather is sampled at its
camera_context point, so a point in the 鳴門海峡, the 海士ヶ瀬戸 strait or the
オホーツク海 samples sea-surface air, and a point on the 中岳 flank samples a
1,590 m air mass for a 1,138 m grassland.

Adjudicated in this pass against OSM nodes/ways/relations (re-fetched 2026-11-30),
国土地理院 地理院地図 and the 標高API (DEM1A/DEM10B), and the 渦の道 operator page:

CHANGED (old -> new):
  jp-059 草千里ヶ浜   4,721 m E on the 中岳 flank (1,590.5 m) -> OSM relation 7001015
                      草千里ヶ浜 (1,138 m)
  jp-042 樹氷平       3,511 m SSW at the 阿仁スキー場 山麓 gondola base (536 m) ->
                      OSM way 1128210997 樹氷平 (1,208 m)
  jp-060 角島大橋     1,027 m WNW in the 海士ヶ瀬戸 strait -> 海士ヶ瀬公園 viewpoint
                      (OSM node 3268708763 角島, 18 m)
  jp-041 プユニ岬     67 m W offshore in the オホーツク海 -> the cape tip 地理院地図
                      labels プユニ岬 (41 m)
  jp-030 渦の道       563 m NE in mid-strait water -> OSM node 12647152262
                      渦の道 展望室 ele=45, the 450 m walkway's observatory (45 m)

NOT ADOPTED from the survey:
  jp-041's survey point 44.0965,145.0145 is フレペの滝 (37 m from OSM node
  1444257997 フレペの滝), a different named feature 460 m NE of the cape; the
  cape tip is used instead.

KEPT (not an offset at all):
  jp-009 裏磐梯       37.6727759,140.0689901 is a valid 裏磐梯-side viewpoint
                      8.0 km from the 磐梯山 summit (37.601111,140.072222); the
                      survey recorded it for review only.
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
    "jp-059-P01": ("jp-059", (32.881466, 131.053547), (32.881466, 131.053547), 1138.0, 0.0, None),
    "jp-042-P01": ("jp-042", (39.976117, 140.522491), (39.976117, 140.522491), 1208.0, 0.0, None),
    "jp-042-P02": ("jp-042", (39.976117, 140.522491), (39.976117, 140.522491), 1208.0, 0.0, None),
    "jp-060-P01": ("jp-060", (34.347789, 130.895565), (34.347789, 130.895565), 18.0, 0.0, None),
    "jp-041-P01": ("jp-041", (44.0948, 145.0094), (44.0948, 145.0094), 41.0, 0.0, None),
    "jp-041-P02": ("jp-041", (44.0948, 145.0094), (44.0948, 145.0094), 41.0, 0.0, None),
    "jp-030-P01": ("jp-030", (34.237833, 134.647889), (34.237833, 134.647889), 45.0, 0.0, None),
    # P99 keeps its own whirlpool-band target (裸島 east), so the relation is a
    # real 218.6 m / 245.8 deg bearing from the observatory.
    "jp-030-P99": ("jp-030", (34.237833, 134.647889), (34.2370252, 134.645725), 45.0, 218.6, 245.8),
}

# Survey points deliberately NOT adopted: the repo point is the feature.
KEPT = {
    "jp-009": ((37.6727759, 140.0689901), ("jp-009-P01",)),
}

# Superseded points, asserted numerically absent from every point field.
OLD_POINTS = {
    "jp-059": (32.88417, 131.10389),
    "jp-042": (39.955, 140.4919),
    "jp-060": (34.35277, 130.88616),
    "jp-041": (44.0958, 145.0093),
    "jp-030": (34.24, 134.651),
}

# Superseded shooting elevations in regions.get_spots.
OLD_ELEVATIONS = {"jp-041": 125, "jp-059": None, "jp-042": None, "jp-060": None, "jp-030": None}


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
            self.assertIn("CL-DATA-130", dm, oid)
            self.assertIn("2026-11-30", dm, oid)
            self.assertTrue("http" in dm or "OSM node" in dm or "OSM way" in dm
                            or "OSM relation" in dm, oid)


class SeaAndOffsetCorrectionsTests(unittest.TestCase):
    """The three sea points are now on land, and the two misplaced ones on their feature."""

    def test_sea_points_are_now_on_land(self):
        # 国土地理院 標高API returns a numeric DEM for each of these (18.1 / 41.3 / 45.0 m);
        # the superseded points returned '-----' (no land).
        for oid, lat, lon in (("jp-060-P01", 34.347789, 130.895565),
                              ("jp-041-P01", 44.0948, 145.0094),
                              ("jp-030-P01", 34.237833, 134.647889)):
            doc = load(oid)
            clon, clat = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(clat, lat, delta=1e-6, msg=oid)
            self.assertAlmostEqual(clon, lon, delta=1e-6, msg=oid)

    def test_puyuni_survey_point_is_the_waterfall_not_the_cape(self):
        """The survey's プユニ岬 point is フレペの滝; it must not be adopted."""
        cam = load("jp-041-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 44.0965, 145.0145)
        self.assertGreater(d, 300, "jp-041 must stay on the cape, not at フレペの滝")

    def test_kusasenri_is_not_the_nakadake_article_point(self):
        cam = load("jp-059-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 32.88417, 131.10389)
        self.assertGreater(d, 4000, "草千里 must be 4.7 km W of the 阿蘇山 article point")

    def test_juhyo_is_above_the_gondola_base(self):
        cam = load("jp-042-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 39.955, 140.4919)
        self.assertGreater(d, 3000, "樹氷平 must be 3.5 km from the 阿仁スキー場 山麓")


class KeptPointsTests(unittest.TestCase):
    """Records whose repo point already is the feature keep it, with a reason."""

    def test_kept_points_are_unchanged(self):
        for _place, (pt, oids) in KEPT.items():
            for oid in oids:
                lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
                self.assertAlmostEqual(lat, pt[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(lon, pt[1], delta=1e-6, msg=oid)

    def test_bandaisan_point_is_a_viewpoint_8km_from_the_summit(self):
        cam = load("jp-009-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 37.601111, 140.072222)  # 磐梯山 三角点
        self.assertGreater(d, 7500, "jp-009 is the 裏磐梯 viewpoint, 8 km from the peak")
        self.assertLess(d, 8500, "jp-009 is the 裏磐梯 viewpoint, 8 km from the peak")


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
            if old_alt is None:
                continue
            self.assertNotEqual(seen_alt[place], old_alt,
                                f"regions.py still reports the superseded {place} elevation")


if __name__ == "__main__":
    unittest.main()

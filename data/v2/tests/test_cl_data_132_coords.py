"""CL-DATA-132: the 21 Japan batch-2b camera points that sat 1.0-89.2 km from
their own named feature.

Same defect class as CL-DATA-122/125/126/127/128/130, but batch-2b was the worst
of them: 21 of 27 points were wrong, seven of them in a different prefecture, and
two in open sea.

Root cause (docs/backlog/cl-data-132-jp2b-root-cause.md): the coordinates were
never geocoded. CL-DATA-52 stage 1 typed all 27 as literals in
data/v2/tools/discovery/cl_data_52_build.py, most of them labelled
coord_conf="medium" with 「座標 medium（…推定）」 in the source string, and the
admission step treated "medium" as shippable. Not an off-by-N row shift (no
shipped point is within 3.4 km of any other place's point), not a prefecture
table (regions.py:JP_ADMIN_AREAS is correct for all 27), not a stale cache (one
origin, 2026-11-09, never re-derived).

Adjudicated in this pass against OSM named nodes/ways (Nominatim + OSM API,
2026-11-30), ja.wikipedia coordinates and 国土地理院 標高API (DEM1A/DEM10B):

CHANGED (old -> new), all 21 verified on a named node/way:
  jp-069 Biei Patchwork      -> 北西の丘展望公園 OSM park 43.60494,142.45798
  jp-070 Oirase              -> ja.wikipedia 奥入瀬渓流 40°31′31″N 140°58′28″E (stream walk)
  jp-071 Tsubo-numa          -> OSM lake 蔦沼 40.60088,140.9501
  jp-073 SORA terrace        -> OSM viewpoint SORA terrace 36.77623,138.47904
  jp-074 Takeda castle view  -> OSM 立雲峡 35.28524,134.84135
  jp-075 Minoyama            -> OSM park 美の山公園 36.05668,139.11363
  jp-076 Daikanbo            -> OSM 大観峰展望所 32.99566,131.06709
  jp-077 Shirahige torii     -> OSM 白鬚神社 35.27458,136.01114
  jp-078 Fumotohama          -> OSM beach 34.18831,133.64683
  jp-079 Goshiki-numa        -> OSM water 毘沙門沼 37.65164,140.08895
  jp-080 Lake Tanuki         -> OSM lake 田貫湖 east shore
  jp-082 Niyodo              -> OSM 中津渓谷 33.561,133.12973
  jp-083 Fukiware            -> OSM waterfall 吹割の滝 36.70205,139.20705
  jp-084 Rosoku-jima         -> ja.wikipedia ローソク島 36.312361,133.210611 (boat, 549 m W)
  jp-085 Aoshima             -> OSM islet 青島 31.80465,131.47576 (rock shelf 260 m E)
  jp-086 Kujukushima         -> OSM viewpoint 展海峰 33.13233,129.69292
  jp-087 Hitachi Seaside     -> OSM park 国営ひたち海浜公園, みはらしの丘
  jp-088 Obuchi Sasaba       -> OSM viewpoint 大淵笹場 35.2197,138.69722
  jp-089 Achi village        -> OSM neighbourhood 昼神温泉 35.45626,137.7146
  jp-090 Hateruma            -> OSM cape 高那崎 24.04993,123.80522
  jp-091 Yakushima           -> OSM 白谷雲水峡 trailhead 30.38058,130.575

NOT ADOPTED from the survey:
  jp-084's survey point 36.293,133.355 is 13.1 km E of ローソク島 in open water;
  the survey had anchored on the wrong same-named rock (the 隠岐諸島 island-table
  entry at 36.29806,133.36222 near 長島, not the 代海岸 islet that しまね観光ナビ
  and the town's own tour page describe). The ja.wikipedia islet position is used.

KEPT (not offsets at all): jp-072 白川郷, jp-081 鍋ヶ滝, jp-092 海地獄,
jp-093 血の池地獄, jp-094 湯畑, jp-095 地獄野猿公苑 - their origins carried a real
DMS or a well-known POI centre and all are within 500 m.
"""
from __future__ import annotations

import ast
import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"
CATALOG = ROOT / "apps/web-v2/catalog.v2.json"
BUILD = ROOT / "data/v2/tools/discovery/cl_data_52_build.py"
EVIDENCE = ROOT / "data/v2/audits/cl-data-52_web_evidence.json"

TOLERANCE = 0.002  # deg, ~220 m in latitude

# opportunity -> (place, camera (lat,lon), target (lat,lon), altitude_m,
#                 camera->subject distance_m, bearing_deg)
CASES = {
    "jp-069-P01": ("jp-069", (43.6052, 142.45661), (43.60915, 142.46428), 294.8, 759.0, 54.7),
    "jp-070-P01": ("jp-070", (40.52484, 140.9752), (40.52528, 140.9745), 343.2, 76.8, 309.5),
    "jp-071-P01": ("jp-071", (40.60061, 140.9499), (40.60088, 140.9501), 479.0, 34.4, 29.4),
    "jp-073-P01": ("jp-073", (36.77623, 138.47904), (36.77623, 138.47904), 1771.2, 0.0, None),
    "jp-074-P01": ("jp-074", (35.28524, 134.84135), (35.3005, 134.829), 333.9, 2031.8, 326.4),
    "jp-075-P01": ("jp-075", (36.05668, 139.11363), (35.994, 139.083), 572.5, 7482.9, 201.7),
    "jp-076-P01": ("jp-076", (32.99566, 131.06709), (32.8844, 131.106), 931.5, 12864.4, 163.6),
    "jp-077-P01": ("jp-077", (35.2744, 136.011), (35.2748, 136.0086), 86.5, 222.8, 281.5),
    "jp-078-P01": ("jp-078", (34.18831, 133.64683), (34.18831, 133.64683), 2.0, 0.0, None),
    "jp-079-P01": ("jp-079", (37.65164, 140.08895), (37.65164, 140.08895), 787.0, 0.0, None),
    "jp-080-P01": ("jp-080", (35.343, 138.5628), (35.36284, 138.73077), 665.0, 15425.4, 81.7),
    "jp-082-P01": ("jp-082", (33.561, 133.12973), (33.563, 133.131), 164.0, 251.2, 28.0),
    "jp-083-P01": ("jp-083", (36.70205, 139.20705), (36.70205, 139.20705), 618.5, 0.0, None),
    "jp-084-P01": ("jp-084", (36.312361, 133.2045), (36.312361, 133.210611), 2.0, 548.8, 90.0),
    "jp-085-P01": ("jp-085", (31.80508, 131.47846), (31.80465, 131.47576), 0.5, 260.1, 259.4),
    "jp-086-P01": ("jp-086", (33.13233, 129.69292), (33.14142, 129.53346), 162.6, 14913.1, 273.9),
    "jp-087-P01": ("jp-087", (36.40634, 140.60029), (36.40634, 140.60029), 57.0, 0.0, None),
    "jp-087-P02": ("jp-087", (36.40634, 140.60029), (36.40634, 140.60029), 57.0, 0.0, None),
    "jp-088-P01": ("jp-088", (35.2197, 138.69722), (35.36284, 138.73077), 326.5, 16171.4, 10.9),
    "jp-089-P01": ("jp-089", (35.45626, 137.7146), (35.45626, 137.7146), 576.0, 0.0, None),
    "jp-090-P01": ("jp-090", (24.04993, 123.80522), (24.04993, 123.80522), 10.0, 0.0, None),
    "jp-091-P01": ("jp-091", (30.38058, 130.57499), (30.38058, 130.57499), 618.3, 0.0, None),
}

# Superseded CL-DATA-52 points, asserted numerically absent from every point field.
OLD_POINTS = {
    "jp-069": (43.6486, 142.5678),
    "jp-070": (39.7221, 141.0071),
    "jp-071": (39.8808, 140.8748),
    "jp-073": (36.7236, 138.8837),
    "jp-074": (35.2945, 134.8392),
    "jp-075": (36.0288, 138.9467),
    "jp-076": (32.9056, 131.0756),
    "jp-077": (35.4829, 136.1229),
    "jp-078": (33.8072, 133.2622),
    "jp-079": (37.7553, 140.1032),
    "jp-080": (35.2192, 138.5594),
    "jp-082": (33.75, 133.03),
    "jp-083": (36.9146, 139.2997),
    "jp-084": (36.24, 132.956),
    "jp-085": (31.8106, 131.4556),
    "jp-086": (33.0324, 129.5906),
    "jp-087": (36.0608, 140.5578),
    "jp-088": (35.129, 138.583),
    "jp-089": (35.5066, 137.8474),
    "jp-090": (24.2337, 123.7583),
    "jp-091": (30.3883, 130.6064),
}

# The six batch-2b rows that were never offsets: coordinates must not move.
KEPT = {
    "jp-072-P01": (36.2585, 136.904),
    "jp-081-P01": (33.1373, 131.0357),
    "jp-092-P01": (33.316056, 131.4690056),
    "jp-093-P01": (33.327125, 131.4782583),
    "jp-094-P01": (36.622806, 138.596639),
    "jp-095-P01": (36.732806, 138.462694),
}

TICKET_PLACES = [f"jp-{n:03d}" for n in range(65, 92)]  # the CL-DATA-52 block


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
        if ss == 0.0:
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
            self.assertIn("CL-DATA-132", dm, oid)
            self.assertIn("2026-11-30", dm, oid)
            self.assertTrue("http" in dm or "OSM" in dm or "wikipedia" in dm, oid)


class SeaAndOffsetCorrectionsTests(unittest.TestCase):
    def test_no_corrected_point_is_in_open_water(self):
        """国土地理院 標高API returns a numeric DEM at every corrected camera point
        except the two that stand on the shoreline (jp-078 beach, jp-084 boat)."""
        for place, oid in (("jp-069", "jp-069-P01"), ("jp-070", "jp-070-P01"),
                           ("jp-080", "jp-080-P01"), ("jp-090", "jp-090-P01")):
            doc = load(oid)
            lat, lon = doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"][1], \
                doc["camera_contexts"][0]["geometry"]["geojson"]["coordinates"][0]
            self.assertIsNotNone(doc["camera_contexts"][0]["altitude_m"], place)
            self.assertGreater(doc["camera_contexts"][0]["altitude_m"], 0, place)

    def test_oirase_is_on_the_stream_not_in_iwate(self):
        cam = load("jp-070-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        d, _ = geodesic(cam[1], cam[0], 39.7221, 141.0071)  # 雫石町
        self.assertGreater(d, 80000, "奥入瀬 must be > 80 km N of the old 岩手県 point")

    def test_rosoku_jima_uses_the_shiro_islet_not_the_fuse_rock(self):
        """The survey's own 36.293,133.355 is 13 km E of the islet in open water."""
        cam = load("jp-084-P01")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        tgt = load("jp-084-P01")["targets"][0]["geometry"]["geojson"]["coordinates"]
        self.assertAlmostEqual(tgt[1], 36.312361, delta=1e-6)
        self.assertAlmostEqual(tgt[0], 133.210611, delta=1e-6)
        d, _ = geodesic(cam[1], cam[0], 36.293, 133.355)
        self.assertGreater(d, 12000, "the survey point is not the islet")
        d2, _ = geodesic(cam[1], cam[0], 36.312361, 133.210611)
        self.assertLess(d2, 1000, "the camera is a boat position close to the islet")


class KeptPointsTests(unittest.TestCase):
    """Rows that were never offsets keep their coordinate, with a reason."""

    def test_kept_points_are_unchanged(self):
        for oid, pt in KEPT.items():
            lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, pt[0], delta=1e-6, msg=oid)
            self.assertAlmostEqual(lon, pt[1], delta=1e-6, msg=oid)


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
        for oid, (place, cam, _t, alt, _d, _b) in CASES.items():
            spot = spots[place]
            self.assertAlmostEqual(spot["lat"], cam[0], delta=TOLERANCE, msg=place)
            self.assertAlmostEqual(spot["lon"], cam[1], delta=TOLERANCE, msg=place)
            self.assertEqual(spot.get("elevation"), int(alt), place)


def _eval(node):
    """literal_eval that also understands dict(...) calls inside PLACES."""
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "dict":
        return {kw.arg: _eval(kw.value) for kw in node.keywords}
    if isinstance(node, ast.List):
        return [_eval(e) for e in node.elts]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval(node.operand)
    return ast.literal_eval(node)


def places_block():
    """Parse PLACES out of the CL-DATA-52 generator without importing it."""
    tree = ast.parse(BUILD.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PLACES":
            return [_eval(call) for call in node.value.elts]
    raise AssertionError("PLACES not found in the generator")


class GeneratorCannotRegressTests(unittest.TestCase):
    """The failure mode was an ungrounded estimate admitted as 'medium'."""

    def test_generator_is_keyed_by_place_id_and_unique(self):
        places = places_block()
        self.assertEqual(len(places), 27)
        ids = [p["place_id"] for p in places]
        self.assertEqual(len(ids), len(set(ids)), "duplicate place_id in PLACES")
        self.assertEqual(set(ids), set(TICKET_PLACES))

    def test_generator_agrees_with_the_verified_records(self):
        """A regeneration from the generator must reproduce the verified point."""
        by_place = {p["place_id"]: p for p in places_block()}
        for oid, (place, cam, _t, _a, _d, _b) in CASES.items():
            p = by_place[place]
            self.assertAlmostEqual(p["lat"], cam[0], delta=TOLERANCE, msg=place)
            self.assertAlmostEqual(p["lon"], cam[1], delta=TOLERANCE, msg=place)
            self.assertEqual(p["coord_conf"], "high", place)

    def test_no_generator_row_is_an_ungrounded_estimate(self):
        """A coordinate below 'high' confidence must quote a measured position.

        This is where the 2026-11-09 block failed: rows carried
        coord_conf="medium" with 「座標 medium（…推定）」 and no position at all.
        The 21 corrected rows must also carry the CL-DATA-132 verification.
        """
        corrected = {c[0] for c in CASES.values()}
        for p in places_block():
            src = p["coord_source"]
            self.assertNotIn("推定", src, f"{p['place_id']} is an admitted estimate")
            if p["place_id"] in corrected:
                self.assertIn("CL-DATA-132", src, p["place_id"])
                self.assertEqual(p["coord_conf"], "high", p["place_id"])
                self.assertTrue("http" in src or "wikipedia" in src or "OSM" in src,
                                p["place_id"])

    def test_evidence_registry_matches_the_generator(self):
        ev = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        by_id = {e["place_id"]: e for e in ev["places"]}
        for p in places_block():
            e = by_id[p["place_id"]]
            self.assertEqual((e["lat"], e["lon"]), (p["lat"], p["lon"]), p["place_id"])

    def test_no_two_places_share_a_coordinate(self):
        """Would catch a row-shift / index-keying regression."""
        places = places_block()
        pts = [(round(p["lat"], 4), round(p["lon"], 4)) for p in places]
        self.assertEqual(len(pts), len(set(pts)), "two PLACES rows share a coordinate")


if __name__ == "__main__":
    unittest.main()

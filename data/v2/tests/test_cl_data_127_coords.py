"""CL-DATA-127: nine batch-4 camera points that sat hundreds of metres to kilometres off
their own named feature, plus the tw-023 subject split.

Same defect class as CL-DATA-122 (內洞), CL-DATA-125 (加羅湖/龍頭山/北大武山) and
CL-DATA-126 (batch-3). Each record's weather is sampled at its camera_context point, so a
point on the wrong ridge, valley, coast or settlement samples the wrong air mass.

Corrected (old -> new ground elevation):
  tw-091 司馬庫斯部落觀景點  on the 司馬庫斯產業道路 2,153 m SSE of the hamlet (1,256 m)
  tw-018 日月潭水社壩        12 m from 向山眺望平台 938 m SE of the dam (向山, not the dam)
  tw-109 七股鹽山／潟湖      farmland 547 m from 鹽山頂 (1 m)
  tw-089 觀霧榛山步道觀景點  觀霧山莊 car park 1,716 m NNW (2,102 m -> 2,294 m)
  tw-085 南子吝步道          南雅 harbour shore 599 m WNW at 7 m (-> 196 m summit)
  tw-031 抹茶山              五峰旗 car-park area 3,640 m SSE at 289 m (-> 908 m platform)
  tw-087 大雪山 43K 觀景台    rounded point 8,019 m SSE below the 35K toll station (1,185 m -> 2,269 m)
  tw-111 蓮池潭龍虎塔         pond SE shore 497 m WNW of the pagodas (-> the pagoda stance)
  tw-021 武界部落             river terrace 783 m SW below the village (800 m -> 735 m)

tw-023 頂石棹 was surveyed twice with different readings (0.4 km/11° north tea ridge vs
0.5 km/284° "霧之道口"). Resolution: the two tea-terrace records (P01 茶園梯田, P02 茶園山稜)
move onto the terrace block their titles name (OSM viewpoint node 12389541502, 1,556 m, 556 m
N of the old point at 19.7°); the settlement record (P03, 台18線63.5K 頂石棹聚落琉璃光) keeps
the settlement point, which is verified 44 m from OSM viewpoint node 12797855303. The 284°
reading is a lower west-flank slope point (1,331 m) — OSM puts the 霧之道 trailhead ~200 m ESE
of the settlement point, so that reading was mislabelled and was not adopted.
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
    "tw-091": (("tw-091-P01", "tw-091-P02", "tw-091-P03"), (24.579507, 121.33237),
               (24.579507, 121.33237), 1591.0, 0.0, None),
    "tw-018": (("tw-018-P02", "tw-018-P03"), (23.862754, 120.901874),
               (23.862754, 120.901874), 748.0, 0.0, None),
    "tw-109": (("tw-109-P01",), (23.153962, 120.104199), (23.154215, 120.100122), 1.0, 418.4, 273.8),
    "tw-089": (("tw-089-P01", "tw-089-P02"), (24.490653, 121.114228),
               (24.490653, 121.114228), 2294.0, 0.0, None),
    "tw-085": (("tw-085-P01", "tw-085-P02", "tw-085-P03"), (25.120923, 121.881665),
               (25.120923, 121.881665), 196.0, 0.0, None),
    "tw-031": (("tw-031-P01", "tw-031-P02"), (24.855023, 121.729846),
               (24.855023, 121.729846), 908.0, 0.0, None),
    "tw-087": (("tw-087-P01",), (24.25528, 121.00826), (24.25528, 121.00826), 2269.0, 0.0, None),
    "tw-111": (("tw-111-P01",), (22.68005, 120.29230), (22.680507, 120.292376), 10.0, 51.2, 8.8),
    "tw-021": (("tw-021-P01", "tw-021-P02"), (23.914451, 121.044127),
               (23.914451, 121.044127), 735.0, 0.0, None),
    "tw-023": (("tw-023-P01", "tw-023-P02", "tw-023-P03"), None, None, None, None, None),
}

# tw-023 splits by subject: the two tea-terrace records sit on the terrace block,
# the settlement record keeps the settlement point.
PER_OPPORTUNITY = {
    "tw-023-P01": ((23.479216, 120.70311), (23.479216, 120.70311), 1556.0, 0.0, None),
    "tw-023-P02": ((23.479216, 120.70311), (23.479216, 120.70311), 1556.0, 0.0, None),
    "tw-023-P03": ((23.474492, 120.701277), (23.474492, 120.701277), 1368.0, 0.0, None),
}

# Superseded points, asserted numerically absent from camera/target/navigation.
# tw-085 keeps its superseded point as the *navigation* target on purpose (official
# trailhead arrival point, see NAVIGATION_TARGET_OVERRIDES), so it is checked there
# separately; tw-023's old point is still correct for the settlement record.
OLD_POINTS = {
    "tw-091": (24.5976, 121.3246),
    "tw-018": (23.85495, 120.90546),
    "tw-109": (23.155276, 120.10535),
    "tw-089": (24.506139, 121.113833),
    "tw-031": (24.8225, 121.735),
    "tw-087": (24.1833, 121.0167),
    "tw-111": (22.678695, 120.29691),
    "tw-021": (23.90874, 121.03959),
}
NAV_EXCEPTIONS = {"tw-085"}  # navigation target stays at the official trailhead

TRAILHEAD_085 = (25.1201398, 121.887539)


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


def points_of(doc, include_nav=True):
    """Every [lon, lat] pair a record carries (camera, target, navigation)."""
    out = []
    for cam in doc.get("camera_contexts", []):
        out.append(tuple(cam["geometry"]["geojson"]["coordinates"]))
    for tgt in doc.get("targets", []):
        out.append(tuple(tgt["geometry"]["geojson"]["coordinates"]))
    if include_nav:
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
            if place in NAV_EXCEPTIONS:
                continue
            for oid, cam, _tgt, _alt, _d, _b in expectations(place):
                nav = load(oid)["navigation_targets"][0]
                self.assertAlmostEqual(nav["lat"], cam[0], delta=1e-6, msg=oid)
                self.assertAlmostEqual(nav["lon"], cam[1], delta=1e-6, msg=oid)

    def test_nanzilin_navigation_stays_at_the_official_trailhead(self):
        """Camera Zone and practical arrival point are deliberately separate here."""
        for oid in CASES["tw-085"][0]:
            nav = load(oid)["navigation_targets"][0]
            self.assertAlmostEqual(nav["lat"], TRAILHEAD_085[0], delta=1e-6, msg=oid)
            self.assertAlmostEqual(nav["lon"], TRAILHEAD_085[1], delta=1e-6, msg=oid)

    def test_provenance_names_a_source_and_a_date(self):
        for place in CASES:
            for oid, _c, _t, _a, _d, _b in expectations(place):
                doc = load(oid)
                dm = doc["camera_contexts"][0]["geometry"]["derivation_method"]
                self.assertIn("CL-DATA-127", dm, oid)
                self.assertIn("2026-11-29", dm, oid)
                self.assertTrue("http" in dm, oid)
                rel_dm = doc["observation_relations"][0]["derivation_method"] or ""
                self.assertIn("Vincenty", rel_dm, oid)


class SupersededPointsAreGone(unittest.TestCase):
    def test_old_points_absent_from_the_canonical_records(self):
        for place, old in OLD_POINTS.items():
            for path in sorted(OPPS.glob(f"{place}-P*.json")):
                doc = json.loads(path.read_text(encoding="utf-8"))
                pts = points_of(doc, include_nav=place not in NAV_EXCEPTIONS)
                for lon, lat in pts:
                    self.assertFalse(abs(lat - old[0]) < 1e-4 and abs(lon - old[1]) < 1e-4,
                                     f"{path.name} still carries {old}")

    def test_tw023_terrace_records_moved_and_settlement_record_kept(self):
        for oid in ("tw-023-P01", "tw-023-P02"):
            lon, lat = load(oid)["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(lat, 23.479216, delta=TOLERANCE, msg=oid)
            self.assertAlmostEqual(lon, 120.70311, delta=TOLERANCE, msg=oid)
        lon, lat = load("tw-023-P03")["camera_contexts"][0]["geometry"]["geojson"]["coordinates"]
        self.assertAlmostEqual(lat, 23.474492, delta=1e-5)
        self.assertAlmostEqual(lon, 120.701277, delta=1e-5)

    def test_old_points_absent_from_the_shipped_catalog(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        wanted = {oid for ids, *_ in CASES.values() for oid in ids}
        seen = set()
        for opp in catalog["opportunities"]:
            oid = opp.get("opportunity_id")
            if oid not in wanted:
                continue
            seen.add(oid)
            place = oid.split("-P")[0]
            old = OLD_POINTS.get(place)
            if old is None:
                continue
            for lon, lat in points_of(opp, include_nav=place not in NAV_EXCEPTIONS):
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
        for place in CASES:
            if place == "tw-023":  # settlement point is correct for the place registry
                continue
            cam = CASES[place][1] or PER_OPPORTUNITY[f"{place}-P01"][0]
            self.assertAlmostEqual(spots[place]["lat"], cam[0], delta=TOLERANCE, msg=place)
        self.assertEqual(spots["tw-023"]["lat"], 23.474492)


if __name__ == "__main__":
    unittest.main()

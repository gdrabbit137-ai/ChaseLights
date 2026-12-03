"""CL-DATA-134 part 1 + part 2 data assertions.

PART 1 — the survey-verified camera altitudes. The 景點地理調查 audit sheet
gives one ground altitude per camera; every opportunity of the listed places
must carry it where the field was null, and no non-null value may move:

  tw-001 大屯山助航站        1076 m  (P02 keeps its own 1092 - different camera)
  tw-022 二延平觀景平台      1310 m
  tw-145 東華聖宮             280 m
  tw-148 中寮山蓮花亭         421 m
  tw-163 半天岩紫雲寺後山     425 m
  tw-128 墨硯山 / tw-020 金龍山 / tw-023 頂石棹 already carried values.

PART 2 — three new `city_night` opportunities where the place had a
blue_hour/overlook product but no city-night product at all. The subject is the
lit town below, so the subject distance is a WGS84 Vincenty measurement from the
camera to the built-up area and the visibility floor is derived from it (never
copied from another spot).
"""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPPS = ROOT / "data/v2/opportunities"

TICKET_TAG = "CL-DATA-134 2026-11-30"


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
    distance = b * A * (sig - dsig)
    bearing = math.degrees(math.atan2(cU2 * math.sin(lam),
                                      cU1 * sU2 - sU1 * cU2 * math.cos(lam))) % 360
    return distance, bearing


# Part 1: every opportunity of the place -> the altitude its camera must carry.
BACKFILLED = {
    "tw-001-P01": 1076, "tw-001-P03": 1076, "tw-001-P04": 1076,
    "tw-022-P01": 1310, "tw-022-P02": 1310, "tw-022-P03": 1310, "tw-022-P04": 1310,
    "tw-145-P01": 280,
    "tw-148-P01": 421, "tw-148-P02": 421,
    "tw-163-P01": 425,
}

# Values that were already present and must NOT move (never lower a verified one).
UNTOUCHED = {
    "tw-001-P02": 1092,   # the second Datunshan camera keeps its own reading
    "tw-020-P01": 820, "tw-020-P02": 820, "tw-020-P03": 820, "tw-020-P04": 820,
    "tw-023-P01": 1556, "tw-023-P02": 1556, "tw-023-P03": 1368,
    "tw-128-P01": 157,
}

# Part 2: (opportunity, place, camera lat/lon, subject anchor lat/lon, floor_km)
NEW_CITY_NIGHT = {
    "tw-020-P05": ("tw-020", (23.903848, 120.906425), (23.9666667, 120.9691462), 10),
    "tw-022-P05": ("tw-022", (23.422951, 120.651379), (23.4672945, 120.5176186), 15),
    "tw-023-P04": ("tw-023", (23.474492, 120.701277), (23.4811089, 120.4535412), 26),
}


class CameraAltitudeTests(unittest.TestCase):
    def test_backfilled_altitudes(self):
        for oid, altitude in BACKFILLED.items():
            cam = load(oid)["camera_contexts"][0]
            self.assertEqual(cam["altitude_m"], altitude, oid)

    def test_non_null_values_are_never_lowered_or_changed(self):
        for oid, altitude in UNTOUCHED.items():
            cam = load(oid)["camera_contexts"][0]
            self.assertEqual(cam["altitude_m"], altitude, oid)

    def test_every_place_opportunity_now_carries_an_altitude(self):
        for place in ("tw-001", "tw-020", "tw-022", "tw-023", "tw-128",
                      "tw-145", "tw-148", "tw-163"):
            for path in sorted(OPPS.glob(f"{place}-P*.json")):
                doc = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(doc["place_id"], place, path.name)
                for cam in doc["camera_contexts"]:
                    self.assertIsNotNone(cam["altitude_m"],
                                         f"{path.name}: {cam['id']} still null")

    def test_source_is_recorded_in_the_same_field_as_other_backfills(self):
        for oid in BACKFILLED:
            method = load(oid)["camera_contexts"][0]["geometry"]["derivation_method"]
            self.assertIn(TICKET_TAG, method, oid)
            self.assertIn("camera altitude", method, oid)
            self.assertIn("景點地理調查", method, oid)


class NewCityNightTests(unittest.TestCase):
    # Ids per place as of the CL-PLAYABLE-160 merge: CL-DATA-134 took the then
    # free slot (P05 / P05 / P04) and CL-PLAYABLE-160 later added one more
    # opportunity to each of the three places (P06 / P06 / P05).  The data is
    # right — the id was the next free one when the ticket ran — so this test
    # pins the exact sibling sets instead of re-deriving "max + 1".
    SIBLINGS = {"tw-020": 6, "tw-022": 6, "tw-023": 5}

    def test_ids_are_the_next_free_ones(self):
        for oid, (place, _cam, _subj, _floor) in NEW_CITY_NIGHT.items():
            siblings = sorted(OPPS.glob(f"{place}-P*.json"))
            names = {p.stem for p in siblings}
            self.assertIn(oid, names)
            numbers = sorted(int(s.rsplit("-P", 1)[1]) for s in names)
            # unique and contiguous from P01: no gap, no duplicate, no reuse
            self.assertEqual(numbers, list(range(1, len(numbers) + 1)),
                             f"{place} ids are not a contiguous run: {numbers}")
            self.assertEqual(len(numbers), self.SIBLINGS[place],
                             f"{place} sibling count changed: {numbers}")

    def test_genre_and_subject_framing(self):
        for oid in NEW_CITY_NIGHT:
            doc = load(oid)
            self.assertEqual(doc["condition_contract"]["genre_template"], "city_night", oid)
            self.assertIn("city_night", doc["condition_contract"]["windows"]["time_of_day"])
            self.assertEqual(doc["lifecycle_status"], "draft")
            for lang in ("zh-TW", "en", "ja"):
                self.assertTrue(doc["name_i18n"][lang].strip(), (oid, lang))
                self.assertTrue(doc["description_i18n"][lang].strip(), (oid, lang))

    def test_required_set_has_low_cloud_and_no_total_cloud_anywhere(self):
        for oid in NEW_CITY_NIGHT:
            cc = load(oid)["condition_contract"]
            metrics = [c["metric"] for c in cc["conditions"]]
            required = {c["metric"] for c in cc["conditions"] if c["role"] == "REQUIRED"}
            self.assertIn("cloud_cover_low", required, oid)
            self.assertNotIn("cloud_cover_total", metrics, oid)
            self.assertNotIn("cloud_cover_total",
                             {r["metric"] for r in cc["conditions_v2"]["required"]}, oid)
            # mid cloud is a QUALITY weight only, never a gate.
            mid = [c for c in cc["conditions"] if c["metric"] == "cloud_cover_mid"]
            self.assertEqual(len(mid), 1, oid)
            self.assertEqual(mid[0]["role"], "QUALITY", oid)
            self.assertEqual([q["metric"] for q in cc["conditions_v2"]["quality"]],
                             ["cloud_cover_mid"], oid)

    def test_cl_phys_05_thresholds(self):
        for oid in NEW_CITY_NIGHT:
            by_metric = {c["metric"]: c for c in load(oid)["condition_contract"]["conditions"]}
            self.assertEqual(by_metric["cloud_cover_low"]["operator"], "lte")
            self.assertEqual(by_metric["cloud_cover_low"]["threshold"], 30)
            self.assertEqual(by_metric["precipitation"]["operator"], "lt")
            self.assertEqual(by_metric["precipitation"]["threshold"], 0.2)
            self.assertEqual(by_metric["city_night_window"]["role"], "REQUIRED")
            self.assertIn("-6", by_metric["city_night_window"]["rationale_i18n"]["en"])

    def test_subject_distance_is_a_vincenty_measurement(self):
        for oid, (_place, cam, subj, _floor) in NEW_CITY_NIGHT.items():
            relation = load(oid)["observation_relations"][0]
            expected, bearing = geodesic(cam[0], cam[1], subj[0], subj[1])
            self.assertAlmostEqual(relation["distance_m"], round(expected, 1), places=1, msg=oid)
            self.assertAlmostEqual(relation["azimuth_deg"], round(bearing, 1), places=1, msg=oid)
            self.assertEqual(relation["geometry_mode"], "static_derived")
            target = load(oid)["targets"][0]["geometry"]["geojson"]["coordinates"]
            self.assertAlmostEqual(target[0], subj[1], places=6)
            self.assertAlmostEqual(target[1], subj[0], places=6)

    def test_visibility_floor_is_derived_from_that_distance(self):
        for oid, (_place, _cam, _subj, floor) in NEW_CITY_NIGHT.items():
            doc = load(oid)
            relation = doc["observation_relations"][0]
            self.assertEqual(math.ceil(relation["distance_m"] / 1000.0), floor, oid)
            vis = next(c for c in doc["condition_contract"]["conditions"]
                       if c["metric"] == "visibility")
            self.assertEqual(vis["operator"], "gte")
            self.assertEqual(vis["threshold"], float(floor), oid)
            self.assertEqual(vis["unit"], "km")
            # the arithmetic must be written down, not just the number
            for lang in ("zh-TW", "en", "ja"):
                self.assertIn("CL-DATA-134", vis["rationale_i18n"][lang], (oid, lang))
            self.assertIn(f"{relation['distance_m'] / 1000:.2f} km",
                          vis["rationale_i18n"]["en"], oid)

    def test_floors_differ_per_spot_they_were_not_copied(self):
        floors = [f for (_p, _c, _s, f) in NEW_CITY_NIGHT.values()]
        self.assertEqual(len(set(floors)), 3, floors)
        self.assertNotIn(10, floors[1:], "a copied 10 km floor slipped in")

    def test_no_glazed_light_naming_anywhere(self):
        banned = ("琉璃", "glazed", "glazed_light")
        for oid in NEW_CITY_NIGHT:
            blob = json.dumps(load(oid), ensure_ascii=False)
            for word in banned:
                self.assertNotIn(word, blob, (oid, word))


if __name__ == "__main__":
    unittest.main()

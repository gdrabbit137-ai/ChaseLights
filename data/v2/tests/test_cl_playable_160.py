"""CL-PLAYABLE-160: the owner-approved daylight PLAYABLE cohort.

Proves, against the built repository state:
  * exactly 153 new max_tier=PLAYABLE opportunities over existing places
    (160 minus the seven flow-based waterfall contracts the owner removed from
    the cap table in 2026-12, so their water-flow verdict can reach ✓)
    (459 places / 884 active opportunities stay consistent);
  * every contract parses the owner's 建議門檻 into real evaluator metrics and
    cites its measured sightline;
  * each of the 13 owner conditions is traceable to a real gate or a copy note;
  * the max_tier cap is enforced by the tier derivation, not by copy.
"""
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPP = ROOT / "data/v2/opportunities"
TOOLS = ROOT / "data/v2/tools"
sys.path.insert(0, str(TOOLS))
from cl_playable_160_visibility_rework import DATA_REACH_KM  # noqa: E402

REAL_METRICS = {
    "visibility", "aod_550nm", "cloud_cover_low", "precipitation",
    "wind_speed_10m", "relative_humidity_925hpa", "light_window",
    "seasonal_state",
}
# Owner 2026-12 waterfall spec: the flow-based waterfall contracts were
# re-authored out of the daylight/visibility cohort shape — their metrics are
# the trailing-72h flow derivation plus shoot-time rain, with the golden hour
# kept as an advisory bonus and NO cloud gate. The cohort tests below audit
# every OTHER contract for the visibility shape; waterfall contracts are
# audited by test_cl_phys_06_waterfall_flow.py and must be exempt here.
WATERFALL_METRICS = {"river_flow_state", "precipitation", "golden_hour_window"}


def is_waterfall(doc):
    return (doc.get("condition_contract") or {}).get("genre_template") == "waterfall"
CONDITIONAL = {"tw-010", "tw-034", "tw-035", "tw-038", "tw-073", "jp-018",
               "jp-037", "jp-039", "jp-042", "jp-043", "jp-070", "jp-081",
               "jp-083"}


def load():
    docs = {json.loads(p.read_text(encoding="utf-8"))["opportunity_id"]:
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(OPP.glob("*.json"))}
    caps = json.loads((ROOT / "data/v2/policy/max-tier-caps.json")
                      .read_text(encoding="utf-8"))["caps"]
    cohort = [docs[oid] for oid, cap in caps.items()
              if cap == "PLAYABLE" and oid in docs]
    active = [d for d in docs.values() if d.get("lifecycle_status") != "retired"]
    return list(docs.values()), cohort, active


class PlayableCohortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.cohort, cls.active = load()
        cls.by_place = {d["place_id"]: d for d in cls.cohort}
        # Every active doc by place, for the policy checks below: places whose
        # only capped subject left the cohort still need their venue/seasonal
        # gate audited.
        cls.doc_by_place = {d["place_id"]: d for d in cls.docs
                            if d.get("lifecycle_status") != "retired"}

    def test_counts(self):
        # Owner 2026-12 waterfall spec: the seven flow-based waterfall
        # contracts left the cap table (160 -> 153), keeping distinct places.
        self.assertEqual(len(self.cohort), 153)
        # tw-062-P02's contract (and its cap) was deleted with overcast_soft;
        # tw-082-P05 joins on an existing place -> 152 distinct places.
        self.assertEqual(len({d["place_id"] for d in self.cohort}), 152)
        # CL-OVERCAST 2026-12: 3 overcast_soft-only places deleted -> 456.
        self.assertEqual(len({d["place_id"] for d in self.active}), 456)
        # 881 - 11 overcast_soft contracts deleted -> 870.
        self.assertEqual(len(self.active), 870)

    def test_rejects_absent(self):
        places = {d["place_id"] for d in self.cohort}
        self.assertNotIn("tw-016", places)
        self.assertNotIn("tw-110", places)
        # The three waterfall places left the cap cohort in 2026-12 (their
        # flow-based contracts are uncapped now), so they are no longer here.
        self.assertEqual(places & CONDITIONAL,
                         CONDITIONAL - {"jp-070", "jp-081", "jp-083"})

    def test_every_contract_cites_place_specific_survey(self):
        bad = []
        for d in self.cohort:
            if d["opportunity_id"] == "tw-082-P05":
                continue  # general subject, no measured sightline anchor
            rel = d["observation_relations"][0]
            if not isinstance(rel.get("distance_m"), (int, float)) or rel["distance_m"] <= 0:
                bad.append((d["opportunity_id"], "distance"))
                continue
            if "altitude_m" not in (d.get("camera_contexts") or [{}])[0]:
                bad.append((d["opportunity_id"], "altitude field"))
            claim = d["evidence_claims"][0]["scope_note"]
            if "依據" not in claim or "DATA_STATUS" not in claim:
                bad.append((d["opportunity_id"], "rationale"))
        self.assertEqual(bad, [])
        known = sum(1 for d in self.cohort
                    if (d["camera_contexts"][0].get("altitude_m") is not None))
        # 152 sightline-anchored cohort records (tw-082-P05 has none); the
        # deleted tw-062-P02 removed one altitude row -> 148 known.
        self.assertGreaterEqual(known, 148)

    def test_conditions_use_real_metrics(self):
        bad = []
        for d in self.cohort:
            if is_waterfall(d):
                continue
            cc = d["condition_contract"]
            metrics = {c["metric"] for c in cc["conditions"]}
            if not metrics <= REAL_METRICS:
                bad.append((d["opportunity_id"], metrics - REAL_METRICS))
            if "visibility" not in metrics:
                bad.append((d["opportunity_id"], "no visibility gate"))
            if len({c["rationale_i18n"]["zh-TW"] for c in cc["conditions"]}) < 2:
                bad.append((d["opportunity_id"], "rationales collapsed"))
            for lang in ("zh-TW", "en", "ja"):
                self.assertTrue(d["name_i18n"][lang])
                self.assertTrue(d["description_i18n"][lang])
        self.assertEqual(bad, [])

    def test_waterfall_cohort_uses_the_flow_spec(self):
        """The re-authored waterfall contracts carry T1/T2/T3 and no cloud gate.

        Scanned over ALL docs: the seven flow-based waterfall contracts are no
        longer in the max-tier cohort (their cap was lifted 2026-12), so a
        cohort scan would silently vacate this test. The seven ticket records
        are held to the exact spec; the older flow-based waterfall contracts
        must at least keep flow + rain, a civil-daylight window and no cloud
        clause.
        """
        strict = {"tw-053-P04", "tw-055-P02", "jp-036-P04", "jp-070-P02",
                  "jp-081-P02", "jp-083-P02", "jp-091-P02"}
        seen = set()
        for d in self.docs:
            if not is_waterfall(d) or d.get("lifecycle_status") == "retired":
                continue
            oid = d["opportunity_id"]
            cc = d["condition_contract"]
            metrics = {c["metric"] for c in cc["conditions"]}
            self.assertIn("river_flow_state", metrics, oid)
            self.assertIn("precipitation", metrics, oid)
            self.assertFalse(metrics & {"cloud_cover_total", "cloud_cover_low",
                                        "cloud_cover_mid"}, oid)
            self.assertIn("civil_daylight", cc["windows"]["time_of_day"], oid)
            for c in cc["conditions"]:
                for lang in ("zh-TW", "en", "ja"):
                    self.assertTrue(c["rationale_i18n"][lang], oid)
            flow = next(c for c in cc["conditions"]
                        if c["metric"] == "river_flow_state")
            self.assertEqual((flow["role"], flow["operator"], flow["threshold"]),
                             ("REQUIRED", "none", None), oid)
            if oid in strict:
                seen.add(oid)
                self.assertEqual(metrics, WATERFALL_METRICS, oid)
                self.assertEqual(cc["windows"], {"time_of_day": ["civil_daylight"],
                                                 "seasonal": None})
                for lang in ("zh-TW", "en", "ja"):
                    self.assertNotIn("雲量需", d["description_i18n"][lang])
                    self.assertNotIn("cloud_cover", d["description_i18n"][lang])
        self.assertEqual(seen, strict)

    def test_thirteen_owner_conditions_traceable(self):
        cal = json.loads((ROOT / "data/v2/seasonal-calendar.json").read_text(encoding="utf-8"))
        season = json.loads((ROOT / "data/v2/policy/subject-seasonal-windows.json").read_text(encoding="utf-8"))
        venue = json.loads((ROOT / "data/v2/policy/venue-hours.json").read_text(encoding="utf-8"))
        cal_spots = {oid for e in cal["entries"] for oid in e.get("spots", [])}

        def note(pid):
            return self.doc_by_place[pid]["camera_contexts"][0]["access_notes_i18n"]["zh-TW"]

        # explicit copy notes
        for pid, needle in {
            "tw-010": "阿拉寶灣", "tw-034": "崇德步道封閉", "tw-038": "八拱橋",
            "jp-042": "纜車", "tw-073": "乾潮", "jp-018": "天守閣",
            "jp-081": "預約", "jp-083": "山側",
        }.items():
            self.assertIn(needle, note(pid), pid)
        # real seasonal gates
        for pid in ("tw-035", "tw-073", "jp-043"):
            oid = self.doc_by_place[pid]["opportunity_id"]
            metrics = {c["metric"] for c in self.doc_by_place[pid]["condition_contract"]["conditions"]}
            self.assertIn("seasonal_state", metrics, pid)
            self.assertIn(oid, cal_spots, pid)
        # access-window gates
        for pid in ("jp-037", "jp-039", "jp-070", "jp-083"):
            self.assertIn(self.doc_by_place[pid]["opportunity_id"], season["windows"], pid)
        # venue gates
        # jp-081's capped subject left the cohort but its venue gate must stay.
        for pid in ("jp-018", "jp-081"):
            self.assertIn(self.doc_by_place[pid]["opportunity_id"], venue["venues"], pid)

    def test_max_tier_cap_is_enforced_by_engine(self):
        import build_subject_cards as bsc
        name = {"zh-TW": "測試白天題材", "en": "Test day subject", "ja": "テスト昼題材"}
        caps = {"test-capped": "PLAYABLE"}
        playable = {"subject_short": name, "opportunity_id": "test-capped"}
        normal = {"subject_short": dict(name), "opportunity_id": "test-uncapped"}
        tier, reason = bsc.apply_max_tier_cap("recommend", [playable], caps=caps)
        self.assertEqual(tier, "shootable")
        self.assertEqual(reason, name)
        # one uncapped subject still earns the top tier
        self.assertEqual(
            bsc.apply_max_tier_cap("recommend", [playable, normal], caps=caps)[0],
            "recommend")
        for tier in ("shootable", "not_recommended", None):
            self.assertEqual(
                bsc.apply_max_tier_cap(tier, [playable], caps=caps)[0], tier)
        # the cap is a policy-table lookup, not a key on the subject entry:
        # an entry with no opportunity id can never be capped.
        self.assertEqual(
            bsc.apply_max_tier_cap("recommend", [{"subject_short": name}],
                                   caps=caps)[0], "recommend")

    def test_cap_binds_for_a_real_policy_id(self):
        """A known cohort id caps recommend -> shootable through the policy map."""
        import build_subject_cards as bsc
        caps = bsc.max_tier_caps()
        oid = sorted(caps)[0]
        name = {"zh-TW": "白天題材", "en": "Day subject", "ja": "昼題材"}
        tier, reason = bsc.apply_max_tier_cap(
            "recommend", [{"subject_short": name, "opportunity_id": oid}])
        self.assertEqual((tier, reason), ("shootable", name))


class VisibilityGateRuleTests(unittest.TestCase):
    """The visibility gate is derived from the real camera-to-subject distance.

    Fix round 2026-12-03: the first publish gated visibility at
    ``min(distance, 24 km)`` — the Open-Meteo grid ceiling — so contracts on
    30-80 km subjects asked for 24 km and the copy claimed 24 km "holds the
    outline".  Contracts are never bent to a data ceiling: gate =
    max(1, ceil(1.25 x distance)) with the margin stated in all three
    languages.
    """

    @classmethod
    def setUpClass(cls):
        cls.docs, cls.cohort, _ = load()
        # Waterfall contracts no longer carry a visibility gate (owner 2026-12
        # flow-based spec); the visibility rule applies to the rest.
        # Only records with a measured sightline carry the visibility gate;
        # tw-082-P05 (general, capped PLAYABLE) has no distance anchor.
        cls.gated = [d for d in cls.cohort if not is_waterfall(d)
                     and isinstance(d["observation_relations"][0].get("distance_m"),
                                    (int, float))]

    def _vis(self, doc):
        return next(c for c in doc["condition_contract"]["conditions"]
                    if c["metric"] == "visibility")

    def _distance_km(self, doc):
        return doc["observation_relations"][0]["distance_m"] / 1000.0

    def test_gate_is_never_below_the_measured_distance(self):
        bad = [(d["opportunity_id"], self._distance_km(d), self._vis(d)["threshold"])
               for d in self.gated if self._vis(d)["threshold"] < self._distance_km(d)]
        self.assertEqual(bad, [])

    def test_gate_carries_the_stated_1_25_margin(self):
        """159 of 160 sit exactly on the rule; tw-089-P03 is the pinned exception."""
        bad = []
        for d in self.gated:
            if d["opportunity_id"] == "tw-089-P03":
                continue  # capped by data reach, see the exception tests below
            want = float(max(1, math.ceil(1.25 * self._distance_km(d) - 1e-9)))
            if self._vis(d)["threshold"] != want:
                bad.append((d["opportunity_id"], self._distance_km(d),
                            self._vis(d)["threshold"], want))
        self.assertEqual(bad, [])

    def test_gate_is_at_least_1_25x_distance_except_the_data_reach_exception(self):
        """Direction A: the margin must hold — a gate below 1.25x is too weak."""
        bad = [(d["opportunity_id"], self._distance_km(d), self._vis(d)["threshold"])
               for d in self.gated
               if d["opportunity_id"] != "tw-089-P03"
               and self._vis(d)["threshold"] < 1.25 * self._distance_km(d) - 1e-9]
        self.assertEqual(bad, [])

    def test_only_tw_089_p03_sits_below_the_1_25x_margin(self):
        """The exception cannot spread: exactly one contract is under-margined."""
        below = sorted(d["opportunity_id"] for d in self.gated
                       if self._vis(d)["threshold"] < 1.25 * self._distance_km(d) - 1e-9)
        self.assertEqual(below, ["tw-089-P03"])

    def test_no_gate_exceeds_the_data_reach(self):
        """Direction B: no gate may sit above what the source can actually report."""
        bad = [(d["opportunity_id"], self._vis(d)["threshold"])
               for d in self.gated if self._vis(d)["threshold"] > DATA_REACH_KM]
        self.assertEqual(bad, [])

    def test_tw_089_p03_gate_equals_its_true_distance(self):
        """80 km gate at an 80 km sightline: zero headroom, never 1.25x (100 km)."""
        doc = next(d for d in self.cohort if d["opportunity_id"] == "tw-089-P03")
        distance = self._distance_km(doc)
        self.assertEqual(distance, 80.0)
        self.assertEqual(self._vis(doc)["threshold"], distance)
        self.assertLess(self._vis(doc)["threshold"], 1.25 * distance)

    def test_conditions_v2_mirrors_the_gate(self):
        bad = []
        for d in self.gated:
            value = next(r["value"] for r in d["condition_contract"]["conditions_v2"]["required"]
                         if r["metric"] == "visibility")
            if value != self._vis(d)["threshold"]:
                bad.append(d["opportunity_id"])
        self.assertEqual(bad, [])

    def test_no_contract_claims_a_24_km_outline_or_ceiling_cap(self):
        bad = []
        for d in self.cohort:
            if "24 km" in json.dumps(d["description_i18n"], ensure_ascii=False):
                bad.append((d["opportunity_id"], "24 km copy"))
            if "min(主體距離, 24 km" in d["evidence_claims"][0]["scope_note"]:
                bad.append((d["opportunity_id"], "min() derivation"))
            if is_waterfall(d):
                continue  # flow spec: no visibility gate, so no 1.25x margin copy
            if not isinstance(d["observation_relations"][0].get("distance_m"),
                              (int, float)):
                continue  # no measured sightline (tw-082-P05 general subject)
            if d["opportunity_id"] == "tw-089-P03":
                # the zero-headroom exception must say so, never imply a margin
                for lang, needle in (("zh-TW", "零餘裕"), ("en", "zero headroom"),
                                     ("ja", "余裕ゼロ")):
                    if needle not in d["description_i18n"][lang]:
                        bad.append((d["opportunity_id"], lang, needle))
                continue
            for lang in ("zh-TW", "en", "ja"):
                if "1.25" not in d["description_i18n"][lang]:
                    bad.append((d["opportunity_id"], lang))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

"""CL-PLAYABLE-160: the owner-approved daylight PLAYABLE cohort.

Proves, against the built repository state:
  * exactly 160 new max_tier=PLAYABLE opportunities over existing places
    (459 places / 884 active opportunities stay consistent);
  * every contract parses the owner's 建議門檻 into real evaluator metrics and
    cites its measured sightline;
  * each of the 13 owner conditions is traceable to a real gate or a copy note;
  * the max_tier cap is enforced by the tier derivation, not by copy.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OPP = ROOT / "data/v2/opportunities"
TOOLS = ROOT / "data/v2/tools"
sys.path.insert(0, str(TOOLS))

REAL_METRICS = {
    "visibility", "aod_550nm", "cloud_cover_low", "precipitation",
    "wind_speed_10m", "relative_humidity_925hpa", "light_window",
    "seasonal_state",
}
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

    def test_counts(self):
        self.assertEqual(len(self.cohort), 160)
        self.assertEqual(len({d["place_id"] for d in self.cohort}), 160)
        self.assertEqual(len({d["place_id"] for d in self.active}), 459)
        self.assertEqual(len(self.active), 884)

    def test_rejects_absent(self):
        places = {d["place_id"] for d in self.cohort}
        self.assertNotIn("tw-016", places)
        self.assertNotIn("tw-110", places)
        self.assertEqual(places & CONDITIONAL, CONDITIONAL)

    def test_every_contract_cites_place_specific_survey(self):
        bad = []
        for d in self.cohort:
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
        self.assertGreaterEqual(known, 150)

    def test_conditions_use_real_metrics(self):
        bad = []
        for d in self.cohort:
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

    def test_thirteen_owner_conditions_traceable(self):
        cal = json.loads((ROOT / "data/v2/seasonal-calendar.json").read_text(encoding="utf-8"))
        season = json.loads((ROOT / "data/v2/policy/subject-seasonal-windows.json").read_text(encoding="utf-8"))
        venue = json.loads((ROOT / "data/v2/policy/venue-hours.json").read_text(encoding="utf-8"))
        cal_spots = {oid for e in cal["entries"] for oid in e.get("spots", [])}

        def note(pid):
            return self.by_place[pid]["camera_contexts"][0]["access_notes_i18n"]["zh-TW"]

        # explicit copy notes
        for pid, needle in {
            "tw-010": "阿拉寶灣", "tw-034": "崇德步道封閉", "tw-038": "八拱橋",
            "jp-042": "纜車", "tw-073": "乾潮", "jp-018": "天守閣",
            "jp-081": "預約", "jp-083": "山側",
        }.items():
            self.assertIn(needle, note(pid), pid)
        # real seasonal gates
        for pid in ("tw-035", "tw-073", "jp-043"):
            oid = self.by_place[pid]["opportunity_id"]
            metrics = {c["metric"] for c in self.by_place[pid]["condition_contract"]["conditions"]}
            self.assertIn("seasonal_state", metrics, pid)
            self.assertIn(oid, cal_spots, pid)
        # access-window gates
        for pid in ("jp-037", "jp-039", "jp-070", "jp-083"):
            self.assertIn(self.by_place[pid]["opportunity_id"], season["windows"], pid)
        # venue gates
        for pid in ("jp-018", "jp-081"):
            self.assertIn(self.by_place[pid]["opportunity_id"], venue["venues"], pid)

    def test_max_tier_cap_is_enforced_by_engine(self):
        import build_subject_cards as bsc
        name = {"zh-TW": "測試白天題材", "en": "Test day subject", "ja": "テスト昼題材"}
        playable = {"subject_short": name, "max_tier": "PLAYABLE"}
        normal = {"subject_short": dict(name), "max_tier": None}
        tier, reason = bsc.apply_max_tier_cap("recommend", [playable])
        self.assertEqual(tier, "shootable")
        self.assertEqual(reason, name)
        # one uncapped subject still earns the top tier
        self.assertEqual(bsc.apply_max_tier_cap("recommend", [playable, normal])[0],
                         "recommend")
        for tier in ("shootable", "not_recommended", None):
            self.assertEqual(bsc.apply_max_tier_cap(tier, [playable])[0], tier)


if __name__ == "__main__":
    unittest.main()

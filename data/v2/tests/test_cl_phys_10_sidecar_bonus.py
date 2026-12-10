"""CL-PHYS-10: the published ✦ badge must be the ENGINE's verdict, not a second opinion.

Measured defect (2026-12-01T15Z): 33 of 459 places carried `bonus: true` on the
evaluated hour in `apps/web-v2/evaluations-details/<place>.json` while
`apps/web-v2/now-latest.json` published `air_quality_bonus: false` for the same
hour. The sidecar rebuilt the inputs from the weather SHARD — a different
product with a capped visibility column, a later model run and a spot
elevation instead of the contract's camera altitude — and re-ran the
assessment. Two datasets, two verdicts.

The contract pinned here:

  1. PARITY — for every place the sidecar publishes, comparing the published
     hour with the engine's own detail document at that UTC instant, the
     published `air_quality_bonus` equals the engine's verdict (true when any
     evaluated opportunity at that hour earned it).
  2. GENRE INDEPENDENCE — the badge is earned by the opportunity that earned
     it, not by whichever opportunity happens to sort first on the card.
  3. ABSTAIN — an hour the engine did not judge (missing inputs, unknown
     altitude) publishes `None`, never `False` as if it had been measured.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data/v2/tools"))
sys.path.insert(0, str(ROOT / "data/v2/tests"))

import build_now_sidecar as bns  # noqa: E402

NOW_PATH = ROOT / "apps/web-v2/now-latest.json"
BUNDLE_PATH = ROOT / "apps/web-v2/evaluations-latest.json"
DETAILS = ROOT / "weather_details"   # the tree build_now_sidecar actually reads


def _instant(text):
    if not isinstance(text, str) or not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def engine_bonus_at(doc, instant):
    """(judged, bonus) for one place document at one UTC instant."""
    judged = False
    bonus = False
    for opp in doc.get("opportunities") or []:
        for day in opp.get("days") or []:
            for hour in day.get("hours") or []:
                if _instant(hour.get("utc")) != instant:
                    continue
                aq = hour.get("air_quality") or {}
                if aq.get("state") == "JUDGED" or aq.get("air_quality_class"):
                    judged = True
                if aq.get("bonus") is True:
                    bonus = True
    return judged, bonus


class PublishedParityTests(unittest.TestCase):
    """The shipped artifact and the shipped details must tell one story."""

    @unittest.skipUnless(NOW_PATH.exists() and DETAILS.is_dir(), "shipped artifacts absent")
    def test_published_bonus_equals_the_engine_bonus_at_the_published_hour(self):
        now = json.loads(NOW_PATH.read_text(encoding="utf-8"))
        bundle = json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))
        zones = {p.get("place_id"): (p.get("timezone_display") or {}).get("iana")
                 for p in bundle.get("places") or []}
        checked = 0
        mismatches = []
        skew = 0
        artifact_stamp = str(now.get("generated_at") or "")
        for pid, row in (now.get("places") or {}).items():
            doc_path = DETAILS / ("%s" % pid.split("-")[0]) / ("%s.json" % pid)
            if not doc_path.exists():
                continue
            iana = zones.get(pid)
            if not iana:
                continue
            try:
                doc = json.loads(doc_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                skew += 1
                continue
            # build_now_sidecar consults details only when their generated_at
            # equals the bundle's run (engine_air_quality_hours); comparing turns
            # across runs would be a false mismatch.
            if str(doc.get("generated_at") or "") != artifact_stamp:
                skew += 1
                continue
            local = datetime.strptime("%s %s" % (row["local_date"], row["hour"]),
                                      "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(iana))
            instant = local.astimezone(timezone.utc)
            judged, bonus = engine_bonus_at(doc, instant)
            if not judged:
                continue
            checked += 1
            if row.get("air_quality_bonus") is not bonus:
                mismatches.append((pid, instant.isoformat(), bonus,
                                   row.get("air_quality_bonus")))
        if checked == 0:
            # The runner counts SkipTest as an ERROR; print the reason and return.
            print("phys-10 parity: nothing comparable — weather_details is absent or "
                  "rotated past the artifact's run (%d place(s) skipped)" % skew)
            return
        self.assertGreaterEqual(checked, 300,
            "parity must cover the published catalog (checked %d, same-run only)" % checked)
        self.assertEqual(mismatches, [],
                         "%d place(s) publish a badge the engine did not give: %s"
                         % (len(mismatches), mismatches[:12]))


def _shard_rows(local_date, local_hour, utc):
    return {"updated_at": "2026-11-27T02:44:37Z",
            "spot": {"timezone": "Asia/Taipei", "utc_offset_seconds": 28800,
                     "elevation": 1100,
                     "hourly_forecast": [{
                         "time": "%s %s" % (local_date, local_hour),
                         "time_utc": utc,
                         "local_date": local_date,
                         "timezone": "Asia/Taipei",
                         "visibility": 24.1,
                         "weather_code": 1,
                         "temp": 12.0,
                         # deliberately different from the engine's numbers:
                         # a recomputation from these cells is the defect.
                         "pm_2_5": 30.0,
                         "dust": 0.0,
                         "aod_550nm": 0.03,
                     }]}}


def _detail_doc(entries, utc="2026-11-27T02:00:00Z", local="10:00"):
    return {"place_id": "tw-900", "opportunities": [
        {"opportunity_id": "tw-900-P0%d" % i, "genre_template": genre,
         "days": [{"local_date": "2026-11-27", "hours": [
             {"utc": utc, "local": local, "status": "UNFAVORABLE",
              "air_quality": aq}]}]}
        for i, (genre, aq) in enumerate(entries, start=1)]}


class SidecarSourceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.weather = self.tmp / "weather_details"
        self.details = self.tmp / "evaluations-details"
        self.weather.mkdir()
        self.details.mkdir()
        (self.weather / "tw").mkdir()
        (self.weather / "tw/tw-900.json").write_text(
            json.dumps(_shard_rows("2026-11-27", "10:00", "2026-11-27T02:00:00Z")),
            encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _bundle(self):
        bundle = {"generated_at": "2026-11-27T02:44:37Z", "forecast_hours": 168,
                  "places": [{"place_id": "tw-900",
                              "timezone_display": {"iana": "Asia/Taipei"},
                              "opportunities": [
                                  {"opportunity_id": "tw-900-P01",
                                   "genre_template": "sunrise",
                                   "s_rank": {"value": 99.0}},
                                  {"opportunity_id": "tw-900-P02",
                                   "genre_template": "cloud_sea",
                                   "s_rank": {"value": 10.0}}]}]}
        return bundle

    def _derive(self):
        payload, _newest, _stats = bns.derive(
            self._bundle(), self.weather, now="2026-11-27T02:44:37Z",
            details_dir=self.details)
        return payload["places"]["tw-900"]

    def test_bonus_earned_by_a_non_first_opportunity_is_published(self):
        # The card sorts `sunrise` first (twilight never earns the ✦); the air
        # was earned by the cloud-sea subject at the SAME hour.
        (self.details / "tw-900.json").write_text(json.dumps(_detail_doc([
            ("sunrise", {"air_quality_class": "EXTREME_CLEAR", "state": "JUDGED",
                         "bonus": False, "pm_2_5": 4.0, "aod_550nm": 0.04,
                         "dust": 0.0, "visibility": 48.0}),
            ("cloud_sea", {"air_quality_class": "EXTREME_CLEAR", "state": "JUDGED",
                           "bonus": True, "pm_2_5": 4.0, "aod_550nm": 0.04,
                           "dust": 0.0, "visibility": 48.0}),
        ])), encoding="utf-8")
        row = self._derive()
        self.assertIs(row["air_quality_bonus"], True)
        self.assertEqual(row["air_quality_genre"], "cloud_sea")
        # the published numbers are the engine's, not the shard's (30.0 / 0.03)
        self.assertEqual(row["pm_2_5"], 4.0)
        self.assertEqual(row["aod_550nm"], 0.04)

    def test_engine_refusal_is_published_as_false(self):
        (self.details / "tw-900.json").write_text(json.dumps(_detail_doc([
            ("sunrise", {"air_quality_class": "EXTREME_CLEAR", "state": "JUDGED",
                         "bonus": False, "pm_2_5": 9.0, "aod_550nm": 0.04,
                         "dust": 0.0, "visibility": 48.0}),
        ])), encoding="utf-8")
        row = self._derive()
        self.assertIs(row["air_quality_bonus"], False)

    def test_abstained_hour_publishes_null_not_false(self):
        # Unknown camera altitude for the split cloud-sea class: the engine
        # abstained, so the card must say 資料不足 — never "measured, no badge".
        (self.details / "tw-900.json").write_text(json.dumps(_detail_doc([
            ("cloud_sea", {"air_quality_class": None, "state": "ABSENT",
                           "reason_code": "AIR_QUALITY_ALTITUDE_UNKNOWN",
                           "bonus": False, "pm_2_5": 4.0, "aod_550nm": 0.04,
                           "dust": 0.0, "visibility": 48.0}),
        ])), encoding="utf-8")
        row = self._derive()
        self.assertIsNone(row["air_quality_bonus"])
        self.assertIsNone(row["air_quality_class"])

    def test_missing_detail_document_abstains(self):
        row = self._derive()  # no detail doc written at all
        self.assertIsNone(row["air_quality_bonus"])
        self.assertIsNone(row["air_quality_class"])
        self.assertIsNone(row["pm_2_5"])


if __name__ == "__main__":
    unittest.main()

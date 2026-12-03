"""CL-VIS-SRC: the details artifact publishes the visibility leg, per hour.

The bug this pins (found by reading the live `evaluations-details` artifact):
`air_quality_detail()` published the visibility NUMBER but never the leg it
came from. The client's `visibilityText(km, src)` treated an absent `src` as
"not best_match" and printed 「≥ 24 km（資料上限）」 for every hour at or above
24.1 km — including real 62.9 km best_match readings. The lie the legacy-shard
ticket removed had re-entered through the details path.

What is pinned here:
  * the v2 adapter stamps its visibility cell with the leg it actually fetched
    (VISIBILITY_SOURCE — best_match, because `_forecast_params` sends no
    `models=`), and the DETAILS ROW carries that marker verbatim;
  * a cell that came from a clamped `gfs_seamless` leg is published as
    `gfs_seamless` — the marker follows the source, it is never hardcoded;
  * a producer that declares no leg publishes `null`, so the client prints the
    real number instead of asserting a cap nobody can prove.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


eb = _load("evaluate_batch", ROOT / "packages/core-v2/tools/evaluate_batch.py")
adapter = _load("open_meteo_batch", ROOT / "packages/core-v2/adapters/open_meteo_batch.py")

T0 = 1796260800  # 2026-12-03T04:00:00Z
T1 = T0 + 3600


def _artifact(visibility_metres):
    """A real adapter artifact for one place, two contiguous hours."""
    hourly = {field: [None, None] for field in adapter.FORECAST_FIELDS}
    hourly["time"] = [T0, T1]
    hourly["visibility"] = list(visibility_metres)
    forecast = {"hourly": hourly}
    aq = {"hourly": {"time": ["2026-12-03T04:00", "2026-12-03T05:00"],
                     "aerosol_optical_depth": [0.11, 0.12],
                     "pm2_5": [12.1, 13.0],
                     "dust": [0.0, 0.5]}}
    return adapter._artifact_from_payload(
        23.5, 120.8, forecast, "u", "0" * 64, aq, "u", "0" * 64,
        "2026-12-03T03:00:00Z")


def _detail_rows(values):
    """The evaluator's OWN details row builder for one hour bucket."""
    assessment = eb.air_quality_assessment(values, genre="mountain_view")
    return eb.detail_hour_rows(
        {"valid_at_utc": "2026-12-03T04:00:00Z", "values": values},
        datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
        "UNFAVORABLE", [], {}, {}, None, None,
        local_date="2026-12-03", local_start_min=0,
        air_quality=assessment)


class AdapterLegTests(unittest.TestCase):
    def test_adapter_stamps_the_leg_it_fetched(self):
        # No `models=` in the request → Open-Meteo resolves best_match, and the
        # cell says so. This is the one declaration the engine reads.
        self.assertEqual(adapter.VISIBILITY_SOURCE, "best_match")
        self.assertNotIn("models", adapter._forecast_params(23.5, 120.8, 24))
        artifact = _artifact([60120.0, 62920.0])
        for hour in artifact["hours"]:
            self.assertEqual(hour["values"]["visibility"]["source"],
                             adapter.VISIBILITY_SOURCE)

    def test_unavailable_cell_declares_no_leg(self):
        artifact = _artifact([None, 62920.0])
        self.assertNotIn("source", artifact["hours"][0]["values"]["visibility"])
        self.assertEqual(artifact["hours"][0]["values"]["visibility"]["state"],
                         "UNAVAILABLE")


class DetailsProvenanceTests(unittest.TestCase):
    def test_details_hour_publishes_best_match(self):
        artifact = _artifact([60120.0, 62920.0])
        rows = _detail_rows(artifact["hours"][0]["values"])
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["visibility_source"], adapter.VISIBILITY_SOURCE)
        self.assertEqual(row["air_quality"]["visibility_source"],
                         adapter.VISIBILITY_SOURCE)
        # The number itself is the real reading, never lifted or clamped.
        self.assertAlmostEqual(row["air_quality"]["visibility"], 60.12, places=2)

    def test_a_gfs_seamless_value_is_published_as_gfs_seamless(self):
        # The marker follows the SOURCE, not a literal: a value that came from
        # the clamped shard leg must still be labelled gfs_seamless (and only
        # such an hour may keep the cap label).
        artifact = _artifact([24140.0, 24140.0])
        values = dict(artifact["hours"][0]["values"])
        values["visibility"] = dict(values["visibility"], source="gfs_seamless")
        row = _detail_rows(values)[0]
        self.assertEqual(row["visibility_source"], "gfs_seamless")
        self.assertEqual(row["air_quality"]["visibility_source"], "gfs_seamless")

    def test_an_undeclared_leg_publishes_null(self):
        artifact = _artifact([60120.0, 62920.0])
        values = dict(artifact["hours"][0]["values"])
        values["visibility"] = {"value": 62.92, "unit": "km",
                                "state": "AVAILABLE", "reason_code": None}
        row = _detail_rows(values)[0]
        self.assertIsNone(row["visibility_source"])
        self.assertIsNone(row["air_quality"]["visibility_source"])
        self.assertAlmostEqual(row["air_quality"]["visibility"], 62.92, places=2)


if __name__ == "__main__":
    unittest.main()

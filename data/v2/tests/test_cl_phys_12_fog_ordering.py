"""CL-PHYS-12 (owner ruling 2026-12-03, option C): fog_state judging order.

The old order tested `vis > FOG_NO_FOG_KM (1.0) -> no_fog` BEFORE saturation, so a
0.6–2.5 km humid hour could never become `forming`. Correct order:

  1. 0.05 <= vis <= 0.5                     -> fog
  2. vis <= FOG_CANDIDATE_MAX_KM (2.5) and
     rh >= 95 and (T - Td) < 1.0            -> forming
  3. vis > FOG_CANDIDATE_MAX_KM             -> no_fog
  4. otherwise (candidate band, not saturated) -> not_forming

Per-contract params are deliberately NOT read: one shared cell per place/hour
cannot serve two contracts at the same place with different params.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

spec = importlib.util.spec_from_file_location(
    "evaluate_batch_phys12", ROOT / "packages/core-v2/tools/evaluate_batch.py")
assert spec is not None and spec.loader is not None
eb = importlib.util.module_from_spec(spec)
sys.modules["evaluate_batch_phys12"] = eb
spec.loader.exec_module(eb)


def cell(value, unit=""):
    return {"state": "AVAILABLE", "value": value, "unit": unit}


def hour(vis, rh=None, temp=None, dew=None):
    values = {"visibility": cell(vis, "km")}
    if rh is not None:
        values["relative_humidity_2m"] = cell(rh, "%")
    if temp is not None:
        values["temperature_2m"] = cell(temp, "°C")
    if dew is not None:
        values["dew_point_2m"] = cell(dew, "°C")
    return {"values": values}


def level(**kw):
    return eb.fog_states([hour(**kw)])[0].get("value")


def test_dense_fog_still_wins():
    assert level(vis=0.3) == "fog"
    assert level(vis=0.05) == "fog"
    assert level(vis=0.5) == "fog"


def test_humid_hour_above_one_km_is_now_forming():
    # the ordering bug: 1.5 km was `no_fog` before saturation was ever consulted
    assert level(vis=1.5, rh=96.0, temp=10.0, dew=9.5) == "forming"
    assert level(vis=2.4, rh=95.0, temp=8.0, dew=7.2) == "forming"


def test_dry_hour_in_candidate_band_is_not_forming():
    assert level(vis=1.5, rh=80.0, temp=10.0, dew=2.0) == "not_forming"
    assert level(vis=2.0, rh=96.0, temp=10.0, dew=6.0) == "not_forming"  # spread 4.0


def test_beyond_candidate_band_is_no_fog_even_if_saturated():
    assert level(vis=3.0, rh=99.0, temp=10.0, dew=9.9) == "no_fog"
    assert level(vis=9.0, rh=100.0, temp=10.0, dew=10.0) == "no_fog"


def test_missing_supporting_cells_never_fabricate_forming():
    # candidate band with visibility only: cannot establish saturation
    assert level(vis=1.2) == "not_forming"


def test_missing_visibility_is_unknown_not_a_guess():
    assert eb.fog_states([{"values": {"visibility": {"state": "UNAVAILABLE"}}}])[0]["state"] == "UNKNOWN"


def test_cell_matches_fog_states_at_default_params():
    """_fog_state_cell at the default params must equal the shared cell."""
    cases = [
        hour(vis=0.3),
        hour(vis=0.5, rh=97.0, temp=10.0, dew=9.5),
        hour(vis=0.8, rh=96.0, temp=10.0, dew=9.6),
        hour(vis=1.5, rh=95.0, temp=10.0, dew=9.5),
        hour(vis=1.5, rh=90.0, temp=10.0, dew=5.0),
        hour(vis=2.8, rh=93.5, temp=10.0, dew=8.9),
        hour(vis=9.0, rh=99.0, temp=10.0, dew=9.9),
        {"values": {}},
    ]
    for case in cases:
        assert (eb._fog_state_cell(case["values"])
                == eb.fog_states([case])[0]), case


def test_cell_honours_per_contract_params():
    """Same hour, different saturation params -> different verdicts."""
    values = hour(vis=2.8, rh=93.5, temp=10.0, dew=8.9)["values"]
    assert eb._fog_state_cell(values, 3.0, 93.0, 1.2)["value"] == "forming"
    assert eb._fog_state_cell(values, 2.5, 95.0, 1.0)["value"] == "no_fog"
    assert eb._fog_state_cell(values, 2.8, 93.5, 1.1)["value"] == "forming"
    assert eb._fog_state_cell(values, 2.7, 93.5, 1.1)["value"] == "no_fog"

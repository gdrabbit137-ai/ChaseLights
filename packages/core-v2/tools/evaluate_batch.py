#!/usr/bin/env python3
"""Batch V2 opportunity evaluation — GUIDANCE-only live verdicts (owner-authorized 2026-10-26).

Evaluates every genre-contracted opportunity against real Open-Meteo forecast
data (72h) plus deterministic astronomy, and publishes an evaluation-bundle
v0.1 artifact for the web-v2 UI.

Honesty contract (owner-ratified evaluation semantics):
- All conditions are GUIDANCE-mode with provisional/approved calibration.
  Results are guidance, never FAVORABLE: `live_recommendation` is always false
  and `runtime_availability` is GUIDANCE_ONLY. FAVORABLE stays locked until
  thresholds are calibrated against real shoot outcomes.
- REQUIRED-tier condition FAIL at an hour -> UNFAVORABLE for that hour.
  Any REQUIRED UNKNOWN -> NOT_EVALUABLE. Otherwise GUIDANCE_SATISFIED.
- Known-honest gaps stay UNKNOWN: water_surface_state (tide-decided shoreline
  subjects — CL-DATA-72 batch A item 4) has no live observation source
  (propagate_unknown); landform_present is the owner-declared static presence
  (deterministic PASS).
- CL-DATA-72 batch A bridges the two former no-source metrics:
  * seasonal_state is now computed from data/v2/seasonal-calendar.json
    (current_season first, typical_window fallback, neither -> UNKNOWN) —
    CL-COND-A8.
  * reflection contracts evaluate the DERIVED water_reflection_state
    (wind/precipitation/temperature proxy: mirror / shootable / unfit) —
    CL-COND-A7; tide-decided shoreline subjects keep water_surface_state and
    degrade to NOT_EVALUABLE honestly.
- Provider provenance (URL, SHA256, retrieval time, grid point) is carried for
  every place; freshness is bounded by the pilot policy (6h -> STALE).

Usage:
  python packages/core-v2/tools/evaluate_batch.py --out apps/web-v2/evaluations-latest.json
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


# CL-PLAYABLE-160: the per-opportunity verdict caps are an OWNER POLICY table
# (data/v2/policy/max-tier-caps.json), not an evaluation fact. They are
# resolved by the consumer (build_subject_cards.py) from that table; this
# builder never reads or republishes them, so the owner-gated evaluation
# bundle stays schema-clean and carries no product-tier decision.
for entry in (str(ROOT / "packages/core-v2"), str(ROOT / "packages/models-v2"), str(ROOT)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from adapters import open_meteo_batch as adapter  # noqa: E402
from adapters.threshold_observations import METRIC_FIELDS, compare  # noqa: E402
from astro_hourly import (  # noqa: E402
    ASTRO_SAMPLING_PROVENANCE, WINDOW_SAMPLE_OFFSETS, hour_observations,
    sun_events_span, window_pass_profiles)
# CL-PHYS-04: the SAME solar-altitude contract astro_hourly samples with —
# the daylight gate never re-implements solar geometry.
from solar_window import _solar_altitude_deg  # noqa: E402
import quality_engine  # noqa: E402  CL-DATA-80 QUALITY scoring engine (v2)

BUNDLE_VERSION = "0.2.0"  # CL-DATA-80: quality-engine fields (engine/s_rank/good_hours_v2)
ASTRO_METRICS = {"sun_azimuth_deg", "sunrise_time_window", "sunset_window", "blue_hour_window",
                 "golden_hour_window", "astronomical_darkness",
                 "moon_illumination_fraction", "moon_altitude",
                 "moon_target_separation_deg", "moon_illuminance_proxy",
                 "galactic_core_altitude", "city_night_window",
                 # CL-DATA-78 Phase 1 spec-standard astro key aliases (§2)
                 # plus moon_azimuth_deg (view-azimuth separation branch).
                 "moon_azimuth_deg", "moon_altitude_deg",
                 "moon_illumination", "galactic_core_altitude_deg",
                 "light_window", "daylight_window",
                 # CL-DATA-73: misty-forest soft-light + morning windows.
                 "soft_light_window", "morning_window",
 # CL-DATA-74: five-genre alpenglow window.
                 "alpenglow_window"}

# CL-UI-23: metrics that ARE a time window (window membership). A contract that
# already declares one of these is time-window aware; the evaluation layer does
# not second-guess it.
TIME_WINDOW_METRICS = {"sunrise_time_window", "sunset_window",
                       "blue_hour_window", "golden_hour_window",
                       "astronomical_darkness", "city_night_window",
                       "light_window", "daylight_window",
                       # CL-DATA-73: misty-forest soft-light + morning windows.
                       "soft_light_window", "morning_window",
 # CL-DATA-74: five-genre alpenglow window.
                       "alpenglow_window"}
# CL-UI-23: genre templates whose subject semantics require a night hours
# window but whose current owner contracts carry no time-window condition
# (data-layer gap, owner gate pending). The evaluation layer enforces the
# window deterministically from astronomy so a daytime hour can never become
# a "good hour" for a night subject. Syncing these into the contracts remains
# an owner decision; when a contract adds a real time-window condition, the
# gate automatically stands down (condition already in TIME_WINDOW_METRICS).
EVAL_TIME_WINDOW_GATES = {
    "city_night": "city_night_window",
    # CL-PHYS-03 §5 (data half): the three moonlit_scene subjects carry no
    # time-window condition at all, so their night hours were emitted with no
    # window semantics. The evaluation layer supplies the deterministic
    # astronomical-darkness window so deep-night hours (00:00–04:00) are
    # legitimate windows with their own code, never a generic 非建議. The gate
    # stands down automatically once a contract declares a real window metric.
    "moonlit_scene": "astronomical_darkness",
}
GATE_CONDITION_ID = "EVALGATE-city_night-window"
GATE_CONDITION = {
    "id": GATE_CONDITION_ID,
    "role": "REQUIRED",
    "domain": "ASTRONOMY",
    "evaluation_mode": "GUIDANCE",
    "capability": "CONDITIONS",
    "metric": "city_night_window",
    "operator": "none",
    "condition_tier": "MAIN",
    "notes_i18n": {
        "zh-TW": "CL-UI-23 評估層時間窗：夜景題材的小時桶須整桶日落在地平線下"
                 "（太陽仰角 ≤ -6°）。此閘門來自評估層（契約尚未含時間窗，待 owner 補）。",
        "en": "CL-UI-23 evaluation-layer time gate: a city-night hour bucket "
              "qualifies only when the whole bucket is after civil dusk (sun "
              "elevation <= -6 deg). Owner contracts pending a real window "
              "condition; this gate stands down automatically once added.",
        "ja": "CL-UI-23 評価層の時間ゲート: 夜景題材の時間バケツは全体が薄暮後"
              "（太陽高度 ≤ -6°）であることを要する。契約の時間窓追加後は自動解除。",
    },
}


def eval_conditions_for(contract):
    """Owner conditions plus the evaluation-layer time-window gate.

    The gate is injected at evaluation time (never written into the owner
    contract): a genre whose subject requires night hours gets a REQUIRED
    window-membership condition when the contract itself declares no
    time-window metric. condition_contract_sha256 stays over the owner
    contract only.
    """
    conditions = list(contract.get("conditions") or [])
    metric = EVAL_TIME_WINDOW_GATES.get(contract.get("genre_template"))
    if not metric:
        return conditions
    if any(c.get("metric") in TIME_WINDOW_METRICS for c in conditions):
        return conditions
    if metric == GATE_CONDITION["metric"]:
        return conditions + [GATE_CONDITION]
    # CL-PHYS-03 §5: per-genre gate built from the same shape (one shared
    # implementation, no per-subject ifs).
    gate = dict(GATE_CONDITION, id=f"EVALGATE-{contract['genre_template']}-window",
                metric=metric)
    return conditions + [gate]
DECLARED_PASS_METRICS = {"landform_present"}
# CL-DATA-72 batch A: seasonal_state leaves NO_SOURCE_METRICS — the verdict is
# now computed from data/v2/seasonal-calendar.json (CL-COND-A8, deterministic
# date-window matching). water_surface_state stays a known-honest gap: the
# tide-decided shoreline subjects (天空之鏡/潮汐決定型, e.g. tw-015 高美濕地)
# keep it REQUIRED and degrade to NOT_EVALUABLE (CL-COND-A7 owner ruling).
NO_SOURCE_METRICS = {"water_surface_state"}
# CL-DATA-77: spring-tide band proxy thresholds (jp-030-P01 whirlpools) —
# syzygy (new/full moon) drives spring tides; the band is ~syzygy ±2.7 days,
# proxied by moon illumination <=8% or >=92% (provisional, astro-only input).
SPRING_TIDE_ILLUM_MAX = 0.08
SPRING_TIDE_ILLUM_MIN = 0.92
# Display-only local clocks (approximate; Place index time_zone is UNKNOWN).
# CL-UI-24: offset = local time − UTC, so western (negative-longitude) zones
# are NEGATIVE (America/Los_Angeles −8, Denver −7, New_York −5, Anchorage −9).
# These are standard-time (display approximation) values; DST is out of scope.
TZ_DISPLAY = [
    ((54, 72, -170, -130), "America/Anchorage", -9),
    ((32, 55, -130, -114), "America/Los_Angeles", -8),
    ((30, 49, -114, -96), "America/Denver", -7),
    # CL-CI-33: the Denver box required lat>=30, which left a gap covering
    # Big Bend (us-106, 29.17/-103.61) and the rest of the southern US
    # between the Rockies and the East box — those resolved UNKNOWN and the
    # bundle failed schema validation against the old constant pin.
    ((25, 49, -114, -92), "America/Chicago", -6),
    ((24, 50, -96, -66), "America/New_York", -5),
    # CL-DATA-43: Hawaii (us-112..118) was falling through to the iana=null /
    # offset=0 fallback, rendering sunrise/sunset good_hours in UTC — Makapuʻu
    # (us-117) showed its 17:00Z sunrise as 17:00 local instead of ~07:00.
    ((18, 23, -161, -154), "Pacific/Honolulu", -10),
    ((21, 26.6, 117.5, 122.2), "Asia/Taipei", 8),
    ((23, 46, 122.2, 146), "Asia/Tokyo", 9),
]


def static_timezone(lat, lon):
    for (lat_lo, lat_hi, lon_lo, lon_hi), zone, offset in TZ_DISPLAY:
        if lat_lo <= lat <= lat_hi and lon_lo <= lon <= lon_hi:
            return zone, offset
    # CL-DATA-43: a miss must propagate UNKNOWN, never a fake 0 offset —
    # 0 rendered UTC as if it were local. Callers keep the hour arithmetic
    # on offset 0 but label the place timezone_display UNKNOWN with nulls.
    return None, None


# ---------------------------------------------------------------------------
# CL-DATA-72 batch A — CL-COND-A8: seasonal-window bridge (data/v2/audits/
# challenger-15-conditions-audit.md A8). seasonal_state was hard-coded into
# NO_SOURCE_METRICS while data/v2/seasonal-calendar.json sits in the repo with
# owner-maintained typical windows (and sourced current-season live windows):
# 764/764 evaluations were UNKNOWN and every flower-season subject was
# NOT_EVALUABLE on otherwise-good days. The window verdict is a deterministic
# calendar-date match — no live observation source is needed.
#
# Hemisphere/latitude semantics: calendar windows are PER-SPOT owner-maintained
# entries in the spot's own local calendar (e.g. 北半球 12-05~01-15 落羽松窗);
# the evaluator matches them against the hour's LOCAL date, so the
# northern/southern distinction lives entirely in the owner data — no global
# hemisphere flip is hard-coded here, and a future southern-hemisphere spot is
# simply maintained with its own local windows. Window endpoints are inclusive
# MM-DD pairs; a window whose start > end wraps across New Year.
SEASONAL_CALENDAR_PATH = ROOT / "data/v2/seasonal-calendar.json"


def load_seasonal_calendar():
    """Map opportunity_id -> [seasonal entry, ...] from seasonal-calendar.json.

    Fail-closed per the calendar's own _meta rule: a current_season entry
    without source_url + retrieved_at is ignored (never trusted as a live
    window), leaving the climatological typical window.
    """
    try:
        data = json.loads(SEASONAL_CALENDAR_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    by_spot = {}
    for entry in data.get("entries") or []:
        current = entry.get("current_season")
        if current and not (current.get("start") and current.get("end")
                            and current.get("source_url")
                            and current.get("retrieved_at")):
            current = None  # fail-closed: unsourced "live" windows are ignored
        by_spot_entry = {
            "plant_id": entry.get("plant_id"),
            "typical_window": entry.get("typical_window"),
            "current_season": current,
        }
        for spot in entry.get("spots") or []:
            by_spot.setdefault(spot, []).append(by_spot_entry)
    return by_spot


def _mmdd_inside(md, window):
    """Inclusive MM-DD window membership, wrap-aware across New Year."""
    start, end = window.get("start"), window.get("end")
    if not (isinstance(start, str) and isinstance(end, str)
            and len(start) == 5 and len(end) == 5):
        return False
    if start <= end:
        return start <= md <= end
    return md >= start or md <= end


def seasonal_window_verdict(entries, local_date):
    """CL-COND-A8 verdict for one hour's local date: window_open/closed.

    current_season (sourced live window, full dates) takes precedence over
    typical_window (climatological MM-DD); either matching = window_open.
    Neither matches = window_closed (FAIL — the hour is honestly unfavorable,
    no longer an UNKNOWN that blinds the whole subject). Fail-closed: a
    current_season without source_url + retrieved_at is never trusted (the
    calendar's own _meta rule), regardless of the caller.
    """
    if local_date is None:
        return "UNKNOWN", "LOCAL_DATE_UNAVAILABLE"
    date_iso = local_date.isoformat()
    md = date_iso[5:]
    typical_open = None
    for entry in entries or []:
        current = entry.get("current_season")
        if (current and current.get("source_url") and current.get("retrieved_at")
                and current["start"] <= date_iso <= current["end"]):
            return "PASS", (f"SEASONAL_WINDOW_OPEN(current_season "
                            f"{current['start']}~{current['end']}, "
                            f"plant={entry.get('plant_id')})")
        typical = entry.get("typical_window")
        if typical and typical_open is None and _mmdd_inside(md, typical):
            typical_open = (f"SEASONAL_WINDOW_OPEN(typical "
                            f"{typical['start']}~{typical['end']}, "
                            f"plant={entry.get('plant_id')})")
    if typical_open is not None:
        return "PASS", typical_open
    plant = ",".join(sorted({e.get("plant_id") or "?" for e in entries or []}))
    return "FAIL", f"SEASONAL_WINDOW_CLOSED({date_iso} outside {plant})"


def venue_open_verdict(condition, local_start_min):
    """CL-DATA-68: deterministic venue operating-window verdict.

    The window is declared on the condition as threshold ["HH:MM", "HH:MM"]
    (open, close) in the venue's local display clock; an hour bucket
    qualifies only when its START sits inside [open, close). Overnight
    windows (close <= open) and out-of-range clocks are malformed and fail
    closed as UNKNOWN — never a fabricated PASS/FAIL.
    """
    threshold = condition.get("threshold")
    if local_start_min is None:
        return "UNKNOWN", "LOCAL_TIME_UNAVAILABLE"
    if (not isinstance(threshold, list) or len(threshold) != 2
            or not all(isinstance(x, str) for x in threshold)):
        return "UNKNOWN", "VENUE_WINDOW_MALFORMED"

    def _minutes(token):
        hh, mm = token.split(":")
        return int(hh) * 60 + int(mm)

    try:
        open_min = _minutes(threshold[0])
        close_min = _minutes(threshold[1])
    except (ValueError, AttributeError):
        return "UNKNOWN", "VENUE_WINDOW_MALFORMED"
    if not (0 <= open_min < close_min <= 1440):
        return "UNKNOWN", "VENUE_WINDOW_MALFORMED"
    ok = open_min <= local_start_min < close_min
    return ("PASS" if ok else "FAIL"), (
        f"VENUE_OPEN_WINDOW({threshold[0]}-{threshold[1]})")


def condition_verdict(condition, values, astro_row, month=None,
                      local_start_min=None, local_date=None):
    """Return (verdict, detail) with verdict in PASS/FAIL/UNKNOWN."""
    metric = condition["metric"]
    operator = condition.get("operator")
    threshold = condition.get("threshold")
    if metric in PHYS_GATE_METRICS:
        # CL-PHYS-02/03 evaluation-layer gates (in_cloud_fog /
        # data_contradiction / cloud_sea_inversion / fog_visibility /
        # data_floor / season + venue policy) — derived cells, judged by their
        # single predicate, never by the generic field mapping.
        return phys_gate_verdict(condition, values,
                                 local_start_min=local_start_min,
                                 local_date=local_date)
    if metric in NO_SOURCE_METRICS:
        return "UNKNOWN", "NO_LIVE_OBSERVATION_SOURCE"
    if metric in DECLARED_PASS_METRICS:
        return "PASS", "OWNER_DECLARED_PRESENCE"
    if metric == "seasonal_state":
        # CL-DATA-72 batch A / CL-COND-A8: deterministic seasonal-window
        # verdict from seasonal-calendar.json (current_season first, typical
        # fallback, neither -> UNKNOWN). The contract threshold is the display
        # value "window_open" (eq); anything else fails closed as malformed.
        if operator != "eq" or threshold != "window_open":
            return "UNKNOWN", "UNSUPPORTED_SEASONAL_THRESHOLD"
        if not condition.get("seasonal_entries"):
            return "UNKNOWN", "NO_SEASONAL_CALENDAR_ENTRY"
        return seasonal_window_verdict(condition.get("seasonal_entries"),
                                       local_date)
    if metric == "water_reflection_state":
        # CL-DATA-72 batch A / CL-COND-A7: the reflection family evaluates the
        # DERIVED surface-state proxy (water_reflection_state: mirror /
        # shootable / unfit) that the batch runner computes per hour from wind,
        # precipitation history and air temperature. The contract carries no
        # threshold (operator "none"): only the "unfit" level vetoes —
        # mirror/shootable both satisfy the condition.
        cell = values.get("water_reflection_state") if isinstance(values, dict) else None
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return "UNKNOWN", "REFLECTION_STATE_DERIVATION_UNAVAILABLE"
        level = cell.get("value")
        if level not in ("mirror", "shootable", "unfit"):
            return "UNKNOWN", "REFLECTION_STATE_INVALID_LEVEL"
        if operator in ("none", None, "neq"):
            passed = level != "unfit" if operator in (None, "none") \
                else level != threshold
        elif operator == "eq":
            passed = level == threshold
        else:
            return "UNKNOWN", "NON_NUMERIC_OPERATOR"
        return ("PASS" if passed else "FAIL"), f"WATER_REFLECTION_STATE({level})"
    if metric == "river_flow_state":
        # CL-DATA-77: the derived trailing-72h-precipitation level (waterfall
        # template T1; see river_flow_levels). operator "none" (threshold
        # null): mid/high satisfy the shootable window, "low" (dry 72h)
        # vetoes; very high is a caution note, not an exclusion. Malformed
        # operator or an unavailable derived cell degrades to UNKNOWN —
        # never a fabricated flow verdict.
        cell = values.get("river_flow_state") if isinstance(values, dict) else None
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return "UNKNOWN", "RIVER_FLOW_STATE_DERIVATION_UNAVAILABLE"
        level = cell.get("value")
        if level not in RIVER_FLOW_LEVELS:
            return "UNKNOWN", "RIVER_FLOW_STATE_INVALID_LEVEL"
        if operator not in ("none", None):
            return "UNKNOWN", "UNSUPPORTED_RIVER_FLOW_OPERATOR"
        passed = level != "low"
        return ("PASS" if passed else "FAIL"), f"RIVER_FLOW_STATE({level})"
    if metric == "spring_tide_state":
        # CL-DATA-77: spring-tide band proxy (jp-030-P01 Naruto whirlpools).
        # Spring tides follow syzygy (new/full moon); the band spans ~±2.7
        # days around syzygy, proxied by the moon illumination fraction
        # (<=8% or >=92%). Pure astro input — no new provider, no fabricated
        # tide curve; the official tide-table best hours stay a documented
        # check-yourself semantic (claim jp-030-P01-claim-02). An unknown
        # illumination propagates UNKNOWN (fail-closed).
        illum = (astro_row.get("moon_illumination_fraction")
                 if isinstance(astro_row, dict) else None)
        if not isinstance(illum, (int, float)) or isinstance(illum, bool):
            return "UNKNOWN", "MOON_ILLUMINATION_UNAVAILABLE"
        if operator not in ("none", None):
            return "UNKNOWN", "UNSUPPORTED_SPRING_TIDE_OPERATOR"
        in_band = (float(illum) <= SPRING_TIDE_ILLUM_MAX
                   or float(illum) >= SPRING_TIDE_ILLUM_MIN)
        detail = (f"SPRING_TIDE(illum={round(float(illum), 3)}, band "
                  f"<= {SPRING_TIDE_ILLUM_MAX} or >= {SPRING_TIDE_ILLUM_MIN})")
        return ("PASS" if in_band else "FAIL"), detail
    if metric == "fog_state":
        # CL-PHYS-12: the misty-forest decisive condition. Judged PER CONTRACT:
        # two contracts at the same place may carry different saturation params
        # (tw-091-P03 vs P04), so the verdict cannot read the shared per-place
        # cell alone. Params come from the condition (`params`, falling back to
        # `binding`), defaulting to 2.5 km / 95 % / 1.0 °C.
        params = {}
        for key in ("params", "binding"):
            if isinstance(condition.get(key), dict):
                params = condition[key]
                break
        cell = _fog_state_cell(values,
                               params.get("max_vis_km", FOG_CANDIDATE_MAX_KM),
                               params.get("min_rh_pct", FOG_FORMING_RH_PCT),
                               params.get("max_dew_spread_c", FOG_FORMING_DEW_SPREAD_C))
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return "UNKNOWN", "FOG_STATE_DERIVATION_UNAVAILABLE"
        level = cell.get("value")
        if level not in FOG_LEVELS:
            return "UNKNOWN", "FOG_STATE_INVALID_LEVEL"
        if operator not in ("none", None):
            return "UNKNOWN", "UNSUPPORTED_FOG_STATE_OPERATOR"
        passed = level in ("fog", "forming")
        return ("PASS" if passed else "FAIL"), f"FOG_STATE({level})"

    if metric == "snow_cover_state":
        # CL-DATA-74: the snow_scene family evaluates the DERIVED ground-state
        # enum the batch runner computes per hour from the Open-Meteo snow
        # fields (snow_cover_state: snowing / snow_covered / none). The ticket
        # semantics is an OR (snowfall > 0 OR snow_depth > 0) — the derived
        # enum collapses it into one displayable state so a flat-AND contract
        # list never demands both at once. operator "none" (threshold null):
        # only "none" (neither falling nor lying snow) vetoes; snowing and
        # snow_covered both satisfy. Fail-closed: a missing/invalid snow cell
        # propagates UNKNOWN — never a fabricated "no snow".
        cell = values.get("snow_cover_state") if isinstance(values, dict) else None
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return "UNKNOWN", "SNOW_COVER_STATE_DERIVATION_UNAVAILABLE"
        level = cell.get("value")
        if level not in ("snowing", "snow_covered", "none"):
            return "UNKNOWN", "SNOW_COVER_STATE_INVALID_LEVEL"
        if operator in ("none", None):
            passed = level != "none"
        elif operator == "neq":
            passed = level != threshold
        elif operator == "eq":
            passed = level == threshold
        else:
            return "UNKNOWN", "NON_NUMERIC_OPERATOR"
        return ("PASS" if passed else "FAIL"), f"SNOW_COVER_STATE({level})"
    if metric == "venue_open_window":
        return venue_open_verdict(condition, local_start_min)
    if metric in ("cloud_base_height", "lcl_height_m_agl"):
        # CL-DATA-71 + CL-PHYS-02 §1 (datum fix): viewpoint-relative
        # cloud-base window for the cloud-sea/雲瀑/霧海/琉璃光 families.
        # The observation is the pipeline's LCL proxy cell
        # (lcl_height_m_agl — metres ABOVE THE GRID CELL'S GROUND, never
        # ASL). Both the observed base and the threshold are therefore
        # judged on the ASL datum: the observed base is
        # grid_elevation + lcl_height_m_agl, and an absolute threshold
        # (the CL-DATA-12 DEM−200 rule, lt viewpoint elevation − 200) is
        # already ASL. A catalog band (between, e.g. 琉璃光 50–120 m) is
        # recorded as cloud-base HEIGHT RELATIVE TO THE VIEWPOINT, so the
        # ASL base is converted back to a viewpoint-relative height for
        # that operator only. Never compare AGL to ASL. See
        # cloud_base_verdict() for the single implementation.
        return cloud_base_verdict(condition, values)
    if metric == "light_direction":
        # CL-DATA-13: month-calibrated light-direction arc. The contract
        # declares `sectors` — 12 monthly {arc_center_deg, arc_half_width_deg}
        # entries — because the solar azimuth at the relevant light event
        # swings ~51 deg across the year (CL-PHOTO-02 evidence: Tamsui winter
        # ~244 vs summer ~296); a single fixed arc aims at the wrong
        # direction for half of the year. The evaluator selects the current
        # month's sector and checks the sun azimuth against it. The view
        # azimuth (resolved from the opportunity's observation_relations by
        # the batch runner) is the precondition: an unknown view direction
        # means the sector claim itself is unverified, so the verdict
        # propagates UNKNOWN (never a fabricated direction).
        view_az = condition.get("view_azimuth_deg")
        if view_az is None:
            return "UNKNOWN", "VIEW_AZIMUTH_UNKNOWN"
        sectors = condition.get("sectors")
        if (not isinstance(sectors, list) or len(sectors) != 12
                or month is None or not isinstance(month, int) or not 1 <= month <= 12):
            return "UNKNOWN", "SECTORS_UNAVAILABLE"
        sector = sectors[month - 1]
        az = astro_row.get("sun_azimuth_deg")
        if not isinstance(az, (int, float)):
            return "UNKNOWN", "ASTRO_UNAVAILABLE_AT_INSTANT"
        diff = abs(float(az) - float(sector["arc_center_deg"])) % 360.0
        diff = min(diff, 360.0 - diff)
        detail = (f"LIGHT_DIRECTION_ARC({month}: {sector['arc_center_deg']}±"
                  f"{sector['arc_half_width_deg']}deg, diff={round(diff, 1)})")
        return ("PASS" if diff <= float(sector["arc_half_width_deg"])
                else "FAIL"), detail
    if metric == "moon_illumination_fraction":
        # CL-DATA-72 batch A / CL-COND-A3: a moon BELOW the horizon cannot
        # illuminate the sky — the phase fraction of an unseen moon (jp-021-P02
        # 2026-11-19 02:00-05:00: moon -18 to -50 deg, proxy 0, yet vetoed by
        # 0.52-0.81 illumination) must never gate the hour. The gate stays
        # active only while the moon is up; below the horizon it passes
        # outright. An unknown moon altitude falls through to the generic gate
        # (value None -> UNKNOWN), never a fabricated PASS.
        alt = astro_row.get("moon_altitude") if isinstance(astro_row, dict) else None
        if isinstance(alt, (int, float)) and not isinstance(alt, bool) and alt < 0:
            return "PASS", "MOON_BELOW_HORIZON_PASS"
    if metric == "moon_target_separation_deg":
        # CL-DATA-78 Phase 1 (spec-quality-engine.md §2): the spec's 月亮-目標夾
        # angle is the moon vs the SUBJECT'S VIEWING DIRECTION. When the batch
        # runner resolved a view azimuth from the opportunity's observation
        # relations (bound below alongside light_direction), the separation is
        # the cyclic azimuth-plane difference between the moon azimuth and the
        # view azimuth — fail-closed: an unknown moon azimuth propagates
        # UNKNOWN (never a fabricated angle); below-horizon moons pass via
        # the same MOON_BELOW_HORIZON semantics as the illumination gate (the
        # alternation anchor stands the whole moon set down anyway).
        # Contracts WITHOUT a resolvable view azimuth keep the legacy
        # galactic-core-target separation value below (unchanged behaviour —
        # zero verdict drift for the 34 serving contracts; the target stays
        # the galactic core per the metric-vocabulary note).
        view_az = condition.get("view_azimuth_deg")
        if isinstance(view_az, (int, float)) and not isinstance(view_az, bool):
            alt = astro_row.get("moon_altitude") if isinstance(astro_row, dict) else None
            if isinstance(alt, (int, float)) and not isinstance(alt, bool) and alt < 0:
                return "PASS", "MOON_BELOW_HORIZON_PASS"
            moon_az = astro_row.get("moon_azimuth_deg") if isinstance(astro_row, dict) else None
            if not isinstance(moon_az, (int, float)) or isinstance(moon_az, bool):
                return "UNKNOWN", "MOON_AZIMUTH_UNKNOWN"
            diff = abs(float(moon_az) - float(view_az)) % 360.0
            diff = min(diff, 360.0 - diff)
            try:
                passed = compare(diff, operator, threshold)
            except Exception:
                return "UNKNOWN", "INVALID_THRESHOLD"
            detail = (f"MOON_TARGET_SEPARATION(view_az={round(float(view_az), 1)}, "
                      f"moon_az={round(float(moon_az), 1)}, sep={round(diff, 1)})")
            return ("PASS" if passed else "FAIL"), detail
        # CL-DATA-72 batch A / C3 (fail-closed sentinel): astro_hourly reports
        # 999 when the moon is below the horizon. It must never be compared as
        # a real 999-degree separation (the old permanent-PASS); when this
        # branch is reached the condition is actually being judged, so the
        # sentinel degrades to NOT_EVALUABLE. (With the M2/M3/M5 alternation
        # below, a met moon_altitude anchor stands this condition down to PASS
        # BEFORE judging — see moon_alternation_states.)
        value = astro_row.get(metric) if isinstance(astro_row, dict) else None
        if value is not None and not isinstance(value, bool) \
                and float(value) >= 900.0:
            return "UNKNOWN", "MOON_BELOW_HORIZON_SENTINEL_NOT_EVALUABLE"
    if metric in ASTRO_METRICS:
        # CL-DATA-24: an optional per-condition `phase` constraint ("dawn" or
        # "dusk") keeps a symmetric window metric (blue/golden hour) on the
        # side of the day the subject name names. Mismatch = FAIL for the
        # hour; the window itself can stay true, the phase is what gates.
        required_phase = condition.get("phase")
        if required_phase:
            astro_phase = astro_row.get("phase")
            if astro_phase is None:
                # honesty contract: no events (polar day/night) means the
                # phase cannot be verified — propagate UNKNOWN, never a
                # fabricated FAIL either way.
                return "UNKNOWN", "ASTRO_PHASE_UNAVAILABLE"
            if astro_phase != required_phase:
                return "FAIL", "ASTRO_PHASE_MISMATCH"
        value = astro_row.get(metric)
        if value is None:
            return "UNKNOWN", "ASTRO_UNAVAILABLE_AT_INSTANT"
        if operator == "none":
            # window-membership metric: astro_row carries the boolean directly
            return ("PASS" if value else "FAIL"), "ASTRO_WINDOW_MEMBERSHIP"
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "UNKNOWN", "ASTRO_NON_NUMERIC"
        try:
            passed = compare(float(value), operator, threshold)
        except Exception:
            return "UNKNOWN", "INVALID_THRESHOLD"
        return ("PASS" if passed else "FAIL"), "ASTRO_THRESHOLD"
    field = METRIC_FIELDS.get(metric)
    if field is None:
        return "UNKNOWN", "METRIC_NOT_MAPPED"
    cell = values.get(field)
    if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
        return "UNKNOWN", "CELL_NOT_AVAILABLE"
    value = cell.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "UNKNOWN", "CELL_VALUE_INVALID"
    if operator in ("is_true", "is_false", "none"):
        return "UNKNOWN", "NON_NUMERIC_OPERATOR"
    try:
        passed = compare(float(value), operator, threshold)
    except Exception:
        return "UNKNOWN", "INVALID_THRESHOLD"
    return ("PASS" if passed else "FAIL"), "FORECAST_THRESHOLD"


BOOLEAN_VALUE_SATISFIED = "satisfied"
BOOLEAN_VALUE_UNSATISFIED = "unsatisfied"


def boolean_value_label(value):
    """Map a raw boolean observation to the stable display enum (CL-UI-06).

    Contract (owner-ratified 2026-11): condition.value must never be a raw
    JSON boolean. Boolean window-membership metrics (sunset_window,
    sunrise_time_window, golden_hour_window, blue_hour_window,
    astronomical_darkness, ...) are published as the enum strings
    'satisfied' / 'unsatisfied'; the UI maps these to localized labels.
    Non-boolean values pass through unchanged.
    """
    if isinstance(value, bool):
        return BOOLEAN_VALUE_SATISFIED if value else BOOLEAN_VALUE_UNSATISFIED
    return value


def condition_value(condition, values, astro_row, local_date=None,
                    local_start_min=None):
    """Observation used for the verdict, for live display (not a score).

    Boolean observations are published as 'satisfied'/'unsatisfied' (never a
    raw true/false) so no UI surface can leak an untranslated boolean.
    """
    metric = condition.get("metric")
    operator = condition.get("operator") or "none"
    if metric in NO_SOURCE_METRICS:
        return None
    if metric in DECLARED_PASS_METRICS:
        return "declared"
    if metric == "river_flow_state":
        # CL-DATA-77: display the derived level the verdict judged on; a
        # legacy boolean cell (pre-derivation shape) still maps to the
        # satisfied/unsatisfied enum like any other boolean observation.
        cell = values.get("river_flow_state")
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return None
        value = cell.get("value")
        if isinstance(value, bool):
            return boolean_value_label(value)
        return value
    if metric == "spring_tide_state":
        # CL-DATA-77: display the boolean the verdict judged on (the UI maps
        # it to the satisfied/unsatisfied enum, never a raw boolean).
        illum = (astro_row.get("moon_illumination_fraction")
                 if isinstance(astro_row, dict) else None)
        if not isinstance(illum, (int, float)) or isinstance(illum, bool):
            return None
        return (float(illum) <= SPRING_TIDE_ILLUM_MAX
                or float(illum) >= SPRING_TIDE_ILLUM_MIN)
    if metric == "seasonal_state":
        # CL-COND-A8: display the resolved window value (window_open /
        # rationale documents this display value.
        verdict, _detail = seasonal_window_verdict(
            condition.get("seasonal_entries") or [], local_date)
        return {"PASS": "window_open", "FAIL": "window_closed"}.get(verdict)
    if metric == "cloud_base_height":
        # CL-DATA-71 + CL-PHYS-02 §1: display the ASL cloud base the window
        # was judged on (grid elevation + LCL), never the raw AGL proxy.
        value, _reason = lcl_asl_m(values)
        return None if value is None else round(float(value), 1)
    if metric == "lcl_height_m_agl":
        # CL-PHYS-02 §1: the cloud_sea family's cloud-base observation is
        # published on the same ASL datum as the verdict.
        value, _reason = lcl_asl_m(values)
        return None if value is None else round(float(value), 1)
    if metric in PHYS_GATE_METRICS:
        # CL-PHYS-02/03 gates: display the derived level the verdict judged on.
        cell = phys_gate_state(condition, values, local_date=local_date,
                               local_start_min=local_start_min)
        return cell.get("value") if cell.get("state") == "AVAILABLE" else None
    if metric == "snow_cover_state":
        # CL-DATA-74: display the derived ground-state the verdict judged on.
        cell = values.get("snow_cover_state")
        if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
            return None
        return cell.get("value")
    if metric == "light_direction":
        # display the observation the arc was judged on
        return astro_row.get("sun_azimuth_deg")
    if metric in ASTRO_METRICS:
        return boolean_value_label(astro_row.get(metric))
    cell = values.get(metric)
    if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
        return None
    return boolean_value_label(cell.get("value"))


def hour_status(roles, verdicts, marginal=None):
    """Aggregate one hour into its status, honouring role semantics:
    REQUIRED FAIL or BLOCKER PASS -> UNFAVORABLE; REQUIRED/BLOCKER UNKNOWN ->
    NOT_EVALUABLE; QUALITY never gates (advisory only).

    `marginal` (CL-PHYS-05) is the set of REQUIRED condition ids whose FAIL
    lands inside the condition's declared marginal band. Those hours are a
    near miss, not a miss: they stay GUIDANCE_SATISFIED (○ 可拍) and the
    caller caps their QUALITY tier below recommend. Omitting the argument keeps
    the pre-CL-PHYS-05 behaviour exactly.
    """
    marginal = marginal or ()
    fails = [cid for cid, v in verdicts.items()
             if v == "FAIL" and roles.get(cid) == "REQUIRED"
             and cid not in marginal]
    blockers = [cid for cid, v in verdicts.items()
                if v == "PASS" and roles.get(cid) == "BLOCKER"]
    unknowns = [cid for cid, v in verdicts.items()
                if v == "UNKNOWN" and roles.get(cid) in ("REQUIRED", "BLOCKER")]
    if fails or blockers:
        return "UNFAVORABLE", fails, unknowns
    if unknowns:
        return "NOT_EVALUABLE", fails, unknowns
    return "GUIDANCE_SATISFIED", fails, unknowns


# CL-DATA-72 batch A / CL-COND-A4 (audit A3+A4): the night-sky moon condition
# set is an ALTERNATION, not a flat AND — templates/night_sky.json marks M3
# (moon_target_separation_deg >= 40) and M5 (moon_illuminance_proxy <= 0.15)
# with activate_when {template_ref: M2, mode: when_not_met}: M2 (moon_altitude
# < 0, the moon below the horizon) is the preferred state, and when it is NOT
# met (moon up) the pair (M3, M5) takes over. Flat ANDing them (the old
# behaviour) vetoed moon-up/far-from-core hours (audit A4: moon 5 deg,
# separation 86.7 deg, M3 PASS not credited) and, via B2, moon-below-horizon
# hours (audit A3). The evaluator now applies the alternation:
#   anchor (moon_altitude < 0) PASS  -> moon down: the moon-constraint set is
#                                       satisfied; M3/M5 stand down (PASS).
#   anchor FAIL                      -> moon up: M3/M5 keep their own verdicts
#                                       (M2's FAIL no longer gates — it was
#                                       only the selector).
#   anchor UNKNOWN                   -> propagate UNKNOWN (honest).
# Applies to night_sky contracts and to the blue_tears copies of the same
# moon set (template-less genre); a contract without a moon_altitude anchor is
# evaluated flat, exactly as before.
MOON_ALTERNATION_DEPENDENTS = ("moon_target_separation_deg",
                               "moon_illuminance_proxy")


def moon_alternation(conditions):
    """Return (anchor_condition_id, [dependent_condition_id, ...]) or None.

    The anchor is the contract's moon_altitude condition with operator lt and
    threshold <= 0 (the M2 semantics); dependents are the M3/M5 metrics that
    templates declare activate_when M2 when_not_met.
    """
    anchor = next((c for c in conditions
                   if c.get("metric") == "moon_altitude"
                   and c.get("operator") == "lt"
                   and isinstance(c.get("threshold"), (int, float))
                   and not isinstance(c.get("threshold"), bool)
                   and c["threshold"] <= 0), None)
    if anchor is None:
        return None
    deps = [c["id"] for c in conditions
            if c.get("metric") in MOON_ALTERNATION_DEPENDENTS]
    return (anchor["id"], deps)


def apply_moon_alternation(states, alternation):
    """Rewrite the alternation verdicts (in place) for one hour.

    anchor PASS (moon below horizon): the moon-constraint set is satisfied —
    dependents stand down to PASS (moon 999 separation sentinel is never
    judged on those hours). anchor FAIL (moon up): the anchor was only the
    selector, so its own FAIL is neutralized and the dependents' real verdicts
    (separation / illuminance proxy) gate instead. anchor UNKNOWN propagates.
    """
    if not alternation:
        return
    anchor_id, deps = alternation
    anchor_state = states.get(anchor_id)
    if anchor_state == "PASS":
        for dep in deps:
            states[dep] = "PASS"
    elif anchor_state == "FAIL":
        states[anchor_id] = "PASS"
        # dependents keep their own evaluated verdicts
    elif anchor_state == "UNKNOWN":
        for dep in deps:
            states[dep] = "UNKNOWN"


# CL-DATA-72 batch A — CL-COND-A7 (owner ruling, batch-A item 4): the
# reflection family's water-surface state is DERIVED per hour from the forecast
# cells the pipeline already fetches — wind speed, precipitation and 2 m air
# temperature — instead of staying a permanent no-source UNKNOWN that blinded
# 47 REQUIRED contracts (whole-genre NOT_EVALUABLE, 5 satisfied days in the
# entire bundle). Levels (owner-decreed three-state scale):
#   mirror    鏡面: wind <= 1.5 m/s, no rain now AND no measurable rain in the
#             past 2-6 h (>= 2 h of history is required to claim it), air temp
#             > 0 °C — the highest-probability specular water.
#   shootable 可拍: wind <= 3 m/s and near-no-rain (< 0.2 mm/h) — ripples OK,
#             reflections still form.
#   unfit     不宜: wind > 3 m/s, or rain >= 0.2 mm/h, or air temp <= 0 °C
#             (icing risk — honestly annotated 可能結冰 in the copy layer).
# Marine wave height ( > 0.3 m -> unfit) has NO connected source in the batch
# adapter; the gap is documented in the metric-vocabulary entry instead of a
# fabricated 0. Tide-decided shoreline subjects (高美濕地 etc.) do NOT use
# this proxy at all — their contracts keep water_surface_state (no-source,
# honest NOT_EVALUABLE, 拍攝指南 需查潮汐表).
REFLECTION_MIRROR_MAX_WIND_MS = 1.5
REFLECTION_SHOOTABLE_MAX_WIND_MS = 3.0
REFLECTION_RAIN_MM = 0.2
REFLECTION_DRY_TRACE_MM = 0.05
REFLECTION_MIN_HISTORY_HOURS = 2
REFLECTION_HISTORY_WINDOW_HOURS = 6


def water_reflection_levels(hours):
    """Per-hour derived water_reflection_state cells, aligned with `hours`.

    Fail-closed: any hour missing a usable wind or precipitation cell gets an
    UNKNOWN cell (the condition then degrades to REFLECTION_STATE_DERIVATION_
    UNAVAILABLE, never a fabricated level). Temperature only decides between
    "unfit by icing" and the wind/rain scale; an unknown temperature simply
    cannot certify mirror (it stays shootable/unfit by wind+rain).
    """
    levels = []
    precip_history = []
    for hour_row in hours:
        values = hour_row.get("values") or {}

        def _cell(name, _values=values):
            cell = _values.get(name)
            if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
                    and isinstance(cell.get("value"), (int, float))
                    and not isinstance(cell.get("value"), bool)):
                return float(cell["value"])
            return None

        wind = _cell("wind_speed_10m")
        precip = _cell("precipitation")
        temp = _cell("temperature_2m")
        if wind is None or precip is None:
            levels.append({"state": "UNKNOWN", "value": None})
            precip_history.append(None)
            continue
        history = [p for p in precip_history[-REFLECTION_HISTORY_WINDOW_HOURS:]
                   if p is not None]
        dry_recent = (len(history) >= REFLECTION_MIN_HISTORY_HOURS
                      and max(history) <= REFLECTION_DRY_TRACE_MM)
        if temp is not None and temp <= 0.0:
            level = "unfit"  # icing risk (可能結冰) — honest annotate in copy
        elif wind > REFLECTION_SHOOTABLE_MAX_WIND_MS or precip >= REFLECTION_RAIN_MM:
            level = "unfit"
        elif (wind <= REFLECTION_MIRROR_MAX_WIND_MS and precip == 0.0
                and dry_recent and temp is not None and temp > 0.0):
            # mirror needs a certified > 0 deg air temperature; an unknown
            # temperature cannot certify it and stays "shootable" at most
            level = "mirror"
        elif wind <= REFLECTION_SHOOTABLE_MAX_WIND_MS and precip < REFLECTION_RAIN_MM:
            level = "shootable"
        else:
            level = "unfit"
        levels.append({"state": "AVAILABLE", "value": level})
        precip_history.append(precip)
    return levels


# CL-DATA-77: river flow state for the waterfall family — the decisive
# condition the waterfall template (data/v2/templates/waterfall.json T1)
# already declares: river_flow_state is DERIVED per hour from the trailing
# 72h accumulated precipitation (provisional mapping <5 mm low, 5-40 mid,
# >40 high, pending real-shoot calibration). The mapping was drafted in the
# template but never wired into the evaluator, which left every
# genre_template=waterfall contract permanently NOT_EVALUABLE
# (METRIC_NOT_MAPPED -> REQUIRED UNKNOWN). Levels follow the template
# rationale: mid/high are the shootable window; very high (>40 mm) is a
# caution note, not an exclusion — only a dry (<5 mm) 72h window vetoes.
RIVER_FLOW_TRAILING_HOURS = 72
RIVER_FLOW_LOW_MM = 5.0
RIVER_FLOW_HIGH_MM = 40.0
RIVER_FLOW_LEVELS = ("low", "mid", "high")


def river_flow_levels(hours, trailing_past_mm):
    """Per-hour derived river_flow_state cells, aligned with `hours`.

    `trailing_past_mm` is the adapter's trailing hourly precipitation series
    (RIVER_FLOW_TRAILING_HOURS values ending at the hour before the horizon
    start) or None when the past-window fetch failed (fail-closed: every hour
    then degrades to UNKNOWN, never a fabricated flow level). The full series
    (past + in-horizon) makes every window EXACT — no extrapolation; a window
    containing a missing cell degrades that hour to UNKNOWN.
    """
    levels = []
    series = list(trailing_past_mm or [])
    if series is None:
        series = []
    for hour_row in hours:
        values = hour_row.get("values") or {}
        cell = values.get("precipitation")
        if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
                and isinstance(cell.get("value"), (int, float))
                and not isinstance(cell.get("value"), bool)
                and cell["value"] >= 0):
            series.append(float(cell["value"]))
        else:
            series.append(None)
        window = series[-RIVER_FLOW_TRAILING_HOURS:]
        if len(window) < RIVER_FLOW_TRAILING_HOURS \
                or any(v is None for v in window):
            levels.append({"state": "UNKNOWN", "value": None})
            continue
        trailing = sum(window)
        if trailing < RIVER_FLOW_LOW_MM:
            level = "low"
        elif trailing <= RIVER_FLOW_HIGH_MM:
            level = "mid"
        else:
            level = "high"
        levels.append({"state": "AVAILABLE", "value": level})
    return levels


# CL-DATA-73: misty-forest fog state. The fog IS the subject, so the decisive
# condition INVERTS the usual visibility logic — owner-approved exception to
# the "no fabricated reverse visibility thresholds" doctrine (fog is the only
# genre where the inverted metric is the photographic subject itself). The
# derivation unifies the owner-specified ANY branches into one per-hour cell:
#   fog        霧正在發生: 0.05 km <= visibility <= 0.5 km (50-500 m)
#   forming    霧形成中:   visibility outside the fog band but RH >= 95%
#                          AND (T - Td) < 1 deg C
#   not_forming 霧未成形:  visibility <= 1 km but neither branch holds
#   no_fog     無霧:      visibility > 1 km — the explicit "no fog" failure
# Visibility drives the verdict when known; a missing visibility cell degrades
# the hour to UNKNOWN (fail-closed), never a fabricated level.
FOG_PRESENT_MIN_KM = 0.05
FOG_PRESENT_MAX_KM = 0.5
FOG_NO_FOG_KM = 1.0
# CL-PHYS-12 (owner ruling 2026-12-03, option C): the saturation candidate band
# is judged up to this visibility. Beyond it the hour is no_fog regardless of
# humidity. Per-contract overrides are deliberately deferred — see fog_states().
FOG_CANDIDATE_MAX_KM = 2.5
FOG_FORMING_RH_PCT = 95.0
FOG_FORMING_DEW_SPREAD_C = 1.0
FOG_LEVELS = ("fog", "forming", "not_forming", "no_fog")


def _fog_state_cell(values, max_vis_km=FOG_CANDIDATE_MAX_KM,
                    min_rh_pct=FOG_FORMING_RH_PCT,
                    max_dew_spread_c=FOG_FORMING_DEW_SPREAD_C):
    """One hour's fog level under EXPLICIT saturation parameters (CL-PHYS-12).

    Same ordering as fog_states(): dense fog, then the candidate band judged on
    saturation, then no_fog beyond `max_vis_km`, else not_forming. fog_states()
    remains the shared per-place cell at the default parameters; this helper is
    what a CONTRACT evaluates so two contracts at one place can differ. A test
    pins that both agree when the parameters are the defaults.
    """
    values = values or {}
    cell = values.get("visibility")
    vis = None
    if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
            and isinstance(cell.get("value"), (int, float))
            and not isinstance(cell.get("value"), bool)
            and cell["value"] >= 0):
        vis = float(cell["value"])
    if vis is None:
        return {"state": "UNKNOWN", "value": None}
    if FOG_PRESENT_MIN_KM <= vis <= FOG_PRESENT_MAX_KM:
        return {"state": "AVAILABLE", "value": "fog"}
    rh = _cell_value(values, "relative_humidity_2m")
    temp = _cell_value(values, "temperature_2m")
    dew = _cell_value(values, "dew_point_2m")
    saturated = (rh is not None and rh >= min_rh_pct
                 and temp is not None and dew is not None
                 and (temp - dew) < max_dew_spread_c)
    if vis <= max_vis_km and saturated:
        level = "forming"
    elif vis > max_vis_km:
        level = "no_fog"
    else:
        level = "not_forming"
    return {"state": "AVAILABLE", "value": level}


def fog_states(hours):
    """Per-hour derived fog_state cells, aligned with `hours`.

    Fail-closed: a missing/unusable visibility cell yields an UNKNOWN cell
    (the condition then reads FOG_STATE_DERIVATION_UNAVAILABLE). RH/temperature
    spread are only consulted inside the forming branch; unknown supporting
    cells there simply leave the hour not_forming-or-no_fog by visibility —
    they never fabricate a forming verdict.
    """
    states_out = []
    for hour_row in hours:
        values = hour_row.get("values") or {}
        cell = values.get("visibility")
        vis = None
        if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
                and isinstance(cell.get("value"), (int, float))
                and not isinstance(cell.get("value"), bool)
                and cell["value"] >= 0):
            vis = float(cell["value"])
        if vis is None:
            states_out.append({"state": "UNKNOWN", "value": None})
            continue
        # CL-PHYS-12 (owner ruling 2026-12-03, option C): judge dense fog FIRST,
        # then the saturation candidate band, and only then no_fog. The old
        # order tested `vis > FOG_NO_FOG_KM -> no_fog` before saturation, so a
        # 0.6–2.5 km humid hour could never become `forming` — an ordering bug,
        # not a threshold question. Per-contract params are deliberately NOT
        # read here yet: one shared fog_state cell per place/hour cannot serve
        # two contracts at the same place carrying different params.
        if FOG_PRESENT_MIN_KM <= vis <= FOG_PRESENT_MAX_KM:
            level = "fog"
        else:
            rh = _cell_value(values, "relative_humidity_2m")
            temp = _cell_value(values, "temperature_2m")
            dew = _cell_value(values, "dew_point_2m")
            saturated = (rh is not None and rh >= FOG_FORMING_RH_PCT
                         and temp is not None and dew is not None
                         and (temp - dew) < FOG_FORMING_DEW_SPREAD_C)
            if vis <= FOG_CANDIDATE_MAX_KM and saturated:
                level = "forming"
            elif vis > FOG_CANDIDATE_MAX_KM:
                level = "no_fog"
            else:
                level = "not_forming"
        states_out.append({"state": "AVAILABLE", "value": level})
    return states_out


# CL-DATA-73-v2: fog_state_v2 — improved fog判定 with type-specific logic
# Feature flags (owner-controlled):
# - FOG_STATE_V2_ENABLED: False = keep using legacy fog_states(), True = evaluate fog_state_v2 metric
# - FOG_DENSITY_DIAGNOSTIC_ONLY: True = log fog_density_optimal but don't affect recommendations
FOG_STATE_V2_ENABLED = False
FOG_DENSITY_DIAGNOSTIC_ONLY = True

# White-wall threshold (hard brake, in km)
FOG_WHITE_WALL_KM = 0.05  # 50m

# Explicit no-fog threshold (CL-DATA-73-v2: vis > 10km with no conflicts)
FOG_NO_FOG_THRESHOLD_KM = 10.0

# Data conflict detection range (up to 40km for abnormal value check)
FOG_CONFLICT_CHECK_MAX_KM = 40.0

# Fog type routing table (opportunity_id -> fog_type)
FOG_TYPE_ROUTING = {
    # Orographic (mountain forest fog) — 13 points
    'tw-024-P07': 'orographic',  # 阿里山祝山
    'tw-032-P04': 'orographic',  # 見晴懷古
    'tw-053-P03': 'orographic',  # 杉林溪
    'tw-089-P02': 'orographic',  # 觀霧榛山
    'tw-091-P03': 'orographic',  # 司馬庫斯
    'tw-104-P02': 'orographic',  # 忘憂森林
    'tw-120-P03': 'orographic',  # 武陵農場
    'tw-140-P04': 'orographic',  # 太平山
    'tw-144-P01': 'orographic',  # 東眼山
    'tw-146-P01': 'orographic',  # 藤枝
    'tw-177-P02': 'orographic',  # 特富野
    'tw-151-P03': 'orographic',  # 內洞（山谷）
    'us-020-P02': 'orographic',  # Lady Bird Johnson（海岸山林，SRTM 439m）
    
    # Radiation fog (lakeside) — 1 point
    'tw-082-P09': 'radiation',   # 鯉魚潭
    
    # Coastal fog (river mouth advection) — 1 point
    'tw-086-P01': 'coastal',     # 淡江大橋
    
    # Hybrid (orographic OR radiation) — 2 points
    'tw-088-P03': 'hybrid',      # 翠峰湖
    'tw-173-P03': 'hybrid',      # 明池
}


def _precheck_visibility_v2(vis, rh, cloud_low, temp, dewpoint):
    """Precheck visibility for white-wall and data conflicts (corrected order).
    
    Order (CL-DATA-73-v2 fix):
    1. Abnormal value check (< 0 or > 40000)
    2. White-wall hard brake (正常範圍內 < 50m)
    3. Data conflict detection (vis 1000-40000 but saturated RH/cloud)
    4. Explicitly no fog (vis > 40000 with no conflicts)
    5. Normal range (50-40000, no conflicts)
    
    Returns: (status, reason, diagnostic)
        status: 'ok' | 'fail_white_wall' | 'fail_no_fog' | 'pending' | 'unknown'
    """
    diagnostic = {'vis': vis, 'rh': rh, 'cloud_low': cloud_low}
    
    # 1. Abnormal value check
    if vis is None:
        return ('unknown', 'visibility_missing', diagnostic)
    
    # Treat vis == 0 as missing (possible data gap)
    if vis == 0:
        return ('unknown', 'visibility_zero_as_missing', diagnostic)
    
    if vis < 0 or vis > FOG_CONFLICT_CHECK_MAX_KM:
        return ('pending', f'visibility_abnormal_{vis}km', diagnostic)
    
    # 2. White-wall hard brake (within normal range but < 50m)
    if vis < FOG_WHITE_WALL_KM:
        return ('fail_white_wall', f'vis_{vis}km_below_50m', diagnostic)
    
    # 3. Data conflict detection (vis 1000-40000 but saturated)
    conflicts = []
    
    # High vis vs saturated RH
    if 1.0 < vis <= FOG_CONFLICT_CHECK_MAX_KM and rh is not None and rh >= 95:
        if temp is not None and dewpoint is not None and (temp - dewpoint) < 1.0:
            conflicts.append('vis-rh_conflict')
    
    # High vis vs high cloud cover
    if 2.0 < vis <= FOG_CONFLICT_CHECK_MAX_KM and cloud_low is not None and cloud_low >= 80:
        conflicts.append('vis-cloud_conflict')
    
    if conflicts:
        diagnostic['conflicts'] = conflicts
        return ('pending', '_'.join(conflicts), diagnostic)
    
    # 4. Explicitly no fog (vis > 10km with no conflicts)
    if vis > FOG_NO_FOG_THRESHOLD_KM:
        return ('fail_no_fog', f'vis_{vis}km_no_fog', diagnostic)
    
    # 5. Normal range (0.05-10km, no conflicts)
    return ('ok', None, diagnostic)


def _check_orographic_fog_v2(altitude_m, values):
    """Check orographic (mountain forest) fog conditions.
    
    Core logic (CL-DATA-73-v2):
    - Path A (has altitude): RH_at_altitude >= 90% OR cloud_cover_low >= 60%
    - Path B (no altitude): RH_2m >= 95% AND (T-Td) < 1°C  (strict degradation)
    
    Args:
        altitude_m: viewpoint elevation (can be None for us-020-P02)
        values: hour_row['values'] dict
    
    Returns: dict with keys: pass, fog_type, reason, diagnostic
    """
    diagnostic = {
        'altitude_m': altitude_m,
        'rh_at_altitude': None,
        'cloud_cover_low': _cell_value(values, 'cloud_cover_low'),
        'rh_2m': _cell_value(values, 'relative_humidity_2m'),
        'temp_dewpoint_diff': None
    }
    
    reasons = []
    
    # Path A: has altitude → interpolate RH at viewpoint
    if altitude_m is not None:
        # TODO: implement RH interpolation using geopotential_height levels
        # For now, use a placeholder (will be implemented when dry-run reveals format)
        rh_at_altitude = None  # interpolate_rh_at_altitude(altitude_m, values)
        
        # Fallback: if interpolation fails, use ground RH as approximation
        if rh_at_altitude is None:
            rh_at_altitude = _cell_value(values, 'relative_humidity_2m')
        
        diagnostic['rh_at_altitude'] = rh_at_altitude
        
        # Condition 1: high RH at viewpoint
        if rh_at_altitude is not None and rh_at_altitude >= 90:
            reasons.append(f'RH@{altitude_m}m={rh_at_altitude:.1f}%>=90%')
        
        # Condition 2: in low cloud
        cloud_low = diagnostic['cloud_cover_low']
        if cloud_low is not None and cloud_low >= 60:
            reasons.append(f'cloud_low={cloud_low}%>=60%')
            # Mark for diagnostic review (CL-DATA-73-v2 requirement)
            if _cell_value(values, 'visibility') is not None and _cell_value(values, 'visibility') > 1000:
                diagnostic['cloud_only_pass'] = True
    
    # Path B: no altitude → strict ground saturation
    else:
        temp = _cell_value(values, 'temperature_2m')
        dewpoint = _cell_value(values, 'dew_point_2m')
        rh_2m = diagnostic['rh_2m']
        
        if temp is not None and dewpoint is not None:
            temp_dewpoint_diff = temp - dewpoint
            diagnostic['temp_dewpoint_diff'] = temp_dewpoint_diff
            
            # Condition: RH >= 95% AND T-Td < 1°C (strict)
            if rh_2m is not None and rh_2m >= 95 and temp_dewpoint_diff < 1.0:
                reasons.append(f'降級:RH_2m={rh_2m:.1f}%>=95%,T-Td={temp_dewpoint_diff:.2f}<1')
        
        # Or: in low cloud
        cloud_low = diagnostic['cloud_cover_low']
        if cloud_low is not None and cloud_low >= 60:
            reasons.append(f'降級:cloud_low={cloud_low}%>=60%')
            if _cell_value(values, 'visibility') is not None and _cell_value(values, 'visibility') > 1000:
                diagnostic['cloud_only_pass'] = True
    
    return {
        'pass': len(reasons) > 0,
        'fog_type': 'orographic',
        'reason': ';'.join(reasons) if reasons else 'orographic_not_met',
        'diagnostic': diagnostic
    }


def _check_radiation_fog_v2(values, prev_day_data, nearby_water_body=True):
    """Check radiation fog conditions (lakeside/valley, N/5 scoring aligned with v5.3).
    
    CL-DATA-73-v2 fixes:
    - Item 3: 清晨 T-Td <= 2°C (not wind)
    - Item 4: wind_speed_10m <= 2.0 m/s (not RH, avoid duplicate)
    - Item 5: prev 48h precip OR water body (not is_morning)
    
    Args:
        values: hour_row['values'] dict
        prev_day_data: dict with 'temp_range', 'cloud_night_avg', 'precip_48h'
        nearby_water_body: bool, from opportunity config or tags
    
    Returns: dict with keys: pass, fog_type, reason, diagnostic
    """
    score = 0
    details = []
    diagnostic = {}
    
    # 1. Previous day temp range >= 10°C
    temp_range = prev_day_data.get('temp_range', 0)
    diagnostic['prev_day_temp_range'] = temp_range
    
    if temp_range >= 10.0:
        score += 1
        details.append(f'temp_range={temp_range:.1f}>=10(+1)')
    else:
        details.append(f'temp_range={temp_range:.1f}<10(0)')
    
    # 2. Night cloud cover <= 30%
    cloud_night = prev_day_data.get('cloud_night_avg', 100)
    diagnostic['cloud_night_avg'] = cloud_night
    
    if cloud_night <= 30.0:
        score += 1
        details.append(f'cloud_night={cloud_night}%<=30(+1)')
    else:
        details.append(f'cloud_night={cloud_night}%>30(0)')
    
    # 3. Morning T-Td <= 2°C (saturation)
    temp = _cell_value(values, 'temperature_2m')
    dewpoint = _cell_value(values, 'dew_point_2m')
    
    if temp is not None and dewpoint is not None:
        temp_dewpoint_diff = temp - dewpoint
        diagnostic['temp_dewpoint_diff'] = temp_dewpoint_diff
        
        if temp_dewpoint_diff <= 2.0:
            score += 1
            details.append(f'T-Td={temp_dewpoint_diff:.2f}<=2(+1)')
        else:
            details.append(f'T-Td={temp_dewpoint_diff:.2f}>2(0)')
    else:
        details.append('T-Td_missing(0)')
        diagnostic['temp_dewpoint_diff'] = None
    
    # 4. Light wind <= 2.0 m/s (CL-DATA-73-v2 fix: not RH)
    wind = _cell_value(values, 'wind_speed_10m')
    diagnostic['wind_speed_10m'] = wind
    
    if wind is not None and wind <= 2.0:
        score += 1
        details.append(f'wind={wind:.1f}<=2.0(+1)')
    else:
        details.append(f'wind={wind}(0)' if wind is not None else 'wind_missing(0)')
    
    # 5. Prev 48h precip OR water body
    precip_48h = prev_day_data.get('precip_48h', 0)
    diagnostic['precip_48h'] = precip_48h
    diagnostic['nearby_water_body'] = nearby_water_body
    
    if precip_48h > 0 or nearby_water_body:
        score += 1
        if nearby_water_body:
            details.append('water_body(+1)')
        else:
            details.append(f'precip_48h={precip_48h:.1f}mm(+1)')
    else:
        details.append('no_precip_no_water(0)')
    
    return {
        'pass': score >= 4,
        'fog_type': 'radiation',
        'reason': f'radiation_score={score}/5(need>=4):' + ';'.join(details),
        'diagnostic': {
            'score': score,
            'breakdown': details,
            **diagnostic
        }
    }


def _check_coastal_fog_v2(values, vis):
    """Check coastal (river mouth advection) fog conditions.
    
    CL-DATA-73-v2 fixes:
    - Remove wind speed lower bound 0.5 (calm is best)
    - Logic: (0.05 <= vis <= 0.6 km) OR (RH_2m >= 95 AND T-Td < 1.0)
           Must have real fog evidence, not just fall through REQUIRED wind check
    
    Args:
        values: hour_row['values'] dict
        vis: visibility in km
    
    Returns: dict with keys: pass, fog_type, reason, diagnostic
    """
    rh = _cell_value(values, 'relative_humidity_2m')
    wind = _cell_value(values, 'wind_speed_10m')
    temp = _cell_value(values, 'temperature_2m')
    dewpoint = _cell_value(values, 'dew_point_2m')
    
    diagnostic = {
        'rh_2m': rh,
        'wind_speed_10m': wind,
        'visibility': vis,
        'temp_dewpoint_diff': None
    }
    
    reasons = []
    
    # Path A: Visibility evidence (50-600m = 0.05-0.6 km)
    if vis is not None and 0.05 <= vis <= 0.6:
        reasons.append(f'vis={vis:.3f}km(50-600m)')
    
    # Path B: Ground saturation evidence
    if rh is not None and rh >= 95:
        if temp is not None and dewpoint is not None:
            temp_dewpoint_diff = temp - dewpoint
            diagnostic['temp_dewpoint_diff'] = temp_dewpoint_diff
            
            if temp_dewpoint_diff < 1.0:
                reasons.append(f'RH={rh:.1f}%>=95,T-Td={temp_dewpoint_diff:.2f}<1')
    
    # Must have at least one real fog evidence
    return {
        'pass': len(reasons) > 0,
        'fog_type': 'coastal',
        'reason': ';'.join(reasons) if reasons else 'coastal_not_met',
        'diagnostic': diagnostic
    }


def fog_state_v2(opportunity_id, altitude_m, values, prev_day_data=None):
    """Main fog_state_v2 entry — routing + evaluation for 17 misty opportunities.
    
    CL-DATA-73-v2: type-specific logic with corrected precheck order and bug fixes.
    
    Args:
        opportunity_id: str, e.g. 'tw-024-P07'
        altitude_m: float or None, viewpoint elevation
        values: hour_row['values'] dict
        prev_day_data: dict for radiation fog (temp_range, cloud_night_avg, precip_48h)
    
    Returns: dict with keys: pass (bool or None for PENDING), reason, diagnostic
    """
    fog_type = FOG_TYPE_ROUTING.get(opportunity_id, 'orographic')  # default orographic
    vis = _cell_value(values, 'visibility')
    rh = _cell_value(values, 'relative_humidity_2m')
    cloud_low = _cell_value(values, 'cloud_cover_low')
    temp = _cell_value(values, 'temperature_2m')
    dewpoint = _cell_value(values, 'dew_point_2m')
    
    # 1. Precheck
    precheck_status, precheck_reason, precheck_diag = _precheck_visibility_v2(
        vis, rh, cloud_low, temp, dewpoint
    )
    
    if precheck_status != 'ok':
        return {
            'pass': False if 'fail' in precheck_status else None,  # None = PENDING
            'precheck_status': precheck_status,
            'reason': precheck_reason,
            'diagnostic': precheck_diag
        }
    
    # 2. Type-specific evaluation
    if prev_day_data is None:
        prev_day_data = {}  # placeholder for missing data
    
    if fog_type == 'orographic':
        return _check_orographic_fog_v2(altitude_m, values)
    
    elif fog_type == 'radiation':
        # TODO: nearby_water_body should come from opportunity config
        nearby_water = True
        return _check_radiation_fog_v2(values, prev_day_data, nearby_water)
    
    elif fog_type == 'coastal':
        return _check_coastal_fog_v2(values, vis)
    
    elif fog_type == 'hybrid':
        # Hybrid: orographic OR radiation (any pass -> pass)
        result_oro = _check_orographic_fog_v2(altitude_m, values)
        nearby_water = True
        result_rad = _check_radiation_fog_v2(values, prev_day_data, nearby_water)
        
        if result_oro['pass'] or result_rad['pass']:
            return {
                'pass': True,
                'fog_type': 'hybrid',
                'reason': f"hybrid:{'oro ' if result_oro['pass'] else ''}{'rad' if result_rad['pass'] else ''}",
                'diagnostic': {
                    'orographic': result_oro,
                    'radiation': result_rad
                }
            }
        else:
            return {
                'pass': False,
                'fog_type': 'hybrid',
                'reason': 'hybrid_both_not_met',
                'diagnostic': {
                    'orographic': result_oro,
                    'radiation': result_rad
                }
            }
    
    else:
        return {
            'pass': False,
            'reason': f'unknown_fog_type_{fog_type}'
        }




def _cell_value(values, name):
    cell = (values or {}).get(name)
    if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
            and isinstance(cell.get("value"), (int, float))
            and not isinstance(cell.get("value"), bool)):
        return float(cell["value"])
    return None


def _cell_source(values, name):
    """The provenance marker of one cell's model leg (CL-VIS-SRC).

    The adapter stamps the leg on the cell it normalised (`source`), so the
    marker travels with the value through any merge or re-publication and this
    reader never has to assume it. A cell from a producer that declares no leg
    (a legacy shard, an older fixture) yields None — the consumer must then
    print the real number rather than a cap label it cannot prove.
    """
    cell = (values or {}).get(name)
    if isinstance(cell, dict):
        source = cell.get("source")
        if isinstance(source, str) and source:
            return source
    return None


def _cell_raw_value(values, name):
    """The raw AVAILABLE cell value — numbers, but also categorical strings.

    CL-PHYS-06: level metrics (river_flow_state) publish their level as a
    string, so the numeric-only `_cell_value` cannot read them.
    """
    cell = (values or {}).get(name)
    if not isinstance(cell, dict) or cell.get("state") != "AVAILABLE":
        return None
    return cell.get("value")


# ---------------------------------------------------------------------------
# CL-PHYS-02 stage 1 — datum (AGL → ASL), In-Cloud Fog hard block, data
# contradiction downgrade, and the 雲海 criteria transition.
#
# DATUM. The Open-Meteo LCL proxy `lcl_height_m_agl` is 125·(T2m − Td2m)
# metres above the GRID CELL'S GROUND. Every comparison against a viewpoint
# elevation (m ASL) must convert it first: base_asl = grid_elevation_m +
# lcl_height_m_agl. Judging the AGL number directly against an ASL threshold
# read a cloud base that sits OVERHEAD as a cloud sea below the feet —
# 大屯山助航站 (tw-001-P02: grid 1082 m + LCL 25 m = 1107 m ASL, above the
# 1092 m viewpoint) satisfied `lcl_height_m_agl lt 892` and a white-out fog
# wall was recommended. Never compare AGL with ASL.
# ---------------------------------------------------------------------------
CLOUD_BASE_OPERATORS = ("lt", "lte", "gt", "gte", "between")
# In-Cloud Fog Override (§2), all subjects: the viewpoint is inside the cloud
# when the (ASL) cloud base is at or below the viewpoint + 50 m AND the air
# has a deck there (low cloud >= 80% or RH850 >= 95%).
IN_CLOUD_MARGIN_M = 50.0
IN_CLOUD_LOW_CLOUD_PCT = 80.0
IN_CLOUD_RH850_PCT = 95.0
# An in-cloud hour is treated as 濃霧 for every general subject: below the
# lowest published visibility band, i.e. scene readability ~0.
IN_CLOUD_EFFECTIVE_VISIBILITY_KM = 0.2
# CL-PHYS-03 §2 (over-block fix): raw visibility at/above this proves the air
# is clear, so the in-cloud geometry may not close the veto (see
# in_cloud_fog_state). 10 km is the same band the data-contradiction gate uses.
IN_CLOUD_CLEAR_VISIBILITY_KM = 10.0
# Dedicated fog subjects are the ONLY subjects an in-cloud hour serves — the
# fog IS the picture (CL-DATA-73 misty_forest). Every other genre (landscape,
# sunrise, sunset, cloud_sea, night, ...) is blocked.
FOG_SUBJECT_GENRES = frozenset({"misty_forest"})
# Data-contradiction downgrade (§3): 低雲 >= 90% together with a raw
# visibility >= 10 km cannot both describe the same air; the pair is tagged
# and the slot is capped below ✓ 推薦.
CONTRADICTION_LOW_CLOUD_PCT = 90.0
CONTRADICTION_VISIBILITY_KM = 10.0
# 雲海 criteria transition (§4): with the single summit grid point now on the
# ASL datum the cloud-base window can only say "the base is at/above the
# summit" — a deck BELOW the summit implies a supersaturated grid point and
# the LCL proxy refuses that input. The owner ruling of 2026-12-03 (STOP-THE-
# BLEEDING) then rejected BOTH the tautological `grid + LCL >= grid` deck
# test and the fitted deck-top curve that replaced it: the inputs this
# pipeline has cannot establish a deck below the ridge or an inversion above
# it. The cloud-sea deck criterion therefore ABSTAINS with the named reason
# below; the measurable low-cloud / humidity / precipitation / light-window
# conditions stay exactly as they are. The valley dual-grid model that could
# resolve the deck height is CL-DATA-85, still out of scope.
CLOUD_SEA_RH_PRIMARY_PCT = 90.0
CLOUD_SEA_LOW_CLOUD_PCT = 60.0
CLOUD_SEA_DECK_UNVERIFIABLE = "CLOUD_SEA_DECK_UNVERIFIABLE"

IN_CLOUD_FOG_METRIC = "in_cloud_fog"
DATA_CONTRADICTION_METRIC = "data_contradiction"
CLOUD_SEA_INVERSION_METRIC = "cloud_sea_inversion"
PHYS_GATE_METRICS = (IN_CLOUD_FOG_METRIC, DATA_CONTRADICTION_METRIC,
                     CLOUD_SEA_INVERSION_METRIC)


def grid_elevation_m(values):
    """CL-PHYS-02 §1: the grid cell's ground elevation in metres ASL."""
    return _cell_value(values, "grid_elevation_m")


def lcl_asl_m(values):
    """CL-PHYS-02 §1: the LCL cloud base on the ASL datum.

    Returns (value_m_asl, reason). A missing LCL cell or a missing grid
    elevation is never defaulted to zero — the caller propagates UNKNOWN.
    A REFUSED LCL (supersaturated T2m − Td2m, adapter reason_code
    SUPERSATURATED) is reported as LCL_SUPERSATURATED so the in-cloud gate
    can distinguish "no observation" from "the air is at saturation".
    """
    lcl_cell = values.get("lcl_height_m_agl")
    lcl = _cell_value(values, "lcl_height_m_agl")
    if lcl is None:
        reason_code = (lcl_cell.get("reason_code")
                       if isinstance(lcl_cell, dict) else None)
        return None, ("LCL_SUPERSATURATED" if reason_code == "SUPERSATURATED"
                      else "CELL_NOT_AVAILABLE")
    grid = grid_elevation_m(values)
    if grid is None:
        return None, "GRID_ELEVATION_UNKNOWN"
    return grid + lcl, None


def cloud_base_verdict(condition, values, require_viewpoint=True):
    """CL-DATA-71 + CL-PHYS-02 §1: one cloud-base comparison, one datum.

    The observed base is converted AGL → ASL (grid elevation + LCL) before
    it meets any threshold. Absolute operators (lt/lte/gt/gte) carry an ASL
    threshold — the CL-DATA-12 DEM−200 rule (`lt viewpoint − 200`). The
    `between` operator carries a catalog-recorded band (琉璃光 50–120 m) that
    is a height RELATIVE TO THE VIEWPOINT, so the ASL base is expressed
    relative to the viewpoint for that comparison only. Fail-closed: a
    missing viewpoint elevation (when required), cell or grid elevation
    propagates UNKNOWN, never a fabricated verdict.
    """
    elevation = condition.get("viewpoint_elevation_m")
    have_elevation = (isinstance(elevation, (int, float))
                      and not isinstance(elevation, bool))
    if require_viewpoint and not have_elevation:
        return "UNKNOWN", "VIEWPOINT_ELEVATION_UNKNOWN"
    operator = condition.get("operator")
    threshold = condition.get("threshold")
    if operator not in CLOUD_BASE_OPERATORS:
        return "UNKNOWN", "NON_NUMERIC_OPERATOR"
    if operator == "between":
        if not have_elevation:
            return "UNKNOWN", "VIEWPOINT_ELEVATION_UNKNOWN"
        if not isinstance(threshold, list) or len(threshold) != 2:
            return "UNKNOWN", "INVALID_THRESHOLD"
    base_asl, reason = lcl_asl_m(values)
    if base_asl is None:
        return "UNKNOWN", reason
    grid = grid_elevation_m(values)
    grid_m = float(grid) if grid is not None else 0.0
    # CL-PHYS-02 §1 (datum, reviewer blocker 2): a `lt viewpoint − N` window
    # whose threshold lies BELOW the grid ground is physically
    # unimplementable on this datum. The parcel LCL is measured from the grid
    # ground, so base_asl >= grid always; when threshold < grid the
    # comparison can never pass and the condition would pin the subject at
    # 不宜 for every hour of every run. The single summit grid point simply
    # cannot resolve a base below its own ground, so the window is
    # UNRESOLVABLE, not FAILED: UNKNOWN is the honest verdict (upstream it
    # becomes an advisory / NOT_EVALUABLE hour, never a fabricated pass).
    if (operator in ("lt", "lte")
            and isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and grid is not None
            and float(threshold) < grid_m - 1e-9):
        return "UNKNOWN", (
            f"CLOUD_BASE_WINDOW_UNRESOLVABLE(threshold={round(float(threshold))}m"
            f"<grid={round(grid_m)}m: LCL is measured from the grid ground)")
    if operator == "between":
        judged = float(base_asl) - float(elevation)
        datum_label = "above_viewpoint"
    else:
        judged = float(base_asl)
        datum_label = "asl"
    try:
        passed = compare(judged, operator, threshold)
    except Exception:
        return "UNKNOWN", "INVALID_THRESHOLD"
    detail = (f"CLOUD_BASE_HEIGHT(base_{datum_label}={round(judged)}m,"
              f"lcl_agl={round(float(base_asl) - grid_m)}m"
              f"+grid={round(grid_m)}m,"
              f"viewpoint={round(float(elevation)) if have_elevation else None}m)")
    return ("PASS" if passed else "FAIL"), detail


def in_cloud_fog_state(values, viewpoint_elevation_m):
    """CL-PHYS-02 §2: THE In-Cloud Fog predicate (single source of truth).

    Returns a derived cell:
        {"value": "in_cloud" | "clear", "state": "AVAILABLE"|"UNKNOWN", ...}

    `in_cloud` iff (cloud_base_asl <= viewpoint_elevation + 50 m) AND
    (cloud_cover_low >= 80 % OR RH850 >= 95 %). Both sides of the geometry
    comparison are metres ASL. Missing moisture evidence (both cells absent)
    or missing grid geometry leaves the veto UNKNOWN and the caller treats it
    as unverified — a veto that cannot see is not a veto. Only a REFUSED LCL
    next to a saturated deck fails CLOSED (see below): the supersaturation
    refusal itself is the telephone-number fog signature. A merely absent
    LCL (NULL_OR_INVALID) makes no saturation claim and stays UNKNOWN.
    """
    if (not isinstance(viewpoint_elevation_m, (int, float))
            or isinstance(viewpoint_elevation_m, bool)):
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "VIEWPOINT_ELEVATION_UNKNOWN"}
    low_cloud = _cell_value(values, "cloud_cover_low")
    rh850 = _cell_value(values, "relative_humidity_850hpa")
    if low_cloud is None and rh850 is None:
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "MOISTURE_CELLS_UNAVAILABLE"}
    # CL-PHYS-03 §2 (over-block fix): the humidity side alone can fire on a
    # genuinely clear hour. us-158-P01 2026-12-02 10:00 had low cloud 17 %,
    # visibility 13.62 km — a clear sky — yet RH850 >= 95 % plus a near-ground
    # LCL (a moist boundary layer under a mid/high overcast) satisfied
    # "ceiling_inside AND humid" and vetoed it (the cluster spans many hours —
    # how many is a property of the snapshot; see PHYS03_REPLAY_RECIPE below).
    # Raw visibility IS the observation of whether the
    # viewpoint is inside cloud, so when the provider reports 10 km or more
    # the geometry cannot close the veto: the air is demonstrably clear and
    # the gate returns "clear". Deliberate OPEN choice — do not veto a clear
    # sky. (A saturated deck at 100 % LOW cloud with 10 km+ visibility is the
    # separate data-contradiction gate's job, not this one's.)
    raw_visibility = _cell_value(values, "visibility")
    if (raw_visibility is not None
            and raw_visibility >= IN_CLOUD_CLEAR_VISIBILITY_KM):
        return {"state": "AVAILABLE", "value": "clear",
                "reason_code": "VISIBILITY_DISPROVES_IN_CLOUD",
                "cloud_base_asl_m": None,
                "effective_visibility_km": raw_visibility}
    humid = ((low_cloud is not None and low_cloud >= IN_CLOUD_LOW_CLOUD_PCT)
             or (rh850 is not None and rh850 >= IN_CLOUD_RH850_PCT))
    base_asl, reason = lcl_asl_m(values)
    if base_asl is None:
        if reason == "GRID_ELEVATION_UNKNOWN":
            return {"state": "UNKNOWN", "value": None, "reason_code": reason}
        # FAIL CLOSED — but ONLY on a REFUSED (supersaturated) LCL. A
        # supersaturated parcel (T2m − Td2m < 0) is undefined precisely
        # BECAUSE the air is at or beyond saturation: the LCL sits at the
        # ground, i.e. the viewpoint is in the cloud, and with a saturated
        # deck (低雲 >= 80 % or RH850 >= 95 %) alongside the fog signature is
        # complete. An ABSENT LCL (NULL_OR_INVALID: the provider simply did
        # not ship the dew-point pair) is a different animal — there is no
        # saturation claim in it at all, so a dew-point gap on an overcast day
        # keeps its own reason code and stays UNKNOWN (資料不足), never a hard
        # ✕. "LCL present but grid geometry absent" is UNKNOWN for the same
        # reason: an ASL base exists to be computed, the elevation is the gap.
        if reason == "LCL_SUPERSATURATED" and humid:
            return {"state": "AVAILABLE", "value": "in_cloud",
                    "reason_code": "LCL_UNAVAILABLE_SATURATED_DECK",
                    "cloud_base_asl_m": None,
                    "effective_visibility_km": IN_CLOUD_EFFECTIVE_VISIBILITY_KM}
        return {"state": "UNKNOWN", "value": None, "reason_code": reason}
    ceiling_inside = base_asl <= float(viewpoint_elevation_m) + IN_CLOUD_MARGIN_M
    inside = ceiling_inside and humid
    return {"state": "AVAILABLE", "value": "in_cloud" if inside else "clear",
            "reason_code": None,
            "cloud_base_asl_m": round(float(base_asl), 1),
            "effective_visibility_km": (IN_CLOUD_EFFECTIVE_VISIBILITY_KM
                                        if inside else
                                        _cell_value(values, "visibility"))}


def data_contradiction_state(values):
    """CL-PHYS-02 §3: 低雲 >= 90 % vs raw visibility >= 10 km contradiction.

    Returns "contradiction" / "consistent" / UNKNOWN. Judged on the RAW
    visibility cell (never the in-cloud effective visibility), because the
    point is that the two provider fields disagree.
    """
    low_cloud = _cell_value(values, "cloud_cover_low")
    visibility = _cell_value(values, "visibility")
    if low_cloud is None or visibility is None:
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "CONTRADICTION_CELLS_UNAVAILABLE"}
    contradicting = (low_cloud >= CONTRADICTION_LOW_CLOUD_PCT
                     and visibility >= CONTRADICTION_VISIBILITY_KM)
    return {"state": "AVAILABLE",
            "value": "contradiction" if contradicting else "consistent",
            "reason_code": None}


def cloud_sea_inversion_state(values, viewpoint_elevation_m=None):
    """CL-PHYS-02 §4, owner ruling 2026-12-03: the cloud-sea deck ABSTAINS.

    The inputs this pipeline actually has are (a) one gridded profile per
    point, (b) an LCL proxy measured from that grid cell's ground, and (c) a
    viewpoint elevation that sits essentially ON the cell (~12.5 m above it
    in the equal-elevation subjects). From those it is impossible to
    establish the two facts a cloud sea needs: a deck BELOW the ridge, and an
    inversion/capping layer above it.

    The former rule compared `grid + LCL` (>= grid by construction) to the
    viewpoint, so it was satisfiable only when LCL ~ 0, i.e. at saturation —
    a tautology, not an observation. Replacing it with a fitted deck-top
    curve ("moist layer + 25 m per %RH deficit") made the deck RISE as the
    air dried, which is physically backwards; the owner rejected both.
    Neither a new numeric threshold nor a fitted constant is introduced
    here: the honest answer is that this geometry cannot be computed.

    Therefore, whenever the measurable inputs exist, the criterion returns
    UNKNOWN with the named reason CLOUD_SEA_DECK_UNVERIFIABLE. It NEVER
    returns PASS/FAIL and never claims inversion/no_inversion. Missing
    inputs keep their own gap codes (INVERSION_CELLS_UNAVAILABLE), which are
    data gaps, distinct from this abstain. `viewpoint_elevation_m` is
    accepted for call-site compatibility only; no comparison uses it.

    The low-cloud amount and the RH850/RH925 humidity are still computed as
    DIAGNOSTIC evidence (`humid_structure`) so a reader can see that the
    measurable half is favourable while the deck geometry is what cannot be
    judged. Until a real valley/dual-grid model replaces this (CL-DATA-85
    scope), no cloud-sea hour may be asserted either way.
    """
    rh850 = _cell_value(values, "relative_humidity_850hpa")
    rh925 = _cell_value(values, "relative_humidity_925hpa")
    low_cloud = _cell_value(values, "cloud_cover_low")
    humidities = [rh for rh in (rh850, rh925) if rh is not None]
    if low_cloud is None or not humidities:
        # A data GAP, not the deck abstain: name the missing input exactly as
        # before so the UI can say 資料不足 with the concrete missing cell.
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "INVERSION_CELLS_UNAVAILABLE"}
    # The measurable moisture evidence, kept as a DIAGNOSTIC only. It is NOT
    # a verdict: humidity without a deck is not a cloud sea.
    humid_structure = (max(humidities) >= CLOUD_SEA_RH_PRIMARY_PCT
                       and low_cloud >= CLOUD_SEA_LOW_CLOUD_PCT)
    return {"state": "UNKNOWN", "value": None,
            "reason_code": CLOUD_SEA_DECK_UNVERIFIABLE,
            # Published so a reader can see the measurable half is favourable
            # while the deck geometry is the part that cannot be established.
            "humid_structure": humid_structure,
            "low_cloud_pct": round(float(low_cloud), 1),
            "rh_max_pct": round(float(max(humidities)), 1),
            "viewpoint_elevation_m": viewpoint_elevation_m,
            "detail": ("CLOUD_SEA_DECK_UNVERIFIABLE(no valley grid: "
                       "grid+LCL only describes the base over the viewpoint "
                       "cell, never a deck below the ridge)")}


def phys_gate_state(condition, values, local_start_min=None, local_date=None):
    """Derived cell for one CL-PHYS-02/03 gate condition."""
    metric = condition.get("metric")
    if metric == IN_CLOUD_FOG_METRIC:
        return in_cloud_fog_state(values, condition.get("viewpoint_elevation_m"))
    if metric == DATA_CONTRADICTION_METRIC:
        return data_contradiction_state(values)
    if metric == CLOUD_SEA_INVERSION_METRIC:
        return cloud_sea_inversion_state(
            values, condition.get("viewpoint_elevation_m"))
    if metric == FOG_VISIBILITY_METRIC:
        return fog_visibility_state(values)
    if metric == DATA_FLOOR_METRIC:
        return data_floor_state(values,
                                fog_subject=bool(condition.get("fog_subject")))
    if metric == SEASON_POLICY_METRIC:
        verdict, detail = season_policy_verdict(
            condition.get("policy_entry"), local_date)
        if verdict == "UNKNOWN":
            return {"state": "UNKNOWN", "value": None, "reason_code": detail}
        return {"state": "AVAILABLE",
                "value": "window_open" if verdict == "PASS" else "window_closed",
                "reason_code": None, "detail": detail}
    if metric == VENUE_HOURS_METRIC:
        verdict, detail = venue_hours_verdict(
            condition.get("policy_entry"), local_start_min)
        if verdict == "UNKNOWN":
            return {"state": "UNKNOWN", "value": None, "reason_code": detail}
        return {"state": "AVAILABLE",
                "value": "open" if verdict == "PASS" else "closed",
                "reason_code": None, "detail": detail}
    if metric == DAYLIGHT_GATE_METRIC:
        # CL-PHYS-04: the derived per-hour daylight cell the batch runner
        # computed from solar geometry. Absent cell -> UNKNOWN (never daylight).
        cell = (values or {}).get("daylight_state")
        if not isinstance(cell, dict):
            return {"state": "UNKNOWN", "value": None,
                    "reason_code": "SOLAR_ALTITUDE_UNAVAILABLE"}
        return cell
    if metric == AIR_QUALITY_METRIC:
        # CL-PHYS-08: the ONE transparency judgement, class-bound.
        return air_quality_state(condition, values)
    return {"state": "UNKNOWN", "value": None, "reason_code": "UNKNOWN_GATE"}


_HOUR_KEY = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def bucket_hours(stamps):
    """CL-UI-45 (2S): fold HH:MM stamps to the :00 bucket that contains them.

    The hourly table renders whole hours; good_hours keeps the engine's precise
    stamp for the card, while good_hours_hours publishes this folded list so the
    table's gate and the card's window never disagree about whether a sub-hour
    stamp (05:55, 16:35) covers the :00 row it sits inside.
    """
    out, seen = [], set()
    for stamp in stamps or []:
        text = str(stamp or "")
        key = text[:3] + "00" if len(text) >= 5 and text[2] == ":" else text
        # A stamp the hourly grid cannot address is dropped rather than published
        # as an unroutable key (25:00, empty, None).
        if not _HOUR_KEY.fullmatch(key or ""):
            continue
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def phys_gate_verdict(condition, values, local_start_min=None, local_date=None):
    """PASS/FAIL/UNKNOWN for one CL-PHYS-02/03 gate condition.

    The VETO gates (in_cloud_fog, data_contradiction, fog_visibility) fail on
    their detected level and pass when the evidence is merely unverifiable:
    they remove a recommendation, they never manufacture a NOT_EVALUABLE hour.
    The data-completeness floor deliberately closes instead (CL-PHYS-03 §3):
    a recommendation needs usable inputs, so missing/thin data FAILS.
    The cloud_sea deck gate never decides a verdict at all: the deck geometry
    a cloud sea needs (a deck below the ridge, an inversion above it) cannot
    be established from one gridded profile, so it abstains (UNKNOWN) with
    the named reason CLOUD_SEA_DECK_UNVERIFIABLE on every hour until a valley
    model replaces it. Its missing-input gaps keep their own reason codes.
    The policy gates
    (season / venue hours) fail on a resolved closed state and abstain
    (UNKNOWN) only when the clock or the entry itself is unreadable.
    """
    metric = condition.get("metric")
    cell = phys_gate_state(condition, values,
                          local_start_min=local_start_min,
                          local_date=local_date)
    value = cell.get("value")
    if metric in (IN_CLOUD_FOG_METRIC, DATA_CONTRADICTION_METRIC):
        if cell.get("state") != "AVAILABLE":
            return "PASS", f"{metric.upper()}_UNVERIFIED"
        failing = "in_cloud" if metric == IN_CLOUD_FOG_METRIC else "contradiction"
        level = "FAIL" if value == failing else "PASS"
        return level, f"{metric.upper()}({value})"
    if metric == FOG_VISIBILITY_METRIC:
        return fog_visibility_verdict(condition, values)
    if metric == DATA_FLOOR_METRIC:
        # Deliberate CLOSED choice: "no usable weather input" is a refusal to
        # recommend, never a silent pass. reason codes ride in the detail so
        # the UI can say 資料不足 instead of a bare ✗.
        if cell.get("state") != "AVAILABLE":
            return "FAIL", "DATA_FLOOR_UNAVAILABLE"
        if value == "ok":
            if cell.get("visibility_exempt"):
                return "PASS", (f"DATA_FLOOR(ok:fog_visibility_exempt,"
                                f"vis={cell.get('visibility_km')}km)")
            return "PASS", "DATA_FLOOR(ok)"
        detail = cell.get("reason_code") or value
        if value == "visibility_low":
            detail = f"{detail}(vis={cell.get('visibility_km')}km)"
        return "FAIL", f"DATA_FLOOR({value}:{detail})"
    if metric in (SEASON_POLICY_METRIC, VENUE_HOURS_METRIC):
        if cell.get("state") != "AVAILABLE":
            reason = cell.get("reason_code") or "UNAVAILABLE"
            return "UNKNOWN", f"{metric.upper()}_{reason}"
        return (("PASS" if value in ("window_open", "open") else "FAIL"),
                cell.get("detail") or f"{metric.upper()}({value})")
    if metric == DAYLIGHT_GATE_METRIC:
        # CL-PHYS-04: pure solar geometry. Below the horizon FAILS; an
        # uncomputable altitude is UNKNOWN (NOT_EVALUABLE), never a pass.
        if cell.get("state") != "AVAILABLE":
            reason = cell.get("reason_code") or "UNAVAILABLE"
            return "UNKNOWN", f"DAYLIGHT_{reason}"
        if value == "dark":
            return "FAIL", (f"DAYLIGHT_SUN_BELOW_HORIZON(alt="
                            f"{cell.get('sun_altitude_deg')}deg)")
        return "PASS", (f"DAYLIGHT_SUN_UP(alt={cell.get('sun_altitude_deg')}deg)")
    if metric == AIR_QUALITY_METRIC:
        # CL-PHYS-08: only the explicit class FAIL lines veto (A: PM2.5 > 75 or
        # AOD > 0.75; D: PM2.5 > 150). A judgment that cannot see its inputs is
        # NOT a veto — it abstains (PASS with the reason named) exactly like the
        # fog gate, and the hour publishes no air_quality_class.
        if cell.get("state") != "AVAILABLE":
            reason = cell.get("reason_code") or "UNAVAILABLE"
            return "PASS", f"AIR_QUALITY_UNVERIFIED({reason})"
        aq = cell.get("air_quality") or {}
        detail = ("AIR_QUALITY_CLASS(%s:pm=%s,aod=%s,dust=%s,vis=%s,deg=%s,fail=%s,bonus=%s)"
                  % (value, aq.get("pm_2_5"), aq.get("aod_550nm"),
                     aq.get("dust"), aq.get("visibility"),
                     int(bool(aq.get("degrade"))), int(bool(aq.get("fail"))),
                     int(bool(aq.get("bonus")))))
        return ("FAIL" if aq.get("fail") else "PASS"), detail
    if metric == CLOUD_SEA_INVERSION_METRIC:
        # Owner ruling 2026-12-03: the deck geometry this gate needs cannot be
        # established from a single gridded profile, so the gate ALWAYS
        # abstains — UNKNOWN, with the named reason, on every hour, whatever
        # the humidity/low-cloud values are. No branch here can return PASS
        # or FAIL: a future valley model must replace this criterion, not
        # reinterpret it.
        reason = cell.get("reason_code") or CLOUD_SEA_DECK_UNVERIFIABLE
        return "UNKNOWN", reason
    if cell.get("state") != "AVAILABLE":
        reason = cell.get("reason_code") or "UNAVAILABLE"
        return "UNKNOWN", f"{metric.upper()}_{reason}"
    return (("FAIL" if value == "no_inversion" else "PASS"), f"{metric.upper()}({value})")


def _phys_gate(cond_id, metric, notes):
    return {
        "id": cond_id,
        "role": "REQUIRED",
        "domain": "WEATHER",
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": metric,
        "operator": "none",
        "threshold": None,
        "condition_tier": "MAIN",
        "unknown_policy": "propagate_unknown",
        "threshold_source": "formula_derived",
        "calibration_status": "provisional",
        "claim_refs": [],
        "notes_i18n": notes,
    }


IN_CLOUD_FOG_GATE = _phys_gate(
    "EVALGATE-in-cloud-fog", IN_CLOUD_FOG_METRIC, {
        "zh-TW": "CL-PHYS-02 評估層硬擋（全題材）：雲底（格點海拔＋LCL，皆 ASL）"
                 "不高於觀測點 +50 m，且低雲 ≥80% 或 RH850 ≥95%，代表觀測點"
                 "身處雲霧內；有效能見度視為濃霧，一般風景／日出／日落／雲海／"
                 "夜景題材一律不宜。LCL 被拒絕（過飽和）且伴隨飽和雲層時一律"
                 "關閉放行（fail closed）：拒絕本身即是霧的訊號；LCL 單純缺值"
                 "（非過飽和）則維持資料不足，不硬擋。專拍霧的題材"
                 "（misty_forest）不受此擋。",
        "en": "CL-PHYS-02 evaluation-layer hard block (all subjects): when the "
              "cloud base (grid elevation + LCL, both ASL) is at or below the "
              "viewpoint +50 m AND low cloud >= 80% or RH850 >= 95%, the "
              "viewpoint is inside cloud/fog. Effective visibility is 濃霧 and "
              "every general landscape/sunrise/sunset/cloud-sea/night subject "
              "is not recommended. A REFUSED (supersaturated) LCL together with "
              "a saturated deck FAILS CLOSED: the refusal is itself the fog "
              "signature. A merely absent LCL (no dew-point pair) stays "
              "UNKNOWN (資料不足), never a hard block. Dedicated fog subjects "
              "(misty_forest) are exempt.",
        "ja": "CL-PHYS-02 評価層のハードブロック（全題材）：雲底（グリッド標高＋"
              "LCL、いずれもASL）が視点+50m以下、かつ低雲≥80%またはRH850≥95%なら"
              "視点は雲霧内。有効視程は濃霧とし、一般風景／日の出／日の入り／雲海／"
              "夜景は不適。LCLが拒否（過飽和）で飽和した雲層を伴う場合はフェイル"
              "クローズ。単なる欠測（露点なし）はUNKNOWN（資料不足）のまま。"
              "霧専門題材（misty_forest）は対象外。",
    })
DATA_CONTRADICTION_GATE = _phys_gate(
    "EVALGATE-data-contradiction", DATA_CONTRADICTION_METRIC, {
        "zh-TW": "CL-PHYS-02 資料矛盾降級：低雲 ≥90% 但原始能見度 ≥10 km，兩者"
                 "不可能同時描述同一團空氣；標記「資料矛盾／山區易起霧」，槽位"
                 "一律不得成為 ✓ 推薦。",
        "en": "CL-PHYS-02 data-contradiction downgrade: low cloud >= 90% with a "
              "raw visibility >= 10 km cannot describe the same air. The slot "
              "is tagged 「資料矛盾／山區易起霧」 and capped below recommend.",
        "ja": "CL-PHYS-02 データ矛盾の降格：低雲≥90%かつ生の視程≥10kmは同じ空気を"
              "記述できない。スロットは「資料矛盾／山區易起霧」とし推奨にしない。",
    })
CLOUD_SEA_INVERSION_GATE = _phys_gate(
    "EVALGATE-cloud-sea-inversion", CLOUD_SEA_INVERSION_METRIC, {
        "zh-TW": "CL-PHYS-02 雲海雲底判據（2026-12-03 業主裁定：誠實棄判）。"
                 "單一格點只有「該格點地面＋LCL」的雲底，而觀測點幾乎就在該格點上"
                 "（約高 12.5 m），因此「雲底低於稜線」與「其上有逆溫/蓋頂層」這兩"
                 "件事在此資料下無法建立；舊規則 grid+LCL ≥ grid 只會在飽和時成立，"
                 "是恆真式而非觀測。本判據因此一律棄判（UNKNOWN，"
                 "CLOUD_SEA_DECK_UNVERIFIABLE），不捏造門檻、不判 PASS/FAIL；低雲量、"
                 "濕度、降水、光線窗等可量測條件照舊各自判定。谷地雙格點模型"
                 "（CL-DATA-85）接上後才可恢復判定。",
        "en": "CL-PHYS-02 cloud-sea deck criterion (owner ruling 2026-12-03: "
              "honest abstain). A single grid point carries only its own "
              "ground + LCL base, and the viewpoint sits essentially on that "
              "cell (~12.5 m above it), so neither 'a deck below the ridge' "
              "nor 'an inversion/capping layer above it' can be established "
              "from these inputs. The old grid+LCL >= grid test could only "
              "hold at saturation — a tautology, not an observation. This "
              "criterion therefore always abstains (UNKNOWN, "
              "CLOUD_SEA_DECK_UNVERIFIABLE): no numeric threshold is "
              "invented and it never returns PASS/FAIL. The measurable "
              "low-cloud, humidity, precipitation and light-window "
              "conditions keep their own verdicts. Judgement returns only "
              "with the valley dual-grid model (CL-DATA-85).",
        "ja": "CL-PHYS-02 雲海の雲底判準（2026-12-03 オーナー裁定：誠実な棄判）。"
              "単一グリッド点は「その地点の地面＋LCL」の雲底しか持たず、視点は"
              "ほぼそのセル上（約12.5m上）にあるため、「尾根より下の雲底」も"
              "「その上の逆転・蓋となる層」も、この入力では確立できない。旧規則"
              "grid+LCL ≥ grid は飽和時のみ成立する恒真式であり観測ではない。"
              "よって本判準は常に棄判（UNKNOWN、CLOUD_SEA_DECK_UNVERIFIABLE）"
              "とし、数値しきい値を捏造せずPASS/FAILを返さない。低雲量・湿度・"
              "降水・光の窓など測定可能な条件は従来どおり各自で判定する。谷の"
              "デュアルグリッドモデル（CL-DATA-85）接続後にのみ判定を再開する。",
    })


def demote_cloud_sea_lcl(conditions, contract):
    """CL-PHYS-02 §4: the 雲海 cloud-base window becomes advisory.

    With the summit grid point on the ASL datum, `<base> lt viewpoint − 200`
    can only be satisfied by a base below the grid ground — a deck below
    the summit is not resolvable from a single summit grid point (the LCL
    proxy refuses the supersaturated input, and base_asl >= grid by
    construction). The condition keeps its honest verdict (UNRESOLVABLE /
    QUALITY signal) instead of gating every cloud-sea hour, and the
    inversion gate above becomes the primary criterion. Both cloud-base
    metric keys are covered: the cloud_sea family carries the window as
    `lcl_height_m_agl` in some contracts and as `cloud_base_height` in
    others (tw-035-P06 / tw-047-P01 / tw-049-P03), and keying on the
    metric name alone left the second spelling as a permanent 不宜.
    Evaluation-layer only: the owner contract and its sha are untouched.
    """
    if contract.get("genre_template") != "cloud_sea":
        return conditions
    out = []
    for condition in conditions:
        if (condition.get("metric") in ("lcl_height_m_agl", "cloud_base_height")
                and condition.get("role") == "REQUIRED"):
            condition = dict(
                condition, role="QUALITY", condition_tier="MODIFIER",
                cl_phys_02="cloud_sea_lcl_is_advisory_until_cl_data_85")
        out.append(condition)
    return out


def demote_unresolvable_cloud_base(conditions, contract, viewpoint_elevation_m,
                                   grid_elevation_m=None):
    """CL-PHYS-02 §4b: a cloud-base window below the ground is advisory.

    Every `lt/lte` cloud-base window outside cloud_sea is the DEM−200 rule
    (`threshold = viewpoint − 200 m`). Where the viewpoint sits on its own
    grid cell — which is the normal case, and the exact case of the nine
    subjects the reviewer named (tw-145-P01, tw-148-P01, tw-163-P01,
    tw-179-P01, jp-037-P02, us-113-P01, tw-043-P02, tw-047-P02,
    us-087-P01) — the parcel LCL is measured from that same ground, so
    base_asl >= grid and the threshold can never be met: a REQUIRED window
    that is permanently CLOUD_BASE_WINDOW_UNRESOLVABLE pins the whole
    subject at 不宜 for every hour of every run.

    The feasibility test is mechanical, not a hardcoded id list: a window
    whose threshold lies below the GRID GROUND — the datum the LCL is
    measured from — can never be met, because base_asl = grid + lcl >= grid.
    Keying on the grid ground rather than the viewpoint keeps a mountain
    viewpoint whose ground sits well below it (vp 3055 / grid 2700 /
    threshold 2855) resolvable and REQUIRED. Demoted to QUALITY so the
    resolvable part of the subject still produces a verdict and the dead
    clause reads as advisory. Evaluation-layer only — the owner contract
    (and its sha) is untouched.
    """
    conditions = list(conditions)
    if (not isinstance(viewpoint_elevation_m, (int, float))
            or isinstance(viewpoint_elevation_m, bool)):
        return conditions
    bound = (grid_elevation_m
             if (isinstance(grid_elevation_m, (int, float))
                 and not isinstance(grid_elevation_m, bool))
             else viewpoint_elevation_m)
    out = []
    for condition in conditions:
        threshold = condition.get("threshold")
        if (condition.get("metric") in ("cloud_base_height", "lcl_height_m_agl")
                and condition.get("role") == "REQUIRED"
                and condition.get("operator") in ("lt", "lte")
                and isinstance(threshold, (int, float))
                and not isinstance(threshold, bool)
                and float(threshold) < float(bound)):
            condition = dict(
                condition, role="QUALITY", condition_tier="MODIFIER",
                cl_phys_02="cloud_base_window_below_grid_is_advisory")
        out.append(condition)
    return out


def phys_gates_for(contract, viewpoint_elevation_m):
    """CL-PHYS-02: the evaluation-layer gates for one opportunity.

    in_cloud_fog  — all subjects except the dedicated fog genres (§2);
    data_contradiction — all subjects (§3);
    cloud_sea_inversion — cloud_sea subjects only; ABSTAINS by design (§4,
    owner ruling 2026-12-03) because the deck geometry is unverifiable.
    """
    genre = contract.get("genre_template")
    gates = []
    if genre not in FOG_SUBJECT_GENRES:
        gates.append(dict(IN_CLOUD_FOG_GATE,
                          viewpoint_elevation_m=viewpoint_elevation_m))
        # CL-PHYS-03 §1: the global raw-hour visibility gate. Same exemption as
        # the in-cloud gate — for misty_forest the fog IS the picture.
        gates.append(dict(FOG_VISIBILITY_GATE))
    gates.append(dict(DATA_CONTRADICTION_GATE))
    # CL-PHYS-03 §3: the field-count floor applies to EVERY subject, fog genres
    # included: no usable inputs, no recommendation. The VISIBILITY floor is a
    # different claim, and it is the one the fog exemption touches: for a
    # dedicated fog subject a 0.5 km hour is the picture, so the floor must not
    # veto the very hour the fog gate deliberately lets through.
    gates.append(dict(DATA_FLOOR_GATE, fog_subject=genre in FOG_SUBJECT_GENRES))
    if genre == "cloud_sea":
        gates.append(dict(CLOUD_SEA_INVERSION_GATE,
                          viewpoint_elevation_m=viewpoint_elevation_m))
    return gates

# ---------------------------------------------------------------------------
# PHYS03_REPLAY_RECIPE — how to reproduce a "before/after" count, and what the
# tests do NOT prove.
#
# The CL-PHYS-03 ticket quoted before/after totals from a 168 h replay of the
# 2026-11-26 live bundle. That replay is NOT in the repository: the provider
# artifact behind it was fetched live and never archived, so no number from it
# is checkable, and none is asserted anywhere in this file or its tests. A
# comment that carries a count nobody can re-derive is a claim, not evidence.
#
# What the tests DO prove: each gate's verdict at the predicate boundary, and —
# via evaluate_batch.main() driven with a stubbed provider (see
# tests/test_cl_phys_03_visibility_gates.py RealPathCapTests and
# tests/test_cl_phys_02_datum_in_cloud.py RealPathMainTests) — that the gates
# are actually wired into the per-hour path and into good_hours / next_good /
# details. That is a statement about the RULE, at one hour at a time.
#
# What only a full replay can prove: how many published hours on a given
# snapshot move. To produce that, reproduce it this way (no live network needed
# once the artifact is archived):
#   1. Snapshot: archive the exact adapter output for every place —
#        python -c "from tools import open_meteo_batch as b; ..."  (any harness
#      that dumps adapter.fetch_place(lat, lon, 168) to JSON). Store the files
#      under a path OUTSIDE data/ (e.g. /tmp/snapshot-<utc>/tw-001.json) — do
#      not commit provider payloads into data/v2.
#   2. Before: in a pristine `git worktree add --detach /tmp/base origin/main`,
#      run evaluate_batch.main() with adapter.fetch_place patched to read that
#      snapshot (the pattern is tests/cl_phys_02_contrast.py), e.g.
#        python -m pytest -q packages/core-v2/tests/cl_phys_02_contrast.py  # shape
#      then a small driver that calls main() with --forecast-hours 168 and
#      --out/--archive/--details-dir redirected into /tmp.
#   3. After: same snapshot, same flags, this branch.
#   4. Recount both bundles with:
#        python packages/core-v2/tools/phys03_recount.py \
#            --before /tmp/base/bundle.json --after /tmp/branch/bundle.json \
#            --after-details /tmp/branch/details
#      It prints the counts it can derive from the artifacts and says which
#      ones it cannot (it never invents a number).
# ---------------------------------------------------------------------------
# Observations are properties of a snapshot; rules are properties of the code.
# Keep the two claims separate in review.

# ---------------------------------------------------------------------------
# CL-PHYS-03 — evaluation-layer gates (no contract edits, schema_version stays
# 10, contract_sha256 stays over the owner contract).
#
# 1. FOG / VISIBILITY (global white-wall gate). The CL-PHYS-02 in-cloud gate
#    only sees the grid's own moisture geometry (LCL ASL vs viewpoint). A
#    contract without `cloud_cover_low`/`visibility` conditions (e.g.
#    tw-112-P01 geological_landform, us-162-P01) therefore still read
#    GUIDANCE_SATISFIED on an hour whose RAW visibility is 0.1 km and whose
#    low cloud is 100 %. How many spots/hours that covers is a property of the
#    snapshot, not of this rule: see PHYS03_REPLAY_RECIPE below (nothing here
#    asserts a replay count, because the replay is not in the repo).
#    The veto belongs to the evaluation layer, once, as a pure predicate over
#    the raw hour cells — never to each owner contract:
#      visibility <  2 km                                  -> ✕ 濃霧 (whiteout)
#      visibility < 10 km AND low cloud >= 90 %             -> ✕ (solid deck,
#                                                            白牆/雨幕)
#      visibility <  5 km                                  -> cap below 推薦
#                                                            (haze: shootable,
#                                                             not recommendable)
#      otherwise                                            -> clear
#    Dedicated fog subjects (misty_forest) stay exempt: for them the fog IS
#    the picture, exactly as with the CL-PHYS-02 in-cloud gate.
# ---------------------------------------------------------------------------
FOG_VISIBILITY_METRIC = "fog_visibility"
# ✕ 濃霧: below the lowest published visibility band — scene readability ~0.
FOG_WHITEOUT_KM = 2.0
# ✕ 白牆: a solid low deck with visibility below 10 km is a white wall even
# when the grid's LCL arithmetic happens to place the ceiling overhead.
FOG_DECK_VISIBILITY_KM = 10.0
FOG_DECK_LOW_CLOUD_PCT = 90.0
# Cap (never a veto): haze keeps the hour shootable but never 推薦.
FOG_HAZE_MAX_KM = 5.0

FOG_LEVELS_03 = ("whiteout", "fogged", "hazy", "clear")


def fog_visibility_state(values):
    """CL-PHYS-03 §1: THE raw-hour fog predicate (single source of truth).

    Pure function of the raw `visibility` / `cloud_cover_low` cells; it never
    consults a contract, a viewpoint or a derived LCL. Returns a derived cell
    with value in FOG_LEVELS_03 and state AVAILABLE|UNKNOWN.

    Deliberate "abstain" choice: when the visibility cell is absent the
    predicate cannot see its input, so it returns UNKNOWN and the gate stands
    down (PASS/UNVERIFIED) — a veto that cannot see is not a veto. That is
    NOT a licence to recommend blind: the data-completeness floor below
    refuses 推薦 on an hour with no usable weather input at all.
    """
    vis = _cell_value(values, "visibility")
    if vis is None or vis < 0:
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "VISIBILITY_UNAVAILABLE"}
    low_cloud = _cell_value(values, "cloud_cover_low")
    if vis < FOG_WHITEOUT_KM:
        level = "whiteout"
    elif (vis < FOG_DECK_VISIBILITY_KM and low_cloud is not None
          and low_cloud >= FOG_DECK_LOW_CLOUD_PCT):
        level = "fogged"
    elif vis < FOG_HAZE_MAX_KM:
        level = "hazy"
    else:
        level = "clear"
    return {"state": "AVAILABLE", "value": level, "reason_code": None,
            "visibility_km": round(float(vis), 2),
            "cloud_cover_low_pct": (round(float(low_cloud), 1)
                                    if low_cloud is not None else None)}


def fog_visibility_verdict(condition, values):
    """PASS/FAIL/UNKNOWN for the fog gate: veto bands FAIL, else PASS.

    `hazy` is deliberately NOT a veto — it rides the tier cap in the quality
    pathway (hour stays GUIDANCE_SATISFIED but leaves good_hours), so a
    4 km-haze sunset is still described honestly as 可拍, never as 濃霧.
    """
    cell = fog_visibility_state(values)
    if cell.get("state") != "AVAILABLE":
        return "PASS", "FOG_VISIBILITY_UNVERIFIED"
    level = cell["value"]
    detail = (f"FOG_VISIBILITY({level}, vis={cell['visibility_km']}km,"
              f"low_cloud={cell['cloud_cover_low_pct']}%)")
    return ("FAIL" if level in ("whiteout", "fogged") else "PASS"), detail


def visibility_cap_applies(values):
    """True when the hour is haze-capped below 推薦 (CL-PHYS-03 §1)."""
    cell = fog_visibility_state(values)
    return cell.get("state") == "AVAILABLE" and cell.get("value") == "hazy"


# ---------------------------------------------------------------------------
# CL-PHYS-08 / CL-PHYS-09 — ATMOSPHERIC TRANSPARENCY: ONE OBJECTIVE CLASS,
# THEN A SEPARATE PER-SUBJECT APPLICATION.
#
# CL-PHYS-08 let the genre move the thresholds at which the CLASS itself was
# computed, so the same place at the same hour could publish 空氣良 on a
# mountain-view card and 空氣略霾 on a star card. CL-PHYS-09 splits the two,
# and the rules live in data/v2/policy/air-quality-rules.json — this module
# LOADS that file. No threshold below is re-stated in code.
#
# 1. THE OBJECTIVE CLASS (an objective property of the air, numbers only):
#        EXTREME_CLEAR  pm_2_5 <= 12 AND aod_550nm <= 0.15 AND dust <= 20
#        GOOD           pm_2_5 <= 35 AND aod_550nm <= 0.45 AND dust <= 50
#        HAZY           pm_2_5 <= 75 AND aod_550nm <= 0.75 AND dust <= 150
#        FAIR           pm_2_5 <= 35.4 AND aod <= 0.45 AND dust <= 50
#                       (Taiwan AQI 普通; 2026-12 owner alignment — the class the
#                        card prints as 空氣普通, never 空氣良)
#        HEAVY_HAZE     anything above the HAZY row
#    Every input must hold (all-of); same place + same hour => same class,
#    whatever the genre asks for. A missing input (UNAVAILABLE) makes the
#    class null and the judgement ABSTAINS — never a fabricated GOOD, never a
#    silent pass.
#
# 2. THE APPLICATION (what the subject class is allowed to DO with the class):
#    A  long sight line   HAZY -> ○ 可拍 · 空氣略霾, HEAVY_HAZE -> 不宜;
#                         ✦ at EXTREME_CLEAR with visibility >= 35 km.
#    C1 night sky         degrade when pm_2_5 > 35 OR aod_550nm > 0.35 OR
#                         dust > 50; the ✦ bonus ONLY at EXTREME_CLEAR.
#    C2 twilight          degrade when pm_2_5 > 40 OR aod_550nm > 0.50 (the
#                         微量氣溶膠 that enriches an afterglow is still
#                         allowed below that; a sunset that has already greyed
#                         out must not read as recommended). No low-AOD bonus.
#    D  close subject     no haze degradation except an extreme HEAVY_HAZE-class
#                         input (pm_2_5 > 150 OR dust > 150); never a badge.
#    V  volcanic plume    the aerosol IS the subject — split by SIGHTLINE
#                         (owner ruling 2026-12-02):
#                           sightline < 1000 m — full exemption, no particulate
#                             clause at all (the plume is the frame);
#                           sightline >= 1000 m — still no class-A table, but
#                             ONE ceiling: aod_550nm > 1.0 degrades to ○ 可拍
#                             and never fails (an extreme smoke column that
#                             hides the crater must cost the recommendation).
#                           sightline unknown — abstains (never the lenient
#                             branch by omission).
#    B  cloud sea         split by CAMERA ALTITUDE (FIX 2):
#                           altitude < 800 m  — the camera sits inside the
#                             basin's boundary layer, so the valley's pm_2_5 /
#                             dust is NOT the camera's air (an inversion layer
#                             is the valley's air); the AOD guard still applies.
#                           altitude >= 800 m — the grid's pm_2_5 / dust IS the
#                             air mass the camera stands in (wildfire smoke /
#                             Asian dust aloft): pm_2_5 > 35 degrades,
#                             pm_2_5 > 75 is not suitable, dust likewise.
#                           altitude unknown  — abstains rather than guessing.
#
# 3. DUST (FIX 3) is judged, not merely published: it is a column of the
#    objective class table and of the A / B / C1 guards. A missing dust value
#    does not silently disable the guard — it abstains like every other
#    missing input.
#
# Rules that hold everywhere:
#   * a degrade is a QUALITY-tier demotion (✓ 推薦 -> ○ 可拍), never a veto;
#     only an explicit FAIL clause removes the hour.
#   * a missing cell never becomes a 0 (a 0 µg/m³ PM2.5 reads as pristine air)
#     and never satisfies or violates its own clause.
# ---------------------------------------------------------------------------
AIR_QUALITY_METRIC = "air_quality_class"
AIR_QUALITY_CONDITION_ID = "EVALGATE-air-quality"

AIR_QUALITY_EXTREME_CLEAR = "EXTREME_CLEAR"
AIR_QUALITY_GOOD = "GOOD"
# 2026-12 owner ruling: the class vocabulary follows Taiwan AQI's 良好/普通
# split. GOOD now means 良好 (PM2.5 <= 15.4); FAIR is 普通 (15.5-35.4) — the air
# earlier shipped as 「空氣良」 at 23.6 µg/m³, which the official index calls 普通.
AIR_QUALITY_FAIR = "FAIR"
AIR_QUALITY_HAZY = "HAZY"
AIR_QUALITY_HEAVY_HAZE = "HEAVY_HAZE"
AIR_QUALITY_CLASSES = (AIR_QUALITY_EXTREME_CLEAR, AIR_QUALITY_GOOD,
                       AIR_QUALITY_FAIR, AIR_QUALITY_HAZY,
                       AIR_QUALITY_HEAVY_HAZE)
# Four-level vocabulary shared with CL-UI-124 (exact strings, owner-fixed).
AIR_QUALITY_LABELS = {
    AIR_QUALITY_EXTREME_CLEAR: {"zh-TW": "極澄澈", "en": "extremely clear",
                                "ja": "極めて澄明"},
    AIR_QUALITY_GOOD: {"zh-TW": "空氣良", "en": "clean air", "ja": "空気良好"},
    AIR_QUALITY_FAIR: {"zh-TW": "空氣普通", "en": "fair air", "ja": "空気やや濁り"},
    AIR_QUALITY_HAZY: {"zh-TW": "空氣略霾", "en": "slightly hazy", "ja": "やや靄る"},
    AIR_QUALITY_HEAVY_HAZE: {"zh-TW": "霧霾濃重", "en": "heavy haze",
                             "ja": "濃い霧靄"},
}

AIR_QUALITY_ABSENT = "ABSENT"          # no transparency input at all
AIR_QUALITY_ABSENT_REASON = "AIR_QUALITY_INPUTS_UNAVAILABLE"
# CL-PHYS-09 FIX 2: a cloud sea whose camera altitude is unknown abstains.
AIR_QUALITY_ALTITUDE_REASON = "AIR_QUALITY_ALTITUDE_UNKNOWN"
# Owner ruling 2026-12-02: a volcanic subject whose sightline to the crater is
# unknown abstains too — the <1 km / >=1 km split must not default to the
# lenient branch just because the distance was never recorded.
AIR_QUALITY_SIGHTLINE_REASON = "AIR_QUALITY_SIGHTLINE_UNKNOWN"
# CL-PHYS-10: a genre (and a contract) that declares NO air class is SKIPPED.
# CL-PHYS-09 judged an undeclared genre as the default class A "rather than
# exempting it" — that fabricated a 20-100 km panorama policy for subjects
# nobody had measured, and for a genre whose subject IS the aerosol it graded
# a smoking volcano as unsuitable air. The rule now: no declaration => no
# judgement, published as this explicit reason (never a silent pass, never a
# fabricated A). test_cl_phys_10_air_class_coverage fails when a shipped genre
# has no declaration, so the hole cannot reopen quietly.
AIR_QUALITY_UNSPECIFIED_REASON = "AIR_QUALITY_CLASS_UNSPECIFIED"
# A subject closer than this is NEAR-FIELD: class D's policy describes it, and
# a long-panorama policy must not be pasted onto it. The boundary is DATA; the
# measurement that puts a contract under it is its own recorded sightline (a
# test asserts it), never an inference made here.
AIR_QUALITY_NEAR_FIELD_MAX_M = 500.0

SUBJECT_CLASS_A = "A"                  # long sight line
SUBJECT_CLASS_B = "B"                  # cloud sea, camera altitude decides
SUBJECT_CLASS_C = "C1"                 # night sky
SUBJECT_CLASS_C_TWILIGHT = "C2"        # sunrise/sunset/golden/alpenglow
SUBJECT_CLASS_D = "D"                  # close subject, sight line < 500 m
# CL-PHYS-09 keeps the ticket's own names readable next to the legacy ones.
SUBJECT_CLASS_C1 = SUBJECT_CLASS_C
SUBJECT_CLASS_C2 = SUBJECT_CLASS_C_TWILIGHT

# The rules are DATA. This is the single source of truth for every threshold:
# the evaluator loads it, and the published rule table is generated from the
# same bytes, so the two can never drift.
AIR_QUALITY_POLICY_RELPATH = Path("data/v2/policy/air-quality-rules.json")
AIR_QUALITY_POLICY_ENV = "CHASELIGHTS_AIR_QUALITY_RULES"
_AIR_QUALITY_POLICY_CACHE = {}
_AIR_QUALITY_GENRE_CACHE = {}


class AirQualityPolicyError(RuntimeError):
    """The published air-quality rule sheet is missing or malformed."""


def air_quality_policy_path():
    override = os.environ.get(AIR_QUALITY_POLICY_ENV)
    if override:
        return Path(override)
    return ROOT / AIR_QUALITY_POLICY_RELPATH


def _validate_air_quality_policy(doc, path):
    """Fail LOUD on a malformed sheet — a silent default would judge air wrong."""
    def need(cond, message):
        if not cond:
            raise AirQualityPolicyError("%s: %s" % (path, message))

    need(isinstance(doc, dict), "root must be an object")
    objective = doc.get("objective_class")
    need(isinstance(objective, dict), "objective_class missing")
    requires = objective.get("requires")
    need(isinstance(requires, list) and requires,
         "objective_class.requires missing")
    levels = objective.get("levels")
    need(isinstance(levels, list) and len(levels) >= 2,
         "objective_class.levels missing")
    classes = [level.get("class") for level in levels]
    need(classes == list(AIR_QUALITY_CLASSES),
         "objective_class.levels must list %s in order, got %s"
         % (list(AIR_QUALITY_CLASSES), classes))
    for level in levels:
        caps = level.get("max")
        if caps is None:
            continue
        need(isinstance(caps, dict) and caps, "level %r has empty max"
             % level.get("class"))
        for name in caps:
            need(name in requires, "level %r caps unknown input %r"
                 % (level.get("class"), name))
    for name in requires:
        need(all(isinstance(level.get("max"), dict)
                 and name in level["max"] for level in levels[:-1]),
             "input %r missing from a bounded level" % name)
    subjects = doc.get("subject_classes")
    need(isinstance(subjects, dict) and subjects, "subject_classes missing")
    need(doc.get("default_subject_class") in subjects,
         "default_subject_class must name a subject class")
    # CL-PHYS-10: per-contract class declarations must name a real class that
    # actually judges (a "skip" class here would be a contract silently
    # opting out of the transparency claim it used to make).
    overrides = doc.get("contract_subject_classes") or {}
    need(isinstance(overrides, dict), "contract_subject_classes is not an object")
    for oid, entry in overrides.items():
        klass = entry.get("class") if isinstance(entry, dict) else entry
        need(klass in subjects, "contract %r declares unknown class %r" % (oid, klass))
        need(not subjects[klass].get("skip"),
             "contract %r cannot declare the skip class %r" % (oid, klass))
    # CL-PHYS-10: a "skip" class is the explicit unclassified entry; it must
    # not also claim genres, and no genre may be claimed by two classes (the
    # genre table is a dict, so a duplicate would silently take the last one).
    declared = {}
    for key, rule in subjects.items():
        if not isinstance(rule, dict):
            continue          # reported by the per-class validation below
        if rule.get("skip"):
            need(not rule.get("genres"),
                 "skip class %r must declare no genres" % key)
        for genre in rule.get("genres") or ():
            need(genre not in declared,
                 "genre %r declared by both %r and %r"
                 % (genre, declared.get(genre), key))
            declared[genre] = key
    for key, rule in subjects.items():
        need(isinstance(rule, dict), "subject class %r is not an object" % key)
        need(isinstance(rule.get("genres"), list),
             "subject class %r has no genres list" % key)
        need(isinstance(rule.get("degrade", []), list),
             "subject class %r degrade is not a list" % key)
        need(isinstance(rule.get("fail", []), list),
             "subject class %r fail is not a list" % key)
        if rule.get("variants"):
            # A split class names ONE axis the variants branch on. The axis is
            # DATA: `altitude_split_m` (CL-PHYS-09 cloud sea) or
            # `sightline_split_m` (owner ruling 2026-12-02, volcanic plume).
            # Exactly one must be present, every `when` bound must equal the
            # declared split, and the split must be covered on both sides —
            # otherwise a policy edit could silently collapse the split into
            # one branch (a disappearance, not a decision).
            axes = [name for name in ("altitude_split_m", "sightline_split_m")
                    if isinstance(rule.get(name), (int, float))
                    and not isinstance(rule.get(name), bool)]
            need(len(axes) == 1,
                 "subject class %r must declare exactly one split axis "
                 "(altitude_split_m or sightline_split_m), got %r" % (key, axes))
            axis = axes[0]
            split = float(rule[axis])
            metric = "altitude_m" if axis == "altitude_split_m" else "sightline_m"
            if metric == "sightline_m":
                need(rule.get("sightline_unknown") == "abstain",
                     "subject class %r splits on sightline but does not declare "
                     "sightline_unknown=abstain" % key)
            sides = set()
            for variant in rule["variants"]:
                need(isinstance(variant.get("when"), dict),
                     "variant in %r has no when" % key)
                need("badge" in variant,
                     "variant in %r has no badge key" % key)
                # An omitted clause list is an omission; an explicit [] is a
                # decision. Fail loud so "the ceiling was deleted" cannot read
                # as "the class exempts everything".
                for field in ("degrade", "fail"):
                    need(isinstance(variant.get(field), list),
                         "variant %r in %r must declare %s (use [] for none)"
                         % (variant.get("id"), key, field))
                bounds = (variant.get("when") or {}).get(metric)
                need(isinstance(bounds, list) and bounds,
                     "variant %r in %r has no when.%s" % (variant.get("id"),
                                                          key, metric))
                for clause in bounds:
                    need(clause.get("metric") == metric,
                         "variant %r in %r branches on %r, not %r"
                         % (variant.get("id"), key,
                            clause.get("metric"), metric))
                    for op in ("lt", "gte"):
                        if op in clause:
                            need(float(clause[op]) == split,
                                 "variant %r in %r uses %s %r but %s is %r"
                                 % (variant.get("id"), key, op,
                                    clause[op], axis, split))
                            sides.add(op)
            need(sides == {"lt", "gte"},
                 "subject class %r variants must cover <%r and >=%r, got %r"
                 % (key, split, split, sorted(sides)))
            if metric == "sightline_m":
                # The at-or-beyond branch must carry a real clause: a numeric
                # split whose far side judges nothing is the full exemption
                # wearing a distance label.
                far = [v for v in rule["variants"]
                       if any("gte" in c for c in (v.get("when") or {})[metric])]
                need(far and any(v["degrade"] or v["fail"] for v in far),
                     "subject class %r far-side variant (%s >= %r) declares no "
                     "degrade/fail clause" % (key, metric, split))
        else:
            need("badge" in rule, "subject class %r has no badge key" % key)


def air_quality_policy():
    """CL-PHYS-09: load the rules sheet (cached by path + mtime)."""
    path = air_quality_policy_path()
    try:
        stamp = path.stat().st_mtime_ns
    except OSError as exc:
        raise AirQualityPolicyError(
            "air-quality rules not readable: %s (%s)" % (path, exc)) from exc
    cached = _AIR_QUALITY_POLICY_CACHE.get(str(path))
    if cached and cached[0] == stamp:
        return cached[1]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AirQualityPolicyError(
            "air-quality rules unreadable: %s (%s)" % (path, exc)) from exc
    _validate_air_quality_policy(doc, path)
    _AIR_QUALITY_POLICY_CACHE[str(path)] = (stamp, doc)
    _AIR_QUALITY_GENRE_CACHE.clear()
    return doc


def air_quality_subject_rules():
    return air_quality_policy()["subject_classes"]


def _genre_class_table():
    """genre_template -> subject class, built from the policy (never hard-coded)."""
    path = str(air_quality_policy_path())
    table = _AIR_QUALITY_GENRE_CACHE.get(path)
    if table is None:
        table = {}
        for name, rule in air_quality_subject_rules().items():
            for genre in rule.get("genres") or ():
                table[genre] = name
        _AIR_QUALITY_GENRE_CACHE[path] = table
    return table


def subject_class_for_genre(genre):
    """The DECLARED air-quality subject class for one genre id, else None.

    CL-PHYS-10 replaces CL-PHYS-09's "undeclared genres are judged as class A"
    fallback. That fallback was the reason an erupting Kilauea hour at
    PM2.5 = 180 evaluated REQUIRED-FAIL: `volcanic_glow` declared nothing, so
    it silently inherited the long-panorama policy written for 20-100 km
    vistas and the gate vetoed the very hours the plume is brightest.

    None is the honest answer for "nobody has classified this genre": the
    caller skips the gate and publishes AIR_QUALITY_UNSPECIFIED_REASON, and
    the coverage test fails until the genre is declared. A fabricated A is a
    worse answer than an absent one — it looks like evidence.
    """
    if not genre:
        return None
    klass = _genre_class_table().get(genre)
    if klass is None:
        return None
    rule = air_quality_subject_rules().get(klass) or {}
    if rule.get("skip"):
        return None
    return klass


def contract_class_overrides():
    """opportunity_id -> subject class, declared in the policy sheet.

    CL-PHYS-10: a genre's class is a DEFAULT for its template. A contract whose
    own sightline contradicts that default declares its class here, with a
    reason, instead of carrying a policy that describes a different subject.
    The declarations are validated (known class, no skip) and a test asserts
    each one's recorded sightline really is near-field.
    """
    return air_quality_policy().get("contract_subject_classes") or {}


def air_quality_class_for(contract, opportunity_id=None):
    """The subject class ONE contract is judged under (CL-PHYS-10).

    Order, and why:
      1. an explicit per-contract declaration in the policy sheet (its
         sightline contradicts its genre's default);
      2. otherwise the genre's declared class;
      3. otherwise None -> the gate is skipped (never an inherited A).
    """
    override = contract_class_overrides().get(opportunity_id or "")
    if override:
        return override.get("class") if isinstance(override, dict) else override
    return subject_class_for_genre((contract or {}).get("genre_template"))


def contract_sightline_m(doc):
    """The recorded camera->subject distance of one opportunity, else None."""
    for relation in (doc or {}).get("observation_relations") or ():
        distance = relation.get("distance_m")
        if isinstance(distance, (int, float)) and not isinstance(distance, bool):
            return float(distance)
    return None


def air_quality_objective_class(values):
    """(class, missing_inputs): the class from the NUMBERS ONLY.

    All-of within a level, top-down. Any unavailable required input returns
    (None, [that input...]) — the caller abstains; a missing cell is never a 0
    and never a fabricated GOOD.
    """
    spec = air_quality_policy()["objective_class"]
    required = tuple(spec["requires"])
    numbers = {name: _cell_value(values, name) for name in required}
    missing = [name for name in required if numbers[name] is None]
    if missing:
        return None, missing
    for level in spec["levels"]:
        caps = level.get("max")
        if not caps:
            # The catch-all row (HEAVY_HAZE): everything above HAZY.
            return level["class"], []
        if all(numbers[name] <= float(caps[name]) for name in caps):
            return level["class"], []
    return None, []


_AQ_CLAUSE_OPS = ("gt", "gte", "lt", "lte", "eq")


def _aq_clause_matches(clause, klass, numbers):
    """One policy clause: {"class": X} or {"metric": m, "<op>": v}."""
    if not isinstance(clause, dict):
        return False
    if "class" in clause:
        return klass == clause["class"]
    metric = clause.get("metric")
    value = numbers.get(metric)
    if value is None:
        return False
    for op in _AQ_CLAUSE_OPS:
        if op in clause:
            limit = float(clause[op])
            return {"gt": value > limit, "gte": value >= limit,
                    "lt": value < limit, "lte": value <= limit,
                    "eq": value == limit}[op]
    return False


def _aq_matches_any(clauses, klass, numbers):
    return any(_aq_clause_matches(clause, klass, numbers)
               for clause in (clauses or ()))


def _aq_matches_all(clauses, klass, numbers):
    return all(_aq_clause_matches(clause, klass, numbers)
               for clause in (clauses or ()))


def _aq_variant(rule, altitude_m, sightline_m=None):
    """(variant, reason): the split branch of a subject class.

    A class without variants is its own variant. Two split axes exist, both
    declared as DATA on the rule:
      * `altitude_split_m` — CL-PHYS-09 cloud sea, branches on the CAMERA
        altitude (which air mass the camera stands in);
      * `sightline_split_m` — owner ruling 2026-12-02, class V volcanic plume,
        branches on the RECORDED camera->crater distance carried on the gate.
    An unknown value for the axis the class splits on yields (None, reason):
    abstain rather than guess which branch the subject belongs to.
    """
    variants = rule.get("variants")
    if not variants:
        return rule, None
    if isinstance(rule.get("altitude_split_m"), (int, float)):
        axis, value, reason = ("altitude_m", altitude_m,
                               AIR_QUALITY_ALTITUDE_REASON)
    else:
        axis, value, reason = ("sightline_m", sightline_m,
                               AIR_QUALITY_SIGHTLINE_REASON)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, reason
    numbers = {axis: float(value)}
    for variant in variants:
        when = (variant.get("when") or {}).get(axis) or ()
        if _aq_matches_all(when, None, numbers):
            return variant, None
    return None, reason


def air_quality_assessment(values, genre=None, subject_class=None,
                           altitude_m=None, sightline_m=None):
    """CL-PHYS-09: the ONE transparency judgement every genre goes through.

    Returns a dict:
      air_quality_class — EXTREME_CLEAR | GOOD | HAZY | HEAVY_HAZE from the
                          objective table, or None when the judgement abstained
                          (a missing input, or an unknown camera altitude for
                          a split class);
      subject_class, state ("JUDGED" | "ABSENT"), reason_code,
      degrade / fail / bonus booleans, rule_id (which altitude variant
      applied), and the published numbers (pm_2_5, dust, aod_550nm,
      visibility, altitude_m; None when unavailable).

    `genre` is what callers normally pass; `subject_class` overrides it for
    tests and for a class assignment outside the genre table.
    """
    values = values or {}
    policy = air_quality_policy()
    klass = subject_class or subject_class_for_genre(genre)
    rules = policy["subject_classes"]
    rule = rules.get(klass) if klass in rules else None
    if rule is not None and rule.get("skip"):
        rule = None
    required = tuple(policy["objective_class"]["requires"])
    numbers = {name: _cell_value(values, name) for name in required}
    numbers["visibility"] = _cell_value(values, "visibility")
    if isinstance(altitude_m, bool) or not isinstance(altitude_m, (int, float)):
        altitude_m = None
    if isinstance(sightline_m, bool) or not isinstance(sightline_m, (int, float)):
        sightline_m = None
    objective, missing = air_quality_objective_class(values)
    assessment = {
        "subject_class": klass,
        "air_quality_class": None,
        "state": AIR_QUALITY_ABSENT,
        "reason_code": AIR_QUALITY_ABSENT_REASON,
        "degrade": False,
        "fail": False,
        "bonus": False,
        "rule_id": None,
        "pm_2_5": numbers.get("pm_2_5"),
        "dust": numbers.get("dust"),
        "aod_550nm": numbers.get("aod_550nm"),
        "visibility": numbers["visibility"],
        # CL-VIS-SRC: the model leg the visibility NUMBER came from. Nothing
        # else in the document says whether 62.9 km is a real reading or a
        # clamped 24.1 km, and the client may only print the cap label for a
        # known non-best_match leg — so the marker is published beside it.
        "visibility_source": _cell_source(values, "visibility"),
        "altitude_m": altitude_m,
        "sightline_m": sightline_m,
        # Which transparency inputs were unavailable (public detail, so the UI
        # can say 資料不足 for exactly that half instead of guessing).
        "missing_inputs": missing,
        "evidence_states": {
            name: (values.get(name, {}).get("state")
                   if isinstance(values.get(name), dict) else "ABSENT")
            for name in required},
        "policy_schema": policy.get("schema"),
    }
    if rule is None:
        # CL-PHYS-10: the genre (and this contract) declare no subject class.
        # No judgement, and the reason is published explicitly — the hour is
        # NOT graded on particulate loading that its subject may produce.
        assessment["reason_code"] = AIR_QUALITY_UNSPECIFIED_REASON
        return assessment
    if objective is None:
        # Abstain: no objective class without all three inputs. Never a
        # fabricated GOOD — a "clean air" claim needs evidence.
        return assessment
    variant, split_reason = _aq_variant(rule, altitude_m, sightline_m)
    if variant is None:
        assessment["reason_code"] = split_reason
        # Name the axis that was missing, so the abstain is diagnosable.
        assessment["missing_inputs"] = [
            "sightline_m" if split_reason == AIR_QUALITY_SIGHTLINE_REASON
            else "altitude_m"]
        return assessment
    assessment["state"] = "JUDGED"
    assessment["reason_code"] = None
    assessment["air_quality_class"] = objective
    assessment["rule_id"] = variant.get("id") or klass
    assessment["fail"] = _aq_matches_any(variant.get("fail"), objective,
                                         numbers)
    assessment["degrade"] = _aq_matches_any(variant.get("degrade"), objective,
                                            numbers)
    badge = variant.get("badge")
    assessment["bonus"] = bool(
        badge
        and objective == badge.get("class")
        and _aq_matches_all(badge.get("requires"), objective, numbers))
    return assessment


def air_quality_demotes(assessment, verdict):
    """True when a judged HAZY hour must be demoted to ○ 可拍 (never a veto).

    One predicate for the hour loop and for tests: the transparency judgement
    demotes only when it actually judged, its class is HAZY (degrade, not the
    explicit FAIL), and the gate clause itself passed.
    """
    if not isinstance(assessment, dict):
        return False
    return (assessment.get("state") == "JUDGED"
            and bool(assessment.get("degrade"))
            and not bool(assessment.get("fail"))
            and verdict == "PASS")


def air_quality_hour_fields(assessment):
    """CL-PHYS-08: the per-hour air-quality fields published on an hour row.

    Four numbers plus the class (the published field names are frozen).
    `air_quality_class` is null exactly when the judgement abstained (missing
    inputs) — consumers must render 資料不足 for that hour rather than a
    default "clean".

    CL-VIS-SRC: `visibility_source` names the model leg the visibility number
    came from (`best_match` for the v2 adapter, `gfs_seamless` for a clamped
    shard value, None when the producer declared none). Frozen name too.
    """
    return {
        "air_quality_class": assessment.get("air_quality_class"),
        "pm_2_5": assessment.get("pm_2_5"),
        "dust": assessment.get("dust"),
        "aod_550nm": assessment.get("aod_550nm"),
        "visibility": assessment.get("visibility"),
        "visibility_source": assessment.get("visibility_source"),
    }


def air_quality_detail(assessment):
    """CL-PHYS-08: the evaluation detail for one hour (why, and with what)."""
    return {
        "air_quality_class": assessment.get("air_quality_class"),
        "subject_class": assessment.get("subject_class"),
        "state": assessment.get("state"),
        "reason_code": assessment.get("reason_code"),
        "degrade": bool(assessment.get("degrade")),
        "fail": bool(assessment.get("fail")),
        "bonus": bool(assessment.get("bonus")),
        "pm_2_5": assessment.get("pm_2_5"),
        "dust": assessment.get("dust"),
        "aod_550nm": assessment.get("aod_550nm"),
        "visibility": assessment.get("visibility"),
        # CL-VIS-SRC: the leg marker rides the detail too, so a reader of the
        # details hour knows whether the number is a real reading or a model
        # ceiling without cross-referencing the hour row.
        "visibility_source": assessment.get("visibility_source"),
        "missing_inputs": list(assessment.get("missing_inputs") or []),
        "labels": (AIR_QUALITY_LABELS.get(assessment.get("air_quality_class"))
                   if assessment.get("air_quality_class") else None),
    }


def air_quality_state(condition, values):
    """Derived cell for the CL-PHYS-08/09 air-quality gate condition."""
    genre = condition.get("genre_template") if isinstance(condition, dict) else None
    klass = condition.get("subject_class") if isinstance(condition, dict) else None
    altitude = condition.get("altitude_m") if isinstance(condition, dict) else None
    sightline = condition.get("sightline_m") if isinstance(condition, dict) else None
    assessment = air_quality_assessment(values, genre=genre,
                                        subject_class=klass,
                                        altitude_m=altitude,
                                        sightline_m=sightline)
    if assessment["state"] != "JUDGED":
        return {"state": "UNKNOWN", "value": None,
                "reason_code": assessment["reason_code"],
                "air_quality": assessment}
    return {"state": "AVAILABLE", "value": assessment["air_quality_class"],
            "reason_code": None, "air_quality": assessment}


def _aq_gate_notes():
    return {
        "zh-TW": "CL-PHYS-09 大氣透明度：等級是空氣的客觀屬性（PM2.5≤12/35/75、"
                 "AOD≤0.15/0.45/0.75、沙塵≤20/50/150 三項全部成立才給該級），"
                 "與題材無關；題材只決定怎麼用這個等級。A 遠距地景 HAZY 降為可拍、"
                 "HEAVY_HAZE 不宜；C1 星空 PM2.5>35 或 AOD>0.35 或沙塵>50 降級；"
                 "C2 日落／黃金時刻收緊至 40／0.50 且無低 AOD 加分；D 近距僅 "
                 "PM2.5>150 或沙塵>150 不宜；B 雲海以相機高度 800m 分界，低於 800m "
                 "只看 AOD、達 800m 起 PM2.5>35／沙塵>50 降級、>75／>150 不宜，"
                 "高度不明則不行判。有實測相機→被攝體距離 <500 m 的契約一律用 D（近景）。V 火山噴發：1 km 內氣膠就是題材本身，不判 PM2.5／AOD；1 km 以上只保留一個上限 AOD>1.0 降為可拍（不否決），相機→火山口距離不明則不行判。",
        "en": "CL-PHYS-09 atmospheric transparency: the class is an objective "
              "property of the air (PM2.5 <= 12/35/75, AOD <= 0.15/0.45/0.75, "
              "dust <= 20/50/150 — all three must hold), independent of the "
              "subject; the subject only decides how the class is used. A long "
              "sight lines: HAZY demotes, HEAVY_HAZE is not suitable. C1 night "
              "skies degrade above PM2.5 35 / AOD 0.35 / dust 50. C2 twilight "
              "tightens to 40 / 0.50 with no low-AOD bonus. D close subjects "
              "fail only above PM2.5 150 or dust 150. B cloud seas split at an "
              "800 m camera altitude: below it only AOD is judged, at or above "
              "it PM2.5 > 35 / dust > 50 degrades and > 75 / > 150 fails; an "
              "unknown altitude abstains. A contract with a recorded camera->subject "
              "distance under 500 m is always class D (near field). V volcanic "
              "plumes: within 1 km the aerosol IS the subject and is never "
              "graded; at or beyond 1 km one ceiling survives — AOD > 1.0 "
              "demotes to 可拍 and never vetoes; an unknown camera->crater "
              "distance abstains.",
        "ja": "CL-PHYS-09 大気透明度：等級は空気の客観的性質（PM2.5≤12/35/75、"
              "AOD≤0.15/0.45/0.75、ダスト≤20/50/150 の三つが全て成立した場合）で"
              "被写体に依存しない。被写体はその等級の使い方だけを決める。A 遠景は "
              "HAZY で撮影可へ降格、HEAVY_HAZE は不適。C1 星空は PM2.5>35／"
              "AOD>0.35／ダスト>50 で降格。C2 夕景は 40／0.50 に厳格化し低 AOD "
              "加点なし。D 近接は PM2.5>150 またはダスト>150 のみ不適。B 雲海は"
              "カメラ高度 800m で分岐し、800m 未満は AOD のみ、800m 以上は "
              "PM2.5>35／ダスト>50 で降格、>75／>150 で不適、高度不明は判定しない。"
              "実測のカメラ→被写体距離が 500 m 未満の契約は常に D（近景）。"
              "V 火山噴火：1 km 以内はエアロゾルが主題そのもので判定しない。"
              "1 km 以上は AOD>1.0 のみ撮影可へ降格（不適にはしない）。"
              "カメラ→火口の距離が不明なら判定しない。",
    }


def air_quality_conditions_for(doc, contract, altitude_m=None):
    """The air-quality clause(s) ONE opportunity injects (CL-PHYS-10).

    Reads the contract AND its recorded sightline, so the near-field rule and
    the undeclared-genre skip are resolved in the same place the batch run
    uses. Returns [] when the class cannot be resolved: no fabricated A.
    """
    return air_quality_gate_for(contract, altitude_m,
                                contract_sightline_m(doc),
                                (doc or {}).get("opportunity_id"))


def air_quality_gate_for(contract, altitude_m=None, sightline_m=None,
                         opportunity_id=None):
    """The CL-PHYS-08/09 gate clause, bound to THIS contract's subject class.

    CL-PHYS-09: the camera altitude is bound onto the clause for the split
    cloud-sea class (the same binding pattern as viewpoint_elevation_m), so
    the verdict judges the air mass the camera actually stands in.

    CL-PHYS-10: the class is resolved per CONTRACT (an explicit declaration
    for a near-field subject, else the genre's default). A contract whose
    class cannot be resolved injects NO gate — the assessment then publishes
    AIR_QUALITY_CLASS_UNSPECIFIED instead of a fabricated class-A verdict.
    Skipping the clause is a visible, testable decision; inheriting A was a
    silent one that vetoed eruption hours.
    """
    genre = (contract or {}).get("genre_template")
    subject_class = air_quality_class_for(contract, opportunity_id)
    if subject_class is None:
        return []
    gate = _phys_gate(AIR_QUALITY_CONDITION_ID, AIR_QUALITY_METRIC,
                      _aq_gate_notes())
    gate["subject_class"] = subject_class
    gate["genre_template"] = genre
    if isinstance(sightline_m, (int, float)) and not isinstance(sightline_m, bool):
        gate["sightline_m"] = float(sightline_m)
    if isinstance(altitude_m, (int, float)) and not isinstance(altitude_m, bool):
        gate["altitude_m"] = float(altitude_m)
    gate["cl_phys_08"] = "air_quality_class_by_subject_class"
    gate["cl_phys_09"] = "objective_class_plus_genre_application"
    return [gate]


# ---------------------------------------------------------------------------
# CL-PHYS-03 §3 — DATA COMPLETENESS FLOOR.
#
# A card with NO weather data at all (內洞瀑布: only an elevation) and a card
# with visibility 0.2 km (宇老觀景台) both carried ✓ 推薦. A recommendation is
# a claim about an hour; without usable inputs there is nothing to claim.
# Deliberate CLOSED choice (opposite of the fog gate): missing inputs FAIL —
# "no evidence" must never be silently promoted to 推薦. The fog gate abstains
# because it is a veto (a veto that cannot see is not a veto); this gate is a
# production requirement (a recommendation that cannot see is not a
# recommendation), so it closes.
# ---------------------------------------------------------------------------
DATA_FLOOR_METRIC = "data_floor"
# The core weather inputs a recommendation is judged on.
DATA_FLOOR_CORE_FIELDS = ("temperature_2m", "relative_humidity_2m",
                          "cloud_cover_low", "cloud_cover_total",
                          "wind_speed_10m", "precipitation", "visibility")
# Fewer than this many available core cells = no usable weather judgement.
DATA_FLOOR_MIN_CORE = 3
# Visibility floor for a recommendation (independent of the fog veto): a
# sub-2 km hour is never 推薦 under any contract.
DATA_FLOOR_VISIBILITY_KM = 2.0


def data_floor_state(values, fog_subject=False):
    """CL-PHYS-03 §3: usable-input floor for one hour.

    Levels: "ok" | "no_data" (zero core cells) | "thin" (< MIN_CORE) |
    "visibility_low" (raw visibility under the floor) |
    "visibility_missing" (visibility cell absent).

    `fog_subject` (misty_forest and any future fog genre) exempts the hour from
    the VISIBILITY clauses only: for a subject whose picture is fog, a 0.5 km
    hour is the subject, not a defect — the fog gate already exempts it, and a
    floor that vetoed the same hour would make the exemption unreachable. The
    FIELD-COUNT floor still applies in full: no usable weather input still means
    no recommendation, fog genre or not.
    """
    values = values or {}
    available = [name for name in DATA_FLOOR_CORE_FIELDS
                 if _cell_value(values, name) is not None]
    if not available:
        return {"state": "AVAILABLE", "value": "no_data",
                "reason_code": "NO_CORE_WEATHER_FIELDS",
                "available_fields": []}
    if len(available) < DATA_FLOOR_MIN_CORE:
        return {"state": "AVAILABLE", "value": "thin",
                "reason_code": "INSUFFICIENT_CORE_WEATHER_FIELDS",
                "available_fields": available}
    vis = _cell_value(values, "visibility")
    if fog_subject:
        # Deliberate exemption (see docstring): the visibility clause is a
        # white-wall guard, and a fog subject photographs the white wall.
        return {"state": "AVAILABLE", "value": "ok", "reason_code": None,
                "available_fields": available,
                "visibility_exempt": "fog_subject",
                "visibility_km": round(vis, 2) if vis is not None else None}
    if vis is None:
        return {"state": "AVAILABLE", "value": "visibility_missing",
                "reason_code": "VISIBILITY_UNAVAILABLE",
                "available_fields": available}
    if vis < DATA_FLOOR_VISIBILITY_KM:
        return {"state": "AVAILABLE", "value": "visibility_low",
                "reason_code": "VISIBILITY_BELOW_RECOMMEND_FLOOR",
                "available_fields": available, "visibility_km": round(vis, 2)}
    return {"state": "AVAILABLE", "value": "ok", "reason_code": None,
            "available_fields": available}


# ---------------------------------------------------------------------------
# CL-PHYS-03 §4 — SEASON + VENUE OPENING-HOURS POLICY GATES.
#
# Two owner tables live under data/v2/policy/ (NEW files; the pinned
# opportunity records are never edited):
#   subject-seasonal-windows.json  — the subject's own season window
#   venue-hours.json               — the venue's local opening hours
# Both gates are injected ONLY for subjects present in the table. A subject
# with no entry is ABSTAINED on — the gate does not exist for it. That is the
# deliberate "open" choice for unknown venue hours: we never invent a 09:00
# close for a venue whose hours nobody verified, because a fabricated window
# would veto real shoots.
# ---------------------------------------------------------------------------
SEASON_POLICY_METRIC = "season_window_policy"
VENUE_HOURS_METRIC = "venue_hours_policy"
POLICY_DIR = ROOT / "data/v2/policy"


def _load_policy(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load_subject_season_windows():
    """opportunity_id -> season window entry (MM-DD, wrap-aware)."""
    doc = _load_policy(POLICY_DIR / "subject-seasonal-windows.json")
    windows = doc.get("windows") if isinstance(doc, dict) else None
    return windows if isinstance(windows, dict) else {}


def load_venue_hours():
    """opportunity_id -> venue hours entry ({open, close} local HH:MM)."""
    doc = _load_policy(POLICY_DIR / "venue-hours.json")
    venues = doc.get("venues") if isinstance(doc, dict) else None
    return venues if isinstance(venues, dict) else {}


def season_policy_verdict(entry, local_date):
    """PASS inside the subject's own season window, FAIL outside, else UNKNOWN.

    Window endpoints are inclusive MM-DD pairs in the subject's LOCAL calendar
    and wrap across New Year (start > end), matching the CL-COND-A8 rule.
    """
    if local_date is None:
        return "UNKNOWN", "LOCAL_DATE_UNAVAILABLE"
    if not isinstance(entry, dict):
        return "UNKNOWN", "SEASON_POLICY_UNAVAILABLE"
    window = {"start": entry.get("start"), "end": entry.get("end")}
    if not (isinstance(window["start"], str) and isinstance(window["end"], str)
            and len(window["start"]) == 5 and len(window["end"]) == 5):
        return "UNKNOWN", "SEASON_POLICY_MALFORMED"
    md = local_date.isoformat()[5:]
    inside = _mmdd_inside(md, window)
    return (("PASS", f"SEASON_WINDOW_OPEN({window['start']}~{window['end']})")
            if inside else
            ("FAIL", f"SEASON_WINDOW_CLOSED({md} outside "
                     f"{window['start']}~{window['end']})"))


def venue_hours_verdict(entry, local_start_min):
    """PASS when the hour bucket starts inside [open, close); FAIL outside.

    Unknown hours abstain at gate-injection time (no entry -> no gate), never
    here. A malformed entry (missing token, overnight close <= open) is
    UNKNOWN — an unreadable window must not veto a shoot.
    """
    if local_start_min is None:
        return "UNKNOWN", "LOCAL_TIME_UNAVAILABLE"
    if not isinstance(entry, dict):
        return "UNKNOWN", "VENUE_HOURS_UNAVAILABLE"

    def _minutes(token):
        if not isinstance(token, str) or ":" not in token:
            return None
        hh, mm = token.split(":", 1)
        try:
            return int(hh) * 60 + int(mm)
        except ValueError:
            return None

    open_min = _minutes(entry.get("open"))
    close_min = _minutes(entry.get("close"))
    if open_min is None or close_min is None:
        return "UNKNOWN", "VENUE_HOURS_MALFORMED"
    if not (0 <= open_min < close_min <= 1440):
        return "UNKNOWN", "VENUE_HOURS_MALFORMED"
    ok = open_min <= local_start_min < close_min
    return (("PASS", f"VENUE_OPEN({entry['open']}-{entry['close']})")
            if ok else
            ("FAIL", f"VENUE_CLOSED({entry['open']}-{entry['close']})"))


# CL-PHYS-03 gate metrics join the single phys-gate implementation so
# condition_verdict/condition_value route them through one predicate each.
PHYS_GATE_METRICS = PHYS_GATE_METRICS + (FOG_VISIBILITY_METRIC, DATA_FLOOR_METRIC,
                                         SEASON_POLICY_METRIC, VENUE_HOURS_METRIC)

FOG_VISIBILITY_GATE = _phys_gate(
    "EVALGATE-fog-visibility", FOG_VISIBILITY_METRIC, {
        "zh-TW": "CL-PHYS-03 評估層能見度硬擋（全題材，專拍霧的 misty_forest 除外）："
                 "原始能見度 <2 km 即濃霧、不得推薦；能見度 <10 km 且低雲 ≥90% "
                 "視為白牆（雲幕貼地）。能見度 <5 km 時時段降級為可拍、不得為推薦。"
                 "此閘門對每個題材注入，不寫入業主契約。",
        "en": "CL-PHYS-03 evaluation-layer visibility gate (all subjects except the "
              "dedicated fog genre misty_forest): raw visibility < 2 km is 濃霧 and "
              "can never be recommended; visibility < 10 km with low cloud >= 90% "
              "is a white wall (deck at ground level); visibility < 5 km caps the "
              "hour below recommend (shootable haze). Injected for every "
              "opportunity, never written into the owner contract.",
        "ja": "CL-PHYS-03 評価層の視程ゲート（霧専門の misty_forest を除く全題材）："
              "生の視程<2kmは濃霧で推奨不可、視程<10kmかつ低雲≥90%は白壁、視程<5kmは"
              "推奨未満に上限。契約には書き込まない。",
    })
DATA_FLOOR_GATE = _phys_gate(
    "EVALGATE-data-floor", DATA_FLOOR_METRIC, {
        "zh-TW": "CL-PHYS-03 資料底線：一小時若沒有可用天氣輸入（核心欄位少於 3 項）、"
                 "或缺能見度、或能見度 <2 km，一律不得成為 ✓ 推薦（顯示資料不足）。"
                 "刻意選擇關閉（fail closed）：推薦是對該小時的斷言，沒有輸入就沒有斷言。"
                 "惟專拍霧的題材（misty_forest）不受能見度條款拘束：對它而言 0.5 km "
                 "就是畫面本身；但核心欄位數底線仍完整適用。",
        "en": "CL-PHYS-03 data floor: an hour with no usable weather input (fewer "
              "than 3 core fields), no visibility cell, or visibility < 2 km is "
              "never ✓ recommend. Deliberate CLOSED choice: a recommendation is a "
              "claim about the hour, and a claim without inputs is not a claim. "
              "Dedicated fog subjects (misty_forest) are exempt from the VISIBILITY "
              "clauses only — for them 0.5 km is the subject, not a defect — while "
              "the core-FIELD-COUNT floor applies in full.",
        "ja": "CL-PHYS-03 データ下限：中核項目3未満・視程欠測・視程<2kmの時間は推奨不可。"
              "霧専門の題材（misty_forest）は視程条項のみ免除（0.5kmが絵そのもの）。"
              "中核項目数の下限は完全に適用する。",
    })


def policy_gates_for(opportunity_id, season_windows, venue_hours):
    """CL-PHYS-03 §4: inject the season / venue gates the owner tables cover.

    A subject absent from a table gets no gate at all (abstain) — an unknown
    venue window is never invented, and a subject whose season nobody recorded
    keeps its contract semantics unchanged.
    """
    gates = []
    season = (season_windows or {}).get(opportunity_id)
    if isinstance(season, dict) and season.get("start") and season.get("end"):
        gate = _phys_gate("EVALGATE-season-window", SEASON_POLICY_METRIC, {
            "zh-TW": ("CL-PHYS-03 季窗閘門：本題材自身季節窗為 "
                      f"{season['start']}~{season['end']}，窗外時段一律不得推薦。"),
            "en": ("CL-PHYS-03 season gate: this subject's own window is "
                   f"{season['start']}~{season['end']}; hours outside it are "
                   "never recommended."),
            "ja": ("CL-PHYS-03 季節ゲート：本題材の窓は "
                   f"{season['start']}~{season['end']}、窓外は推奨しない。"),
        })
        gate["policy_entry"] = dict(season)
        gates.append(gate)
    venue = (venue_hours or {}).get(opportunity_id)
    if isinstance(venue, dict) and venue.get("open") and venue.get("close"):
        gate = _phys_gate("EVALGATE-venue-hours", VENUE_HOURS_METRIC, {
            "zh-TW": (f"CL-PHYS-03 開放時間閘門：場地開放 {venue['open']}–"
                      f"{venue['close']}（當地時間），時段起點不在開放區間內一律"
                      "不得推薦。未登錄開放時間的場地不注入此閘門（不臆測）。"),
            "en": (f"CL-PHYS-03 venue-hours gate: the venue opens {venue['open']}–"
                   f"{venue['close']} local; an hour bucket starting outside that "
                   "window is never recommended. Venues with no verified hours "
                   "get no gate at all (never invented)."),
            "ja": (f"CL-PHYS-03 開館時間ゲート：{venue['open']}–{venue['close']}"
                   "（現地時間）の外は推奨しない。未登録の施設には適用しない。"),
        })
        gate["policy_entry"] = dict(venue)
        gates.append(gate)
    return gates


# ---------------------------------------------------------------------------
# CL-PHYS-04 — DAYLIGHT GATE FOR DAYTIME-ONLY SUBJECTS.
#
# Defect: a subject whose subject-matter is only readable in daylight was
# recommended straight through the night. tw-151-P01 (內洞三層瀑布, waterfall)
# published good_hours 16:35–23:00 on 2026-11-28 and 00:00–06:00 on 11-29 —
# sunset at that latitude/date is ~17:05 local, so every one of those hours
# after 17:00 is pitch black. The cause is structural, not local: the
# waterfall template deliberately says "light is not gated" (soft overcast is
# fine for a waterfall) and no evaluation-layer gate asked whether the sun was
# UP. Weather-only thresholds cannot answer that question, so the gate lives
# here, once, as a pure solar-geometry predicate over the judged hour bucket.
#
# THE PREDICATE (single source): `solar_altitude_deg` reads the existing
# models-v2 solar contract (`_solar_altitude_deg`) for the place coordinate and
# the hour bucket's UTC instant; `daylight_hour_state` turns that into a
# derived cell. Owner ruling (CL-PHYS-04, 2026-11-28): the floor is CIVIL
# TWILIGHT, altitude >= -6 deg — right after sunset the sky still carries
# usable soft light, so a hard 0 deg cut would kill the last usable minutes.
# Only altitude < -6 deg ("dark") fails; altitude >= -6 deg leaves the hour to
# the weather conditions exactly as today. Nothing about weather, thresholds
# or scores changes: the gate adds a REQUIRED verdict beside them.
#
# WHERE THE HOUR IS JUDGED: at the hour bucket's START instant, exactly like
# the venue-hours gate ([open, close) judges the bucket start). This is the
# ticket's stated instant ("place lat/lon + the hour's UTC instant") and it
# keeps the two clock gates consistent; a bucket whose start is above the
# horizon but whose end is not (e.g. 17:00 with a 17:05 sunset) is still
# daylight at the judged instant. Sub-hour sampling (astro_hourly's
# `daylight_window`, all samples > 0) is a DIFFERENT, stricter reading used by
# access-closing contracts; it is not duplicated here.
#
# MISSING GEOMETRY: a coordinate-less opportunity never reaches this gate at
# all (the batch runner skips it as NO_VERIFIED_GEOMETRY, so it publishes no
# hours). If the altitude cannot be computed for an hour that DOES have
# coordinates, the gate returns UNKNOWN — under REQUIRED semantics that makes
# the hour NOT_EVALUABLE, i.e. it is never published as a good hour. Fail-open
# (treating an uncomputable altitude as daylight) would re-open exactly the
# defect this ticket closes, so the choice is deliberately the conservative
# one and it is named in the reason code (SOLAR_ALTITUDE_UNAVAILABLE).
#
# GENRE SET. The subject must be photographable only in daylight. Daytime-only
# (gated):
#   waterfall          — the flow/soft-light subject; the picture is water and
#                        rock, unreadable at night (the ticket's own case).
#   seasonal_plant     — flowers/foliage colour; colour is a daylight signal.
#   mountain_view      — the mountain is the subject; a silhouette at 23:00 is
#                        not the subject the genre claims.
#   geological_landform— rock strata/form; needs surface light to be legible.
#   misty_forest       — the fog and the trees are the picture; the genre's own
#                        soft_light_window already requires civil light, and
#                        the daylight gate states the stronger baseline.
#   reflection         — the reflected scene must itself be lit; a dark mirror
#                        of a dark sky is not a reflection subject.
#   overlook           — panoramic view from height; the view must be visible.
#   overcast_soft      — "a continuous deck diffusing direct sun into one
#                        giant softbox": the genre IS diffuse daylight; at
#                        night there is no sun to diffuse.
#   snow_scene         — ground snow + form; readable only with light on it.
# NOT gated (night / dusk subjects, or already light-windowed):
#   night_sky, star_trails, moonlit_scene, city_night, blue_hour_city,
#   aurora, sunset, sunrise, golden_hour, alpenglow, firefly, blue_tears,
#   snow_ice_night, volcanic_glow, cloud_sea, general.
#   cloud_sea and general already carry a REQUIRED light_window condition
#   (civil light, sun > -6 deg), so a second gate would duplicate an owner
#   window; alpenglow/sunset/sunrise/golden_hour/blue_hour_city are themselves
#   light-window genres; the rest are night subjects by definition.
# RESIDUAL — THIS LIST IS NOT EXHAUSTIVE OF THE CATALOGUE. Three genre values
# appear in the shipped opportunity set but have NO template document under
# data/v2/templates: `drift_ice`, `snow_ice` and `tidal` (11 opportunities
# across them at the time of writing: 1 drift_ice, 6 snow_ice, 4 tidal). They
# are UNGATED by design, not by oversight: their subjects are not modelled
# here, and asserting "this subject is only photographable in daylight" for an
# unmodelled genre would invent a physics claim beyond this ticket. A future
# reader must therefore NOT read DAYLIGHT_ONLY_GENRES as "every genre whose
# subject needs light" — it is exactly the nine genres enumerated above.
# Adding one of the three later is a template + ticket decision, and it must
# come with the corresponding DAYLIGHT_ONLY_GENRES edit and test.
# ---------------------------------------------------------------------------
DAYLIGHT_GATE_METRIC = "daylight_subject_window"

DAYLIGHT_ONLY_GENRES = frozenset({
    "waterfall", "seasonal_plant", "mountain_view", "geological_landform",
    "misty_forest", "reflection", "overlook", "overcast_soft", "snow_scene",
})

# Documented only: genres whose subject IS the night/dusk light. They must
# never be gated, and daylight_gates_for cannot reach them because the two
# sets are disjoint (asserted by the regression test).
NIGHT_OR_LIGHT_WINDOW_GENRES = frozenset({
    "night_sky", "star_trails", "moonlit_scene", "city_night", "blue_hour_city",
    "aurora", "sunset", "sunrise", "golden_hour", "alpenglow", "firefly",
    "blue_tears", "snow_ice_night", "volcanic_glow", "cloud_sea", "general",
})

DAYLIGHT_MIN_ALTITUDE_DEG = -6.0  # civil twilight floor (owner ruling, CL-PHYS-04)


def solar_altitude_deg(dt_utc, lat, lon):
    """CL-PHYS-04: THE solar-altitude read of the daylight gate.

    Returns degrees (float) or None when it cannot be computed (missing /
    non-numeric coordinate, non-datetime instant, or a solver error). None is
    reported as UNKNOWN by daylight_hour_state — never as daylight.
    """
    if (not isinstance(lat, (int, float)) or isinstance(lat, bool)
            or not isinstance(lon, (int, float)) or isinstance(lon, bool)
            or not isinstance(dt_utc, datetime)):
        return None
    try:
        altitude = float(_solar_altitude_deg(dt_utc, lat, lon))
    except (TypeError, ValueError, OverflowError):
        return None
    if altitude != altitude or altitude in (float("inf"), float("-inf")):
        return None
    return altitude


def daylight_hour_state(dt_utc, lat, lon):
    """CL-PHYS-04: derived daylight cell for one hour bucket.

    value "daylight" (altitude >= -6 deg, civil twilight or brighter) or
    "dark" (altitude < -6 deg); state UNKNOWN when the altitude cannot be
    computed. ONE implementation for every daytime-only genre — no per-genre
    branches.
    """
    altitude = solar_altitude_deg(dt_utc, lat, lon)
    if altitude is None:
        return {"state": "UNKNOWN", "value": None,
                "reason_code": "SOLAR_ALTITUDE_UNAVAILABLE"}
    return {"state": "AVAILABLE",
            "value": ("dark" if altitude < DAYLIGHT_MIN_ALTITUDE_DEG
                      else "daylight"),
            "sun_altitude_deg": round(altitude, 2)}


DAYLIGHT_GATE = dict(_phys_gate(
    "EVALGATE-daylight-only", DAYLIGHT_GATE_METRIC, {
        "zh-TW": "CL-PHYS-04 評估層日照閘門（僅白天題材）：以地點座標與該小時桶的"
                 "UTC 時刻計算太陽仰角；仰角 < -6°（民用暮光結束、畫面已不可讀）即"
                 "不合格，仰角 ≥ -6°（民用暮光或更亮）則由天氣條件決定，"
                 "與現行完全相同。瀑布、花卉、山景、地質地形、霧林、倒影、展望、"
                 "陰天柔光、雪景等題材在夜間沒有可讀畫面，因此不得成為推薦時段。"
                 "不改變任何天氣門檻或分數；座標缺失的地點不會進入評估，仰角無法"
                 "計算的小時標記為資料不足（不推薦），不因此放行。",
        "en": "CL-PHYS-04 evaluation-layer daylight gate (daytime-only subjects): "
              "the solar altitude is computed from the place coordinate and the "
              "hour bucket's UTC instant; altitude < -6 deg (past civil "
              "twilight, when the picture is no longer readable) fails the "
              "hour, while altitude >= -6 deg (civil twilight or brighter) "
              "leaves the hour to the weather conditions exactly as before. "
              "Waterfall, seasonal plant, mountain view, geological landform, "
              "misty forest, reflection, overlook, overcast soft light and "
              "snow-scene subjects have no readable picture at night, so they "
              "can never be a recommended hour. No weather threshold or score "
              "changes; a place without verified geometry is never evaluated, "
              "and an hour whose altitude cannot be computed is UNKNOWN (not "
              "recommended), never passed open.",
        "ja": "CL-PHYS-04 評価層の日照ゲート（昼間専用題材）：地点座標と時間バケツ"
              "のUTC時刻から太陽高度を計算し、高度<-6°（市民薄明を過ぎ画面が"
              "読めない）は不合格、高度≥-6°（市民薄明以上）は天気条件が従来どおり"
              "判定する。滝・花・山景・地質地形・霧林・反射・展望・曇天柔光・雪景"
              "は夜間に読める画面がないため推奨时段にならない。天気閾値とスコアは"
              "不変。座標のない地点は評価されず、高度を計算できない時間はUNKNOWN"
              "（推奨しない）で、開いたままにはしない。",
    }), domain="ASTRONOMY")


def daylight_gates_for(contract):
    """CL-PHYS-04: inject the daylight gate for a daytime-only genre.

    Nothing else changes: the gate is evaluation-layer only and is never
    written into the owner contract (contract_sha256 stays over the owner
    contract, exactly like the CL-PHYS-02/03 gates).
    """
    if contract.get("genre_template") not in DAYLIGHT_ONLY_GENRES:
        return []
    return [dict(DAYLIGHT_GATE)]


# The daylight metric joins the single phys-gate implementation so
# condition_verdict / condition_value route it through one predicate.
PHYS_GATE_METRICS = PHYS_GATE_METRICS + (DAYLIGHT_GATE_METRIC,)

# CL-PHYS-08: the transparency metric joins the SAME single implementation —
# one predicate, one table, every genre.
PHYS_GATE_METRICS = PHYS_GATE_METRICS + (AIR_QUALITY_METRIC,)


# ---------------------------------------------------------------------------
# CL-PHYS-05 — GROUND-URBAN CLOUD METRIC RE-GATE + MARGINAL (○ 可拍) BAND.
#
# Defect (tw-179-P01 台北101, 2026-11-28 18:00–22:00): the city_night contract
# gated on cloud_cover_TOTAL <= 30. The measured cells for a perfectly
# shootable night were low cloud 0 %, mid cloud 0 %, HIGH cloud (cirrus) 95 %,
# visibility 31 km — the camera showed Taipei 101 crisply, and the evaluator
# scored the whole night 不宜 on the total-cloud clause alone.
#
# Owner ruling: a subject judged FROM THE GROUND (city lights, skyline,
# street) is hidden by LOW cloud, never by cirrus. High cloud must not gate at
# all; mid cloud is an advisory weight, never a veto. So for the ground-urban
# genres the REQUIRED total-cloud clause is replaced by the SAME-shaped
# REQUIRED low-cloud clause, and the "kept unchanged" visibility <= 10/lt rain
# thresholds stay as written.
#
# Two parts, both evaluation-layer only (no contract edit, contract_sha256
# stays over the owner contract, exactly like the CL-PHYS-02/03/04 gates):
#
# 1. RE-GATE. cloud_cover_total loses its REQUIRED role (QUALITY = advisory
#    weight) and a REQUIRED cloud_cover_low <= 30 clause takes its place when
#    the contract has no low-cloud clause of its own. A REQUIRED
#    cloud_cover_mid advisory MAY count but can never veto (QUALITY).
#
# 2. MARGINAL BAND. A near miss must not collapse to zero. A REQUIRED FAIL
#    whose raw value still sits inside the condition's declared marginal band
#    (low cloud 31–50 %, visibility 6–9.9 km) leaves the hour
#    GUIDANCE_SATISFIED — shootable, ○ 可拍 — instead of UNFAVORABLE. This is
#    the SAME ladder the rest of the product uses (recommend ✓ / good ○ /
#    marginal ✗): the hour keeps its publishable window and the QUALITY tier
#    ceiling drops from recommend to good, exactly like the CL-PHYS-03 haze
#    cap. There is no fourth hour status: a marginal hour is a satisfied hour
#    whose advisory band is naming itself.
# ---------------------------------------------------------------------------
GROUND_URBAN_GENRES = frozenset({"city_night", "blue_hour_city"})
GROUND_URBAN_TOTAL_CLOUD_METRIC = "cloud_cover_total"
GROUND_URBAN_LOW_CLOUD_METRIC = "cloud_cover_low"
GROUND_URBAN_MID_CLOUD_METRIC = "cloud_cover_mid"
# The owner contract's own thresholds (unchanged as gates).
GROUND_URBAN_LOW_CLOUD_MAX = 30.0          # REQUIRED low cloud > 30 % fails
GROUND_URBAN_LOW_CLOUD_MARGINAL_MAX = 50.0  # 31–50 % is ○ 可拍, not 不宜
GROUND_URBAN_MID_CLOUD_ADVISORY_MAX = 60.0  # advisory note only, never a veto
GROUND_URBAN_VISIBILITY_MARGINAL_MIN = 6.0  # 6–9.9 km is ○ 可拍, not 不宜

# Declared marginal bands, keyed by (genre, metric, operator, threshold).
#
# The key carries the clause's OWN semantics, not just its metric. A band is
# a statement about ONE requirement — "low cloud must be <= 30 %, and 31–50 %
# is a near miss" — so it may only ever be applied to that requirement:
#   * a clause demanding MORE cloud (`cloud_cover_low gte 60`, a cloud deck)
#     has no band: 0 % low cloud is the opposite of a near miss, not a miss;
#   * an `lte` clause with a different threshold (tw-001-P04 pins its own
#     `cloud_cover_low lte 40`) has no band either: it is a per-spot override
#     whose pass/fail line is the contract's, and the evaluator must not
#     silently grade it against the template's 30 %.
# Keying on (genre, metric) alone graded both of those through the `lte 50`
# band and published a cloudless sky at a cloud-deck spot as ○ 可拍.
MARGINAL_BANDS = {
    ("city_night", GROUND_URBAN_LOW_CLOUD_METRIC, "lte", 30.0):
        {"operator": "lte", "limit": GROUND_URBAN_LOW_CLOUD_MARGINAL_MAX},
    ("city_night", "visibility", "gte", 10.0):
        {"operator": "gte", "limit": GROUND_URBAN_VISIBILITY_MARGINAL_MIN},
    ("blue_hour_city", GROUND_URBAN_LOW_CLOUD_METRIC, "lte", 30.0):
        {"operator": "lte", "limit": GROUND_URBAN_LOW_CLOUD_MARGINAL_MAX},
}


# ---------------------------------------------------------------------------
# CL-PHYS-06 — WATERFALL: FLOW IS A CATEGORY (NEVER A VETO), GOLDEN HOUR IS
# ADVISORY.
#
# Defect (tw-151 內洞國家森林遊樂區, real 459-place run): the waterfall contract
# vetoed EVERY evaluated hour of a 19-hour window on
#   * river_flow_state = low  (REQUIRED, FAIL every hour) — derived from a <5 mm
#     trailing-72h precipitation sum, and
#   * golden_hour_window = unsatisfied (REQUIRED, FAIL except 16:35–17:00).
# 內洞 is a spring-fed stream that runs all year; a dry November thins the
# water, it does not stop the fall. Gating flow on rainfall is the same class
# of error as gating a city night on cirrus (CL-PHYS-05).
#
# Owner ruling (CL-PHYS-06), implemented through the EXISTING CL-PHYS-05
# marginal machinery — no second state machine:
#   * river_flow_state `low`  -> ○ 可拍 (marginal: thin water, the fall runs);
#     `mid` / `high` -> ✓ 推薦 (unchanged: they already PASS);
#     only an explicit dry/closed level, if one ever exists, may exclude.
#   * golden_hour_window stops being REQUIRED for waterfall: waterfalls prefer
#     soft diffuse light, and the hard golden gate left 內洞 only 16:35–17:00.
#     It is DEMOTED to QUALITY (advisory bonus), not dropped: the clause still
#     says something true and useful about the hour, and keeping the metric
#     keeps the CL-DATA-31 precise sub-hour stamp and the CL-DATA-56
#     pass_hours row honest.
#   * the REQUIRED gates stay daylight_subject_window (sun >= -6 deg, deep
#     night hard-blocked) and venue_hours_policy.
#
# river_flow_state is CATEGORICAL (`value` is a level string, operator "none",
# threshold None), so the numeric (genre, metric, operator, threshold) band key
# cannot express it; CATEGORICAL_MARGINAL_BANDS is the explicit categorical
# extension of the same ONE band table, and a band there is only honoured when
# the clause itself carries the categorical shape.
WATERFALL_GENRE = "waterfall"
WATERFALL_FLOW_METRIC = "river_flow_state"
WATERFALL_GOLDEN_HOUR_METRIC = "golden_hour_window"
# The only flow level a waterfall may call ○ 可拍 instead of 不宜.
WATERFALL_FLOW_MARGINAL_LEVELS = ("low",)

# Categorical bands, keyed by (genre, metric): the clause must be an
# operator-"none"/threshold-None categorical requirement, and ONLY the listed
# levels are banded. A clause that excludes `mid`/`high` for some other reason
# (e.g. `eq`/`neq` against a level) has a different shape and gets no band.
CATEGORICAL_MARGINAL_BANDS = {
    (WATERFALL_GENRE, WATERFALL_FLOW_METRIC): {
        "operator": "none",
        "threshold": None,
        "values": WATERFALL_FLOW_MARGINAL_LEVELS,
    },
}


def _band_number(value):
    """A comparable float for a threshold/limit, or None when not numeric."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _band_level_values(band):
    """The categorical level list of a band, or None for a numeric band."""
    values = (band or {}).get("values")
    if isinstance(values, (list, tuple)) and values:
        return tuple(v for v in values if isinstance(v, str))
    return None


def marginal_band_for(genre, metric, operator, threshold, condition=None):
    """The declared marginal band for ONE clause, or None.

    The clause must match the band's semantics exactly — (genre, metric,
    operator, threshold) — otherwise there is no band and the clause keeps its
    own verdict. A condition-level `marginal_band` declaration wins over the
    genre table (it is what a future contract import carries) but is likewise
    only honoured when its operator agrees with the clause it sits on; a
    declaration that contradicts its own clause (e.g. an `lte` band on a `gte`
    requirement) is ignored rather than applied, so no band can ever land on a
    clause it was not written for.
    """
    declared = (condition or {}).get("marginal_band")
    if isinstance(declared, dict):
        if _band_number(declared.get("limit")) is not None:
            declared_operator = declared.get("operator")
            declared_threshold = declared.get("threshold")
            operator_matches = (declared_operator is None
                                or declared_operator == operator)
            threshold_matches = (
                declared_threshold is None
                or _band_number(declared_threshold) == _band_number(threshold))
            return declared if operator_matches and threshold_matches else None
        # CL-PHYS-06: a CATEGORICAL declaration ({"operator": "none",
        # "values": [...]}) is only honoured on a clause that is itself
        # categorical — operator "none" and no threshold — so a declared band
        # can never land on a numeric or level-equality clause.
        levels = _band_level_values(declared)
        if levels is not None:
            if (operator in (None, "none") and threshold is None
                    and declared.get("threshold") is None):
                return {"operator": "none", "threshold": None,
                        "values": levels}
            return None
        return None
    key_threshold = _band_number(threshold)
    if key_threshold is not None:
        return MARGINAL_BANDS.get((genre, metric, operator, key_threshold))
    # CL-PHYS-06: no numeric threshold (categorical level metric) — the
    # categorical table is the explicit extension of this ONE band lookup.
    # A clause whose operator/threshold is not the categorical shape gets
    # nothing, so no band can land on a clause it was not written for.
    if operator not in (None, "none") or threshold is not None:
        return None
    return CATEGORICAL_MARGINAL_BANDS.get((genre, metric))


def _ground_urban_condition(cond_id, metric, operator, threshold, role, notes):
    return {
        "id": cond_id,
        "role": role,
        "domain": "WEATHER",
        "evaluation_mode": "GUIDANCE",
        "capability": "CONDITIONS",
        "metric": metric,
        "operator": operator,
        "threshold": threshold,
        "condition_tier": "MAIN" if role == "REQUIRED" else "MODIFIER",
        "unknown_policy": "propagate_unknown",
        "threshold_source": "formula_derived",
        "calibration_status": "provisional",
        "claim_refs": [],
        "notes_i18n": notes,
        "cl_phys_05": "ground_urban_cloud_regate",
    }


def regate_ground_urban_cloud(conditions, contract):
    """CL-PHYS-05 §1: judge ground-urban subjects on LOW cloud.

    For city_night / blue_hour_city:
      * every REQUIRED cloud_cover_total clause becomes QUALITY (advisory
        weight) — cirrus is not a veto for a subject lit from the ground;
      * a REQUIRED cloud_cover_low <= 30 clause joins the set unless the
        contract already carries a low-cloud clause of its own (a contract
        that deliberately wants a deck, e.g. the cloud-sea copies filed under
        blue_hour_city, must never be handed a contradictory `<= 30`);
        that clause is then judged by ITSELF — no marginal band, no demotion —
        because the band table is keyed on (genre, metric, operator,
        threshold) and holds nothing for a `cloud_cover_low gte 60` demand;
      * a QUALITY cloud_cover_mid <= 60 advisory joins when no mid-cloud
        clause exists: mid cloud is a scoring weight / advisory note.

    Evaluation-layer only: the owner contract (and its sha) is untouched.
    """
    genre = contract.get("genre_template")
    if genre not in GROUND_URBAN_GENRES:
        return conditions
    out = []
    has_low = False
    has_mid = False
    for condition in conditions:
        metric = condition.get("metric")
        if metric == GROUND_URBAN_LOW_CLOUD_METRIC:
            has_low = True
        if metric == GROUND_URBAN_MID_CLOUD_METRIC:
            has_mid = True
        if (metric == GROUND_URBAN_TOTAL_CLOUD_METRIC
                and condition.get("role") == "REQUIRED"):
            condition = dict(
                condition, role="QUALITY", condition_tier="MODIFIER",
                cl_phys_05="total_cloud_is_advisory_for_ground_subjects")
        out.append(condition)
    if not has_low:
        out.append(_ground_urban_condition(
            f"EVALGATE-{genre}-low-cloud", GROUND_URBAN_LOW_CLOUD_METRIC,
            "lte", GROUND_URBAN_LOW_CLOUD_MAX, "REQUIRED", {
                "zh-TW": "低雲 ≤30%（CL-PHYS-05 owner 裁決）：城市燈火／天際線"
                         "由地面判讀，遮住主體的是低雲，不是高空捲雲；"
                         "31–50% 為可拍（○），>50% 不宜。",
                "en": "Low cloud <= 30% (CL-PHYS-05 owner ruling): a subject "
                      "judged from the ground is hidden by low cloud, never "
                      "by high cirrus; 31-50% is shootable (o), >50% is not.",
                "ja": "下層雲≤30%（CL-PHYS-05 オーナー裁定）：地上から見る"
                      "被写体を隠すのは下層雲であり、上空の巻雲ではない。"
                      "31–50%は撮影可（○）、50%超は不適。",
            }))
    if not has_mid:
        out.append(_ground_urban_condition(
            f"EVALGATE-{genre}-mid-cloud-advisory", GROUND_URBAN_MID_CLOUD_METRIC,
            "lte", GROUND_URBAN_MID_CLOUD_ADVISORY_MAX, "QUALITY", {
                "zh-TW": "中雲 ≤60% 僅為加分項（CL-PHYS-05）：中雲會柔化燈火"
                         "層次，降低評分但不否決任何時段。",
                "en": "Mid cloud <= 60% is a bonus only (CL-PHYS-05): mid "
                      "cloud softens the light layers and lowers the score, "
                      "but never vetoes an hour.",
                "ja": "中層雲≤60%は加点のみ（CL-PHYS-05）：中層雲は灯りの層を"
                      "柔らかくし評価を下げるが、時間帯を否決しない。",
            }))
    return out


def regate_waterfall_flow(conditions, contract):
    """CL-PHYS-06 §2: golden hour is advisory for a waterfall, never a gate.

    The pinned waterfall contracts (and any legacy copy of the template) may
    carry `golden_hour_window` as REQUIRED; a REQUIRED solar window vetoed
    every hour outside it — for 內洞 that was 16:35–17:00 and nothing else.
    The owner's physics: waterfalls prefer soft diffuse light, and a hard
    golden gate is the wrong requirement for them. Every REQUIRED
    golden_hour_window clause becomes QUALITY (BONUS) for this genre only.

    `river_flow_state` keeps its REQUIRED role on purpose: it is still the
    subject's main criterion, it is merely banded (○ 可拍 at `low`) by the
    categorical marginal band — a demotion would lose that distinction.

    Evaluation-layer only: the owner contract (and its sha) is untouched.
    """
    genre = contract.get("genre_template")
    if genre != WATERFALL_GENRE:
        return conditions
    out = []
    for condition in conditions:
        if (condition.get("metric") == WATERFALL_GOLDEN_HOUR_METRIC
                and condition.get("role") == "REQUIRED"):
            condition = dict(
                condition, role="QUALITY", condition_tier="BONUS",
                cl_phys_06="golden_hour_is_advisory_for_waterfalls")
        out.append(condition)
    return out


def marginal_condition_ids(conditions, verdicts, values, genre):
    """CL-PHYS-05 §2: REQUIRED FAILs that sit inside their marginal band.

    A near miss is not a failure. Returned ids stay in `verdicts` as FAIL (the
    clause really did not pass) but hour_status() is told not to gate on them;
    the caller then publishes the hour as ○ 可拍.

    The band is looked up by the clause's OWN (genre, metric, operator,
    threshold): a clause that demands MORE cloud, or an `lte` clause with a
    threshold other than the one the band was declared for, has no band and
    keeps its verdict. A contract's own low-cloud clause is therefore never
    re-graded by a band written for the template's `lte 30` clause.
    """
    inside = set()
    for condition in conditions:
        if condition.get("role") != "REQUIRED":
            continue
        cid = condition.get("id")
        if verdicts.get(cid) != "FAIL":
            continue
        operator = condition.get("operator")
        band = marginal_band_for(genre, condition.get("metric"), operator,
                                 condition.get("threshold"), condition)
        if not band:
            continue
        band_levels = _band_level_values(band)
        if band_levels is not None:
            # CL-PHYS-06: categorical band — the raw level string must be one
            # of the listed near-miss levels (waterfall flow `low`). `mid`,
            # `high` and any future explicit dry/closed level are NOT banded:
            # they keep their own verdict (PASS or FAIL).
            raw = _cell_raw_value(values, condition.get("metric"))
            if isinstance(raw, str) and raw in band_levels:
                inside.add(cid)
            continue
        value = _cell_value(values, condition.get("metric"))
        if value is None:
            continue
        limit = band.get("limit")
        if not isinstance(limit, (int, float)) or isinstance(limit, bool):
            continue
        band_operator = band.get("operator") or operator
        if (band_operator == "lte" and value <= float(limit)) or \
                (band_operator == "gte" and value >= float(limit)):
            inside.add(cid)
    return inside



# CL-PHYS-03 §5 — NIGHT WINDOWS (data half only; the display collapse is
# CL-UI-45 and lives outside this package).
#
# Night subjects were being flattened into one generic 非建議 bucket, so the
# 00:00–04:00 deep-night window (Milky Way / deep sky), the 18:00 blue-hour
# window and the 22:00–23:00 city-night window carried no reason code of their
# own. The data side now names the window each night hour legitimately sits in
# so the UI can label it instead of collapsing it. Presentation is NOT changed
# here (assets/** is out of scope).
NIGHT_WINDOW_GENRES = frozenset({
    "night_sky", "city_night", "blue_hour_city", "moonlit_scene",
    "star_trails", "blue_tears", "firefly", "snow_ice_night",
})
NIGHT_DEEP_HOURS = (0, 1, 2, 3)        # 00:00–04:00 deep night / Milky Way
NIGHT_EVENING_HOURS = (18, 19, 20, 21)  # 18:00 blue hour → evening city night
NIGHT_CITY_HOURS = (22, 23)             # 22:00–23:00 city night


def night_window_code(genre, local_hour, astro_row):
    """CL-PHYS-03 §5: reason code for a night subject's hour, or None.

    Order matters and is deliberate:
      1. blue_hour_window (sun -8..-4 deg) wins — it is the 18:00 window and
         it is a narrow, physically defined band;
      2. 00:00–03:59  -> NIGHT_DEEP_WINDOW     (Milky Way / deep night);
      3. 22:00–23:59  -> NIGHT_CITY_WINDOW     (city night, artificial light);
      4. 18:00–21:59  -> NIGHT_EVENING_WINDOW  (after blue hour, before 22:00);
      daylight hours return None — a night subject has no night window there.
    """
    if genre not in NIGHT_WINDOW_GENRES:
        return None
    if isinstance(astro_row, dict) and astro_row.get("blue_hour_window"):
        return "NIGHT_BLUE_HOUR_WINDOW"
    if not isinstance(local_hour, int):
        return None
    if local_hour in NIGHT_DEEP_HOURS:
        return "NIGHT_DEEP_WINDOW"
    if local_hour in NIGHT_CITY_HOURS:
        return "NIGHT_CITY_WINDOW"
    if local_hour in NIGHT_EVENING_HOURS:
        return "NIGHT_EVENING_WINDOW"
    return None


def night_window_reason(code):
    """Trilingual label for one night-window reason code."""
    return {
        "NIGHT_DEEP_WINDOW": {
            "zh-TW": "深夜窗（00:00–04:00，銀河／深空）",
            "en": "Deep-night window (00:00–04:00, Milky Way / deep sky)",
            "ja": "深夜窓（00:00–04:00、天の川／深宇宙）"},
        "NIGHT_BLUE_HOUR_WINDOW": {
            "zh-TW": "藍調窗（日落後藍調時刻）",
            "en": "Blue-hour window (after sunset)",
            "ja": "ブルーアワー窓（日没後）"},
        "NIGHT_CITY_WINDOW": {
            "zh-TW": "夜景窗（22:00–23:00，城市燈火）",
            "en": "City-night window (22:00–23:00, city lights)",
            "ja": "夜景窓（22:00–23:00、都市の灯）"},
        "NIGHT_EVENING_WINDOW": {
            "zh-TW": "夜間窗（18:00–22:00）",
            "en": "Evening window (18:00–22:00)",
            "ja": "夜間窓（18:00–22:00）"},
    }.get(code)


# CL-DATA-74 — snow_scene family: derived ground-state enum per hour from the
# Open-Meteo snow fields. The ticket semantics (snowfall > 0 OR snow_depth > 0)
# is collapsed into one displayable level so the flat-AND contract list never
# demands both at once:
#   snowing      降雪中: snowfall > 0 cm/h (falling snow, ground may be bare)
#   snow_covered 積雪: snow_depth_cm > 0 while not snowing (lying snow)
#   none         無雪: neither field shows snow
# Fail-closed: BOTH snow cells missing -> UNKNOWN cell (never fabricated "no
# snow"); one available cell is enough to certify the "none"/"snowing" states
# it can speak for (depth-only rows can never claim "snowing", and vice versa).
def snow_cover_levels(hours):
    levels = []
    for hour_row in hours:
        values = hour_row.get("values") or {}

        def _cell(name, _values=values):
            cell = _values.get(name)
            if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
                    and isinstance(cell.get("value"), (int, float))
                    and not isinstance(cell.get("value"), bool)):
                return float(cell["value"])
            return None

        snowfall = _cell("snowfall")
        depth = _cell("snow_depth_cm")
        if snowfall is None and depth is None:
            levels.append({"state": "UNKNOWN", "value": None})
            continue
        if snowfall is not None and snowfall > 0.0:
            level = "snowing"
        elif depth is not None and depth > 0.0:
            level = "snow_covered"
        else:
            level = "none"
        levels.append({"state": "AVAILABLE", "value": level})
    return levels


# CL-DATA-74 — star_trails family: continuous-clear-window probe (the
# CHALLENGER-15 streak semantics). A star-trail stack is one multi-hour
# exposure; a cloud band crossing mid-stack ruins it, so the veto is
# CONTINUITY, not the single-hour cloud mean. The runner computes, for every
# hour, the length of the clear streak ENDING at that hour (the hour itself
# plus directly preceding consecutive hours with cloud_cover_total <=
# STARTRAIL_STREAK_CLOUD_MAX). Missing/invalid cloud cells break the streak
# honestly: the hour's value is None (UNKNOWN cell) and the streak restarts at
# the next certified-clear hour — a gap can never be counted as clear time.
STARTRAIL_STREAK_CLOUD_MAX = 20.0


def clear_streak_levels(hours):
    levels = []
    streak = 0.0
    for hour_row in hours:
        values = hour_row.get("values") or {}

        def _cell(name, _values=values):
            cell = _values.get(name)
            if (isinstance(cell, dict) and cell.get("state") == "AVAILABLE"
                    and isinstance(cell.get("value"), (int, float))
                    and not isinstance(cell.get("value"), bool)):
                return float(cell["value"])
            return None

        cloud = _cell("cloud_cover_total")
        if cloud is not None:
            clear = cloud <= STARTRAIL_STREAK_CLOUD_MAX
            streak = streak + 1.0 if clear else 0.0
            levels.append({"state": "AVAILABLE", "value": streak})
        else:
            streak = 0.0
            levels.append({"state": "UNKNOWN", "value": None})
    return levels


def conditions_day_rows(condition_by_id, counts_by_cid, total):
    """Per-condition day verdict rows from the condition's OWN hourly verdicts.

    CL-DATA-56: `counts_by_cid` tallies each condition's raw PASS/FAIL/UNKNOWN
    state per hour bucket (recorded before any role gating). Counting
    pass_hours from the role-gated hour_status lists instead made QUALITY/
    BONUS conditions — e.g. golden_hour_window — read PASS with
    pass_hours == total (24) even when their own verdicts failed all day,
    which is physically impossible for a solar window (~2 h/day at
    mid-latitudes).
    """
    rows = []
    for cid, cond in condition_by_id.items():
        tally = counts_by_cid.get(cid, {"PASS": 0, "FAIL": 0, "UNKNOWN": 0})
        unknowns = tally["UNKNOWN"]
        fails = tally["FAIL"]
        pass_n = total - fails - unknowns
        if unknowns == total:
            verdict = "UNKNOWN"
        elif pass_n == total:
            verdict = "PASS"
        elif fails == total:
            verdict = "FAIL"
        else:
            verdict = "PARTIAL"
        rows.append({
            "id": cid, "metric": cond["metric"],
            "tier": cond.get("condition_tier") or "MAIN",
            "role": cond.get("role"),
            "day_verdict": verdict,
            "pass_hours": pass_n,
        })
    return rows


def detail_hour_rows(hour_row, local_stamp, status, conditions_eval,
                     astro_row, states, precise_local, precise_off,
                     local_date=None, local_start_min=None, night_code=None,
                     air_quality=None):
    """CL-INT-91: details rows for one hour bucket.

    Every good_hour stamp the summary emits must key a details row (the
    cl-ui-23 contract). CL-DATA-31 stamps qualifying buckets at their
    earliest passing sub-hour sample (local_precise), so a qualifying
    bucket emits an ADDITIONAL sub-hour row keyed at that precise local
    stamp. Weather condition VALUES stay bucket-level (hourly grid
    data); the astro window metrics pass at the precise instant by
    construction — it is the same window_pass_profiles computation that
    stamped local_precise.
    """
    conditions = [
        {"id": c["id"], "metric": c["metric"],
         "tier": c.get("condition_tier") or "MAIN", "role": c.get("role"),
         "operator": c.get("operator") or "none",
         "threshold": c.get("threshold"),
         "value": condition_value(c, hour_row["values"], astro_row,
                                  local_date=local_date,
                                  local_start_min=local_start_min),
         "verdict": states[c["id"]]}
        for c in conditions_eval]
    # CL-PHYS-02 §4 / owner ruling 2026-12-03: the cloud-sea deck gate cannot
    # judge and must SAY why at the hour level — a silent null is how the
    # original bug hid. The named reason rides the details row (details are
    # not schema-gated; additive field).
    for cond, row in zip(conditions_eval, conditions):
        if (cond.get("metric") == CLOUD_SEA_INVERSION_METRIC
                and row.get("verdict") == "UNKNOWN"):
            cell = phys_gate_state(cond, hour_row["values"],
                                   local_date=local_date,
                                   local_start_min=local_start_min)
            row["abstain_reason"] = (cell.get("reason_code")
                                     or CLOUD_SEA_DECK_UNVERIFIABLE)
            if cell.get("detail"):
                row["abstain_detail"] = cell["detail"]
    # CL-PHYS-03 §5: name the night window the hour legitimately sits in so a
    # night subject is not flattened into a generic 非建議. Additive and only
    # for night genres; the published bundle schema is untouched (details are
    # not schema-gated).
    night = ({"night_window": {"code": night_code,
                               "reason": night_window_reason(night_code)}}
             if night_code else {})
    # CL-PHYS-08: the per-hour transparency judgement rides the details row —
    # the class, the four numbers, and (when it abstained) the reason.
    aq = ({"air_quality": air_quality_detail(air_quality)}
          if isinstance(air_quality, dict) else {})
    # CL-VIS-SRC: the leg marker also sits at the HOUR level, beside the
    # visibility number the card layer reads, so a consumer that flattens the
    # air_quality block into a row gets the pair the renderer's
    # visibilityText(km, src) expects — and never has to guess the leg.
    vis_src = ({"visibility_source": air_quality.get("visibility_source")}
               if isinstance(air_quality, dict) else {})
    rows = [{
        "utc": hour_row["valid_at_utc"],
        "local": local_stamp.strftime("%H:%M"),
        "status": status,
        **vis_src,
        **night,
        **aq,
        "conditions": conditions,
    }]
    if precise_local is not None and precise_off:
        # off == 0 means the window already passes at the bucket start, so
        # the precise stamp IS the bucket stamp — the hourly row above
        # already keys it; no duplicate row.
        rows.append({
            "utc": hour_row["valid_at_utc"],
            "local": precise_local,
            "sub_hour_of_bucket": local_stamp.strftime("%H:%M"),
            "sample_offset_min": precise_off,
            "status": status,
            **vis_src,
            **night,
            **aq,
            "conditions": conditions,
        })
    return rows


def load_contracted():
    opportunities = []
    for path in sorted((ROOT / "data/v2/opportunities").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        contract = doc.get("condition_contract") or {}
        if not contract.get("genre_template"):
            continue
        if doc.get("lifecycle_status") == "retired":
            # CL-DATA-62: retired product never evaluates.
            continue
        opportunities.append(doc)
    return opportunities


def load_opportunity_docs():
    """All opportunity docs regardless of template ladder (CL-UI-41).

    CL-DATA-62: docs whose product is retired (lifecycle_status == "retired")
    are excluded from evaluation entirely; the bundle records them as
    PRODUCT_RETIRED skips instead of evaluating retired Places.
    """
    docs = []
    for path in sorted((ROOT / "data/v2/opportunities").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("lifecycle_status") == "retired":
            continue
        docs.append(doc)
    return docs


OWNER_RULING_COORDINATE_SUBJECTS = {
    # Owner ruling 2026-11-02: the six previously review-gated subjects adopt
    # the review-revised conditions and are evaluated from their place-level
    # coordinates (V1 weather snapshot geocodes) when the camera-context
    # geometry has no independently verified geojson yet.
    "tw-026-P01", "tw-026-P02", "tw-082-P01", "tw-034-P02", "jp-010-P01",
    "us-071-P01",
}
V1_WEATHER_FILES = ("tw_weather.json", "jp_weather.json", "us_weather.json")


def v1_place_elevations():
    """CL-DATA-71: viewpoint elevations from the V1 spot catalog DEM.

    The V1 weather snapshots record each spot's curated ``elevation`` when
    verified and the Open-Meteo grid DEM elevation (``api_elevation``,
    Copernicus DEM) of the coordinate always; the spot catalog is the DEM
    source of record for viewpoint-relative thresholds. Curated elevation
    wins, DEM fallback otherwise; spots absent from the snapshots resolve
    to None (the verdict then propagates UNKNOWN honestly).
    """
    elevations = {}
    for name in V1_WEATHER_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for spot in data.get("spots") or []:
            spot_id = spot.get("spot_id")
            elevation = spot.get("elevation")
            if elevation is None:
                elevation = spot.get("api_elevation")
            if (spot_id and isinstance(elevation, (int, float))
                    and not isinstance(elevation, bool) and elevation > 0):
                elevations.setdefault(spot_id, float(elevation))
    return elevations


def v1_place_coordinates():
    """Place-level coordinates carried by the V1 weather snapshots."""
    coords = {}
    for name in V1_WEATHER_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for spot in data.get("spots") or []:
            spot_id = spot.get("spot_id")
            lat, lon = spot.get("lat"), spot.get("lon")
            if spot_id and isinstance(lat, (int, float)) \
                    and isinstance(lon, (int, float)):
                coords.setdefault(spot_id, (float(lat), float(lon)))
    return coords


def coordinate_of(opportunity):
    oid = opportunity["opportunity_id"]
    if oid == "tw-036-P01":
        # Sourced pilot binding coordinate (representative_place_weather_sample).
        return 24.031426, 121.62717, "pilot_binding_tw036"
    camera = opportunity["camera_contexts"][0]
    geo = ((camera.get("geometry") or {}).get("geojson") or {}).get("coordinates")
    if not geo:
        if oid in OWNER_RULING_COORDINATE_SUBJECTS:
            coords = v1_place_coordinates()
            place = coords.get(opportunity["place_id"])
            if place is not None:
                return place[0], place[1], "v1_weather_snapshot_place_coordinate"
        return None
    return geo[1], geo[0], "camera_context_provisional"


# ---------------------------------------------------------------------------
# CL-CI-141 — NAME every place the run could not evaluate.
#
# The 2026-11-29 CI run (#79, step 「Run batch evaluation」) published
# {"status": "PASS", "places": 458, ..., "failures": 1} and the log never said
# WHICH place the fetch failure belonged to: `failures` carried a coordinate,
# the place rows were simply absent, and step 10 then failed on a count
# assertion nobody could reproduce (the same code against the same shards
# returns 459/0 locally). A drop that is only observable as a number is a
# defect report without a subject.
#
# Every place the evaluator SCOPE-in but does not publish now enters
# `skipped_places` as {"place_id", "reason"} and prints one greppable line:
#
#   SKIPPED_PLACE id=tw-002 reason=FETCH_FAILED detail=HTTP_502 coord=24.1234,121.5678
#
# Reason vocabulary (stable strings — CI greps them):
#   FETCH_FAILED               provider fetch raised (transport/5xx/timeout)
#   NO_FORECAST                the fetch produced no usable forecast to evaluate
#   SHARD_STALE                the shard/artifact was missing or unreadable
#                              (404 / NOT_JSON / oversized / stale shard)
#   NO_CONTRACTED_OPPORTUNITY  the place has no contracted subject to evaluate
#   NO_VERIFIED_GEOMETRY       the contract exists but the camera geometry is
#                              unverified, so there is no coordinate to fetch
#   INTERNAL_EVALUATION_ERROR  the per-place evaluation raised
#
# RESILIENCE (§3): one (or a few) named drops leave the run PASS — the places
# that DID evaluate are published, and the loss is visible. A REGION whose
# every in-scope place dropped is a hard failure: that is a dead shard feed,
# not a transient, and silently publishing a region-less bundle is the failure
# mode this ticket exists to end.
# ---------------------------------------------------------------------------
SKIP_FETCH_FAILED = "FETCH_FAILED"
SKIP_NO_FORECAST = "NO_FORECAST"
SKIP_SHARD_STALE = "SHARD_STALE"
SKIP_NO_CONTRACTED_OPPORTUNITY = "NO_CONTRACTED_OPPORTUNITY"
SKIP_INTERNAL_ERROR = "INTERNAL_EVALUATION_ERROR"
SKIP_NO_VERIFIED_GEOMETRY = "NO_VERIFIED_GEOMETRY"
SKIP_REASONS = (SKIP_FETCH_FAILED, SKIP_NO_FORECAST, SKIP_SHARD_STALE,
                SKIP_NO_CONTRACTED_OPPORTUNITY, SKIP_INTERNAL_ERROR,
                SKIP_NO_VERIFIED_GEOMETRY)


def skip_reason_for_failure(error):
    """Map an adapter FetchFailure message to the stable skip reason.

    A missing/corrupt shard (404, non-JSON, oversized body, an explicitly
    stale shard) is a different operational animal from a 5xx/timeout storm:
    the first needs a re-pull, the second needs a retry. The log must be able
    to tell them apart without a human reading the coordinate.
    """
    code = str(error or "").strip().upper()
    if ("SHARD" in code or "STALE" in code or "HTTP_404" in code
            or "NOT_JSON" in code or "OVERSIZED_BODY" in code):
        return SKIP_SHARD_STALE
    if ("NO_FORECAST" in code or "EMPTY" in code
            or "INVALID_TIME_AXIS" in code or "NON_CONTIGUOUS" in code):
        return SKIP_NO_FORECAST
    return SKIP_FETCH_FAILED


def region_of(place_id):
    """Region key of a place id (tw-002 -> tw). A malformed id keeps itself."""
    pid = str(place_id or "")
    return pid.split("-", 1)[0] or pid


def note_skipped_place(skipped_places, place_id, reason, detail=None,
                       coordinate=None, stream=None):
    """Record (once per place) + PRINT one named line for a dropped place.

    First reason wins: a place can be attempted from several coordinate
    groups, and the first failure is the one that explains the drop. Returns
    True when the record was new.
    """
    if not place_id:
        return False
    if any(entry["place_id"] == place_id for entry in skipped_places):
        return False
    if reason not in SKIP_REASONS:  # pragma: no cover - guarded vocabulary
        reason = SKIP_FETCH_FAILED
    skipped_places.append({"place_id": place_id, "reason": reason})
    parts = ["SKIPPED_PLACE", f"id={place_id}", f"reason={reason}"]
    if detail:
        parts.append("detail=" + str(detail).replace(" ", "_")[:120])
    if coordinate:
        parts.append("coord=%.4f,%.4f" % (coordinate[0], coordinate[1]))
    print(" ".join(parts), file=stream or sys.stdout, flush=True)
    return True


# Reasons that are a RUNTIME loss of a shard/fetch this run expected to work.
# Structural skips (no contract, no verified geometry) are catalog facts, not a
# dead feed, so they never make a region count as failed.
SKIP_FAILURE_REASONS = frozenset({SKIP_FETCH_FAILED, SKIP_NO_FORECAST,
                                  SKIP_SHARD_STALE, SKIP_INTERNAL_ERROR})


def regions_fully_dropped(in_scope_place_ids, skipped_places):
    """Regions where EVERY in-scope place dropped (CL-CI-141 §3).

    Returns a sorted list of region keys. Only RUNTIME failures count (a
    structural skip is not a dead feed), and a region with no in-scope place
    (nothing was attempted) is never a failure.
    """
    in_scope = {}
    for place_id in in_scope_place_ids:
        in_scope.setdefault(region_of(place_id), set()).add(place_id)
    dropped = {entry["place_id"] for entry in skipped_places
               if entry.get("reason") in SKIP_FAILURE_REASONS}
    dead = []
    for region, places in sorted(in_scope.items()):
        if places and places <= dropped:
            dead.append(region)
    return dead


@contextlib.contextmanager
def _adapter_deadline(adapter):
    """Put the adapter's run deadline back how we found it, however we leave.

    CL-CI-147: a run hands the adapter ONE absolute deadline for its fetch
    workers, but the adapter declares `RUN_DEADLINE_MONOTONIC = None` as the
    contract for "no adapter-side deadline". Leaving our value behind poisoned
    every later in-process caller — a test, or a second evaluation embedded in
    the same process — with a deadline already in the past, so each of its
    chunks aborted with RUN_BUDGET_EXCEEDED before issuing a request. The prior
    value is restored on the normal path and on exception.
    """
    prior = adapter.RUN_DEADLINE_MONOTONIC
    try:
        yield prior
    finally:
        adapter.RUN_DEADLINE_MONOTONIC = prior


def main():
    with _adapter_deadline(adapter):
        return _run_evaluation()


def _run_evaluation():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "apps/web-v2/evaluations-latest.json"))
    parser.add_argument("--archive", default=str(ROOT / "data/v2/evaluations"))
    parser.add_argument("--details-dir", default=str(ROOT / "apps/web-v2/evaluations-details"))
    # CL-UI-25: optional targeted regeneration (one place_id only). Bundles and
    # archive output should be redirected when using it, so a partial run never
    # clobbers the full published artifacts.
    parser.add_argument("--only-place-id", default=None,
                        help="evaluate only the coordinate groups of this place_id")
    # CL-CI-21 fail-closed: --forecast-hours has NO silent default. The Python
    # default of 72 was silently reregressing the published bundle to the old
    # 72h horizon whenever a scoped regen (CL-DATA-25/26) omitted the flag —
    # the scheduled 168h semantics were lost in the artifact without any error.
    parser.add_argument("--forecast-hours", type=int, default=None)
    # CL-DATA-80: --legacy-engine is the escape hatch back to the pre-v2
    # boolean path (GUIDANCE_SATISFIED/UNFAVORABLE with no quality score).
    # Default is the QUALITY engine (Gatekeeper -> S_quality -> tier).
    parser.add_argument("--legacy-engine", action="store_true",
                        help="evaluate with the legacy boolean path only "
                             "(no S_quality/tier_v2/s_rank fields)")
    arguments = parser.parse_args()
    PUBLISHED_HORIZON_HOURS = 168  # CL-DATA-06: 7-day semantics (CAMS ceiling)
    if arguments.forecast_hours is None:
        parser.error(
            "--forecast-hours is required (published semantics: 168 = 7 days; "
            "a missing flag must fail closed, not silently fall back to 72)")
    if arguments.forecast_hours < 1 or arguments.forecast_hours > 384:
        parser.error(f"--forecast-hours {arguments.forecast_hours} outside 1..384")
    if (Path(arguments.out) == ROOT / "apps/web-v2/evaluations-latest.json"
            and arguments.forecast_hours != PUBLISHED_HORIZON_HOURS):
        parser.error(
            f"refusing to write the PUBLISHED bundle with forecast_hours="
            f"{arguments.forecast_hours}: published horizon semantics is "
            f"{PUBLISHED_HORIZON_HOURS}h (7 days). Pass --forecast-hours 168, "
            "or redirect --out/--archive/--details-dir for experimental runs.")

    opportunities = load_contracted()
    places_index = json.loads((ROOT / "data/v2/indexes/research/place-index.json")
                              .read_text(encoding="utf-8"))
    names = {p["place_id"]: p.get("name_i18n") or {} for p in places_index["places"]}
    # CL-DATA-71: catalog DEM elevations for viewpoint-relative conditions.
    place_elevations = v1_place_elevations()
    # CL-DATA-72 batch A / CL-COND-A8: seasonal-calendar windows for the
    # seasonal_state bridge.
    seasonal_by_spot = load_seasonal_calendar()
    # CL-PHYS-03 §4: owner policy tables (season window + venue opening hours).
    # Missing tables degrade to {} — no gate exists for a subject nobody has
    # recorded hours/windows for (abstain, never invented).
    season_windows = load_subject_season_windows()
    venue_hours = load_venue_hours()
    # CL-DATA-80: place AGLI for S_rank = AGLI^0.35 * S_quality^0.65. The dual
    # board (AGLI-L landscape + AGLI-P photography) is averaged into the single
    # AGLI the engine spec formula uses; places with no AGLI (scoring paused)
    # carry s_rank = null honestly, never a fabricated score.
    agli_by_place = {}
    _agli_path = ROOT / "data/v2/audits/agli/agli-final.json"
    if _agli_path.exists():
        for p in (json.loads(_agli_path.read_text(encoding="utf-8"))
                  .get("places") or []):
            l, pp = p.get("agli_l"), p.get("agli_p")
            if isinstance(l, (int, float)) and isinstance(pp, (int, float)):
                agli_by_place[p["place_id"]] = round((float(l) + float(pp)) / 2.0, 1)

    by_coordinate = {}
    skipped = []
    # CL-CI-141: the places this run set out to evaluate, and the ones it could
    # not ({"place_id", "reason"}). Both are populated as the run proceeds.
    scope_place_ids = []
    skipped_places = []
    for doc in opportunities:
        # CL-UI-25: targeted regeneration filter — applied before coordinate
        # grouping so only the requested place's coordinates are fetched.
        if arguments.only_place_id and doc["place_id"] != arguments.only_place_id:
            continue
        if doc["place_id"] not in scope_place_ids:
            scope_place_ids.append(doc["place_id"])
        coord = coordinate_of(doc)
        if coord is None:
            skipped.append({"opportunity_id": doc["opportunity_id"],
                            "place_id": doc["place_id"],
                            "reason": "NO_VERIFIED_GEOMETRY"})
            # CL-CI-141: a contracted place with no geometry is a place this run
            # cannot evaluate — name it in skipped_places too, or the identity
            # (published + skipped == scope) would be a lie.
            note_skipped_place(skipped_places, doc["place_id"],
                               SKIP_NO_VERIFIED_GEOMETRY)
            continue
        lat, lon, source = coord
        by_coordinate.setdefault((round(lat, 4), round(lon, 4)),
                                 {"lat": lat, "lon": lon, "source": source,
                                  "opportunities": []})["opportunities"].append(doc)

    # CL-UI-41: the no-evaluation card group must name WHY a place carries no
    # V2 evaluation. Emit every non-evaluated legacy-catalog place in the
    # bundle's skip list with a machine-derived reason:
    #   NO_GENRE_TEMPLATE       — contract exists, genre_template not defined
    #                             (previously dropped silently by load_contracted)
    #   NO_VERIFIED_GEOMETRY    — contract exists, camera geometry unverified
    #   NO_OPPORTUNITY_CONTRACT — no condition contract at all for the place
    evaluated_place_ids = {doc["place_id"] for coord in by_coordinate.values()
                           for doc in coord["opportunities"]}
    skipped_place_ids = {s.get("place_id") for s in skipped}
    if arguments.only_place_id:
        # Targeted regeneration: only classify this place's own subjects.
        candidate_docs = [doc for doc in load_opportunity_docs()
                          if doc["place_id"] == arguments.only_place_id]
        v1_ids = {arguments.only_place_id}
    else:
        candidate_docs = load_opportunity_docs()
        v1_ids = set(v1_place_coordinates())
    for doc in candidate_docs:
        contract = doc.get("condition_contract") or {}
        if doc["place_id"] in evaluated_place_ids \
                or doc["place_id"] in skipped_place_ids:
            continue
        if not contract.get("genre_template"):
            skipped.append({"opportunity_id": doc["opportunity_id"],
                            "place_id": doc["place_id"],
                            "reason": "NO_GENRE_TEMPLATE"})
            skipped_place_ids.add(doc["place_id"])
    # CL-DATA-62: retired Places leave the evaluation product; the skip list
    # records them honestly instead of evaluating or mislabeling them.
    retired_place_ids = set()
    for path in sorted((ROOT / "data/v2/opportunities").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("lifecycle_status") == "retired":
            retired_place_ids.add(doc["place_id"])
    for pid in sorted(retired_place_ids - evaluated_place_ids - skipped_place_ids):
        skipped.append({"place_id": pid, "reason": "PRODUCT_RETIRED"})
        skipped_place_ids.add(pid)
    for pid in sorted(v1_ids - evaluated_place_ids - skipped_place_ids):
        skipped.append({"place_id": pid, "reason": "NO_OPPORTUNITY_CONTRACT"})

    generated_at = datetime.now(timezone.utc)
    generated_iso = generated_at.isoformat(timespec="seconds").replace("+00:00", "Z")
    span_start = int(generated_at.timestamp())
    span_end = span_start + arguments.forecast_hours * 3600

    places_out = []
    provider_runs = []
    failures = []
    # CL-CI-141 §1: every place this run SCOPED IN but did not publish lands
    # here with a reason, and prints a named line (note_skipped_place). Scope =
    # the contracted places this run set out to evaluate (post --only-place-id
    # filter), so `place_count + len(skipped_places)` is the run's own total.
    in_scope_place_ids = list(scope_place_ids)
    # CL-UI-25: detail artifacts are keyed by place_id, but a place_id can span
    # more than one coordinate group (e.g. tw-002 evaluates P01 from one
    # viewpoint and P02/P03 from another ~300 m away). Writing one file per
    # coordinate group clobbered the earlier group's opportunities (two
    # city_night details lost). Detail docs are now accumulated per place_key
    # and written once after the loop; a merged doc carries per-opportunity
    # coordinate provenance (coordinate / coordinate_source) plus a
    # coordinate_groups manifest so the single file stays honest about which
    # evaluation came from which viewpoint.
    detail_docs = {}
    # CL-PHYS-03 follow-up: a whole-run budget. When the provider degrades
    # globally (429 storms, black-holed sockets) a per-request timeout alone
    # still lets 459 places march on for hours; the 2026-11-27 refresh sat in
    # this loop for 55 minutes with nothing to show. Abort with a named error
    # that says how far we got, so the workflow fails fast and visibly.
    _run_started = time.monotonic()
    _run_budget = getattr(adapter, "RUN_BUDGET_S", 1500)
    # CL-CI-147: ONE absolute deadline for the whole run, handed to the adapter
    # so its fetch workers stop starting NEW chunks past it. It is the same
    # clock as the per-place check below — four workers buy four requests in
    # flight, never four budgets.
    if hasattr(adapter, "RUN_DEADLINE_MONOTONIC"):
        adapter.RUN_DEADLINE_MONOTONIC = _run_started + _run_budget
    # CL-CI-143: fetch BATCH_SIZE coordinate groups per Open-Meteo request.
    # `_fetched` holds at most one WINDOW of artifacts at a time (popped as the
    # loop consumes them), so peak memory is the batch size times the worker
    # count rather than the whole catalogue.
    _ordered_groups = sorted(by_coordinate.items())
    _batch_size = max(1, int(getattr(adapter, "BATCH_SIZE", 1)))
    # CL-CI-147: the adapter overlaps chunks, so the caller must hand it more
    # than one at a time — a window of `workers` chunks, fetched in parallel and
    # consumed in input order. workers == 1 restores the exact old cadence.
    _fetch_workers = max(1, int(getattr(adapter, "FETCH_WORKERS", 1)))
    _window = _batch_size * _fetch_workers
    _fetched = {}

    def _single_outcome(key):
        """One place through the single-place path (CL-CI-143 fallback)."""
        coordinate = by_coordinate[key]
        try:
            return adapter.fetch_place(coordinate["lat"], coordinate["lon"],
                                       arguments.forecast_hours)
        except adapter.FetchFailure as failure:
            return failure

    def _artifact_for(index, key):
        """Artifact for one coordinate group, fetching its chunk on first touch.

        A coordinate this chunk could not deliver raises its own FetchFailure,
        so the caller's per-place SKIPPED_PLACE handling is unchanged.
        """
        if key in _fetched:
            outcome = _fetched.pop(key)
            if isinstance(outcome, adapter.FetchFailure):
                raise outcome
            return outcome
        start = index - (index % _window)
        chunk_keys = [k for k, _g in _ordered_groups[start:start + _window]]
        # Budget is checked before a chunk starts, not only per place: one
        # chunk is several seconds of provider time, so aborting mid-chunk
        # would waste it and still overshoot.
        _elapsed = time.monotonic() - _run_started
        if _elapsed >= _run_budget:
            raise RuntimeError(
                "EVALUATION_RUN_BUDGET_EXCEEDED: %.0fs > %ss after %d/%d places "
                "(%d fetch failures so far)"
                % (_elapsed, _run_budget, index, len(_ordered_groups),
                   len(failures)))
        fetch_batch = getattr(adapter, "fetch_places", None)
        if fetch_batch is None:  # an adapter without the batched seam
            outcomes = [_single_outcome(k) for k in chunk_keys]
        else:
            outcomes = fetch_batch(
                [(by_coordinate[k]["lat"], by_coordinate[k]["lon"])
                 for k in chunk_keys],
                arguments.forecast_hours)
        delivered = 0
        for chunk_key, outcome in zip(chunk_keys, outcomes):
            _fetched[chunk_key] = outcome
            if not isinstance(outcome, adapter.FetchFailure):
                delivered += 1
        if delivered != len(chunk_keys):
            print("BATCH_FETCH chunk=%d-%d places=%d delivered=%d"
                  % (start + 1, start + len(chunk_keys), len(chunk_keys),
                     delivered))
        return _artifact_for(index, key)

    for index, (key, group) in enumerate(_ordered_groups):
        _elapsed = time.monotonic() - _run_started
        if _elapsed >= _run_budget:
            raise RuntimeError(
                "EVALUATION_RUN_BUDGET_EXCEEDED: %.0fs > %ss after %d/%d places "
                "(%d fetch failures so far)"
                % (_elapsed, _run_budget, index, len(_ordered_groups), len(failures)))
        lat, lon = group["lat"], group["lon"]
        try:
            artifact = _artifact_for(index, key)
        except adapter.FetchFailure as failure:
            failures.append({"coordinate": [lat, lon], "error": str(failure)})
            # CL-CI-141 §1: name every place this failed group carried. The
            # log line is the whole point — a count is not a subject.
            reason = skip_reason_for_failure(failure)
            for doc in group["opportunities"]:
                note_skipped_place(skipped_places, doc["place_id"], reason,
                                   detail=str(failure), coordinate=(lat, lon))
            continue
        # CL-CI-141: a fetch that returns no hour rows cannot be evaluated.
        # Previously it crashed the provider_runs append (artifact["hours"][0])
        # or produced a place_OUT with empty days — either way unnamed.
        if not (artifact.get("hours") or []):
            failures.append({"coordinate": [lat, lon], "error": "EMPTY_HOURS"})
            for doc in group["opportunities"]:
                note_skipped_place(skipped_places, doc["place_id"],
                                   SKIP_NO_FORECAST, detail="EMPTY_HOURS",
                                   coordinate=(lat, lon))
            continue
        provider_runs.append({
            "run_id": f"om-{lat:.4f}-{lon:.4f}-{artifact['retrieved_at_utc']}",
            "provider": "open-meteo",
            "source": artifact["sources"][0]["source_url"],
            "issued_at": artifact["retrieved_at_utc"],
            "valid_at": artifact["hours"][0]["valid_at_utc"],
            "freshness": "FRESH",
            "grid": artifact["grid"],
        })
        events = sun_events_span(lat, lon, span_start, span_end)
        zone, offset = static_timezone(lat, lon)
        if offset is None:
            # CL-DATA-43: unresolved timezone propagates as UNKNOWN (null
            # iana/offset), not a fake 0 — hour arithmetic stays on UTC but
            # the place is labeled honestly as having no display timezone.
            tz_display = {"iana": None, "utc_offset_hours": None,
                          "status": "UNKNOWN"}
            local_offset = 0
            # CL-PHYS-GUARD: with no resolved offset the sunrise/sunset
            # guards must NOT be run on a fake UTC clock (that would block
            # every real window east of Greenwich). Pass None so the engine
            # falls back to the longitude's mean-solar offset instead.
            guard_offset_seconds = None
        else:
            tz_display = {"iana": zone, "utc_offset_hours": offset,
                          "status": "DISPLAY_APPROXIMATION"}
            local_offset = offset
            # CL-PHYS-GUARD: the SAME offset that labels the hour rows feeds
            # the hard local-clock guard on sunrise_time_window/sunset_window
            # — label and verdict can never disagree about the spot's clock.
            guard_offset_seconds = offset * 3600
        need_moon = any("moon" in c["metric"] or "galactic" in c["metric"]
                        or "spring_tide" in c["metric"]
                        for doc in group["opportunities"]
                        for c in doc["condition_contract"]["conditions"])
        hours = artifact["hours"]
        # CL-PHYS-02 §1 (datum): every hour of this coordinate group carries
        # the grid cell's ground elevation (m ASL), so an AGL LCL can be
        # converted to the ASL datum exactly where it is compared with a
        # viewpoint elevation. A missing provider elevation stays an
        # UNAVAILABLE cell (fail-closed downstream), never a 0 m default.
        grid_elevation = (artifact.get("grid") or {}).get("elevation_m")
        grid_cell = ({"value": float(grid_elevation), "unit": "m",
                      "state": "AVAILABLE", "reason_code": None}
                     if isinstance(grid_elevation, (int, float))
                     and not isinstance(grid_elevation, bool)
                     else {"value": None, "unit": "m", "state": "UNAVAILABLE",
                           "reason_code": "GRID_ELEVATION_UNKNOWN"})
        for hour_row in hours:
            hour_row["values"]["grid_elevation_m"] = dict(grid_cell)
        # CL-DATA-72 batch A / CL-COND-A7: derive the per-hour
        # water_reflection_state proxy once per coordinate group and attach it
        # to the shared hour rows (idempotent — every reflection opportunity of
        # the group reads the same cells).
        reflection_levels = water_reflection_levels(hours)
        for hour_row, level in zip(hours, reflection_levels):
            hour_row["values"]["water_reflection_state"] = level
        # CL-DATA-73: derive the per-hour fog_state proxy once per coordinate
        # group and attach it to the shared hour rows (idempotent — every
        # misty-forest opportunity of the group reads the same cells).
        fog_levels = fog_states(hours)
        for hour_row, fstate in zip(hours, fog_levels):
            hour_row["values"]["fog_state"] = fstate
        # CL-PHYS-04: derive the daylight cell once per coordinate group for
        # daytime-only subjects (idempotent — every such opportunity of the
        # group reads the same cells). Only computed when the group actually
        # carries one of those genres, and always from the SAME
        # daylight_hour_state predicate that unit tests exercise.
        if any(doc["condition_contract"].get("genre_template")
               in DAYLIGHT_ONLY_GENRES for doc in group["opportunities"]):
            for hour_row in hours:
                at = datetime.fromisoformat(
                    hour_row["valid_at_utc"].replace("Z", "+00:00"))
                hour_row["values"]["daylight_state"] = daylight_hour_state(
                    at, lat, lon)

        # CL-DATA-74: derive the snow_scene ground-state and the star_trails
        # continuous-clear streak once per coordinate group and attach them to
        # the shared hour rows (idempotent — every snow/trail opportunity of
        # the group reads the same cells).
        snow_levels = snow_cover_levels(hours)
        for hour_row, level in zip(hours, snow_levels):
            hour_row["values"]["snow_cover_state"] = level
        streak_levels = clear_streak_levels(hours)
        for hour_row, streak in zip(hours, streak_levels):
            hour_row["values"]["clear_streak_hours"] = streak
        # CL-DATA-77: derive the river_flow_state for the waterfall family
        # once per coordinate group — one trailing-72h-precipitation fetch,
        # fail-closed to UNKNOWN cells when the past-window fetch fails.
        needs_flow = any(c["metric"] == "river_flow_state"
                         for doc in group["opportunities"]
                         for c in doc["condition_contract"]["conditions"])
        if needs_flow:
            try:
                trailing_past, _t_url, _t_sha = adapter.fetch_trailing_precipitation(
                    lat, lon, RIVER_FLOW_TRAILING_HOURS)
            except adapter.FetchFailure:
                trailing_past = None
            flow_levels = river_flow_levels(hours, trailing_past)
            for hour_row, flow in zip(hours, flow_levels):
                hour_row["values"]["river_flow_state"] = flow
        place_out = {"place_id": None, "coordinate": [lat, lon],
                     "coordinate_source": group["source"],
                     "timezone_display": dict(tz_display),
                     "provider_run": provider_runs[-1],
                     "opportunities": []}
        place_detail = {"place_id": None, "coordinate": [lat, lon],
                        "coordinate_source": group["source"],
                        "timezone_display": dict(tz_display),
                        "opportunities": []}
        for doc in group["opportunities"]:
            oid = doc["opportunity_id"]
            contract = doc["condition_contract"]
            # CL-UI-23: the sha stays over the OWNER contract; the gate is
            # evaluation-layer only and must never leak into provenance.
            contract_sha = hashlib.sha256(
                json.dumps(contract, sort_keys=True, separators=(",", ":"))
                .encode("utf-8")).hexdigest()
            conditions_eval = eval_conditions_for(contract)
            # CL-DATA-13: resolve the view azimuth from the opportunity's
            # observation relations (backfilled from legacy where known) and
            # bind it onto every light_direction condition.
            view_az_deg = next(
                (r["azimuth_deg"] for r in doc.get("observation_relations", [])
                 if r.get("azimuth_deg") is not None), None)
            for _cond in conditions_eval:
                if _cond.get("metric") in ("light_direction",
                                           "moon_target_separation_deg"):
                    _cond["view_azimuth_deg"] = view_az_deg
            # CL-DATA-71: bind the viewpoint elevation onto every
            # cloud_base_height condition — camera_context altitude_m when
            # web-verified, else the V1 spot-catalog DEM elevation. Nothing
            # binds when neither source has the place: the verdict then
            # propagates UNKNOWN (VIEWPOINT_ELEVATION_UNKNOWN).
            camera_alt = next(
                (c.get("altitude_m") for c in doc.get("camera_contexts", [])
                 if isinstance(c.get("altitude_m"), (int, float))
                 and not isinstance(c.get("altitude_m"), bool)), None)
            if camera_alt is None:
                camera_alt = place_elevations.get(doc["place_id"])
            for _cond in conditions_eval:
                if _cond.get("metric") in ("cloud_base_height",
                                           "lcl_height_m_agl"):
                    _cond["viewpoint_elevation_m"] = camera_alt
            # CL-PHYS-02 §4: on the ASL datum a single summit grid point
            # cannot resolve a deck BELOW the summit, so the cloud-sea
            # cloud-base window becomes advisory and the RH-inversion gate
            # is the primary criterion (valley dual-grid → CL-DATA-85).
            conditions_eval = demote_cloud_sea_lcl(conditions_eval, contract)
            # CL-PHYS-02 §4b: outside cloud_sea the same DEM−200 window is
            # REQUIRED and equally unresolvable wherever the viewpoint sits on
            # its own grid cell (nine subjects were pinned at 不宜 forever) —
            # demote it to QUALITY so the resolvable part of the subject can
            # still produce a verdict.
            conditions_eval = demote_unresolvable_cloud_base(
                conditions_eval, contract, camera_alt)
            # CL-PHYS-05: ground-urban subjects (city lights / skyline) are
            # hidden by LOW cloud, not by cirrus — the total-cloud clause
            # becomes advisory and a low-cloud clause takes its place.
            conditions_eval = regate_ground_urban_cloud(conditions_eval, contract)
            # CL-PHYS-06: a waterfall's golden-hour window is advisory — the
            # subject prefers soft diffuse light, and a REQUIRED solar window
            # left 內洞 only 16:35–17:00. Scoped to genre_template=waterfall.
            conditions_eval = regate_waterfall_flow(conditions_eval, contract)
            # CL-PHYS-02 §2/§3: the evaluation-layer gates (In-Cloud Fog hard
            # block, data-contradiction downgrade, cloud-sea inversion) join
            # the condition set for this opportunity. They are NEVER written
            # into the owner contract — contract_sha256 stays over it.
            conditions_eval = conditions_eval + phys_gates_for(
                contract, camera_alt)
            # CL-PHYS-03 §4: season-window and venue-hours policy gates join
            # the condition set ONLY for subjects the owner tables cover.
            conditions_eval = conditions_eval + policy_gates_for(
                oid, season_windows, venue_hours)
            # CL-PHYS-04: the daylight gate joins daytime-only subjects only.
            # It reads the per-hour `daylight_state` cell derived above; no
            # weather threshold, score or owner contract is touched.
            conditions_eval = conditions_eval + daylight_gates_for(contract)
            # CL-PHYS-08: the atmospheric-transparency gate joins EVERY genre,
            # bound to that genre's subject class. Its FAIL is the only hard
            # veto (class A / D extrema); a HAZY class demotes the hour below
            # 推薦 through the existing marginal (○ 可拍) machinery.
            # CL-PHYS-09: the camera altitude is bound too — a cloud sea's
            # judgement depends on which air mass the camera stands in.
            # CL-PHYS-10: the sightline is bound too — a near-field subject is
            # class D, and an undeclared genre injects no clause at all. The
            # resolution lives in ONE function so the engine regression test
            # exercises the same injector the batch run uses.
            sightline_m = contract_sightline_m(doc)
            conditions_eval = conditions_eval + air_quality_conditions_for(
                doc, contract, camera_alt)
            # CL-DATA-72 batch A / CL-COND-A8: bind the opportunity's
            # seasonal-calendar entries onto every seasonal_state condition
            # (same binding pattern as light_direction/cloud_base_height).
            # CL-COND-A4: resolve the moon alternation (anchor + dependents)
            # once per contract.
            for _cond in conditions_eval:
                if _cond.get("metric") == "seasonal_state":
                    _cond["seasonal_entries"] = seasonal_by_spot.get(oid) or []
            alternation = moon_alternation(conditions_eval)
            # CL-DATA-80: engine selection is PER CONTRACT — migrated contracts
            # run the QUALITY engine unless --legacy-engine; an unmigrated
            # contract (defensive) silently keeps the legacy boolean path.
            engine_v2 = (not arguments.legacy_engine
                         and isinstance(contract.get("conditions_v2"), dict))
            best_s_quality = None
            days = {}
            # CL-DATA-56: per-condition verdict counts, keyed by local day.
            # The published hours rows carry only the ROLE-GATED failed/
            # unknown lists from hour_status (REQUIRED failures, REQUIRED/
            # BLOCKER unknowns) — those lists drive the hour gate, not the
            # per-condition day verdict. Counting every condition's day
            # pass_hours from them made QUALITY/BONUS conditions (e.g.
            # golden_hour_window) read PASS with pass_hours == total even
            # when their own per-hour verdicts were FAIL all day.
            day_verdict_counts = {}
            hour_ctxs = []
            for hour_row in hours:
                at = datetime.fromisoformat(hour_row["valid_at_utc"].replace("Z", "+00:00"))
                astro_row = hour_observations(at, lat, lon, events=events,
                                              need_moon=need_moon,
                                              utc_offset_seconds=guard_offset_seconds)
                states = {}
                roles = {}
                local_bucket_start = at + timedelta(hours=local_offset)
                local_start_min = (local_bucket_start.hour * 60
                                   + local_bucket_start.minute)
                local_date = local_bucket_start.date()
                for condition in conditions_eval:
                    states[condition["id"]] = condition_verdict(
                        condition, hour_row["values"], astro_row,
                        month=at.month,
                        local_start_min=local_start_min,
                        local_date=local_date)[0]
                    roles[condition["id"]] = condition.get("role")
                # CL-COND-A4: apply the M2/M3/M5 moon alternation BEFORE the
                # role gate — a met anchor stands the dependents down, a failed
                # anchor hands the gate to them.
                apply_moon_alternation(states, alternation)
                # CL-PHYS-05 §2: a REQUIRED clause that missed by less than
                # its declared marginal band does not veto the hour. Computed
                # from the SAME verdict map, through the ONE band table.
                marginal_ids = marginal_condition_ids(
                    conditions_eval, states, hour_row["values"],
                    contract.get("genre_template"))
                # CL-PHYS-08: the per-hour transparency judgement, through the
                # ONE class-bound function. A HAZY class is a QUALITY demotion
                # (✓ 推薦 -> ○ 可拍 · 空氣略霾), never a veto: the hour joins the
                # marginal set exactly like a CL-PHYS-05 near miss, so it keeps
                # its status and its place in the published window while the
                # tier ceiling drops to good. The gate clause itself carries
                # the FAIL (HEAVY_HAZE) veto through hour_status above.
                aq_assessment = air_quality_assessment(
                    hour_row["values"], genre=contract.get("genre_template"),
                    subject_class=air_quality_class_for(contract, oid),
                    altitude_m=camera_alt, sightline_m=sightline_m)
                if air_quality_demotes(aq_assessment,
                                       states.get(AIR_QUALITY_CONDITION_ID)):
                    marginal_ids = set(marginal_ids) | {AIR_QUALITY_CONDITION_ID}
                status, fails, unknowns = hour_status(roles, states,
                                                      marginal=marginal_ids)
                # Owner ruling 2026-12-03: the cloud-sea deck abstain is
                # VISIBLE at the hour level — the summary row names the reason
                # so no consumer can read this NOT_EVALUABLE hour as a silent
                # "nothing to shoot" fail. A data gap keeps its own code.
                deck_abstain_reason = None
                if CLOUD_SEA_INVERSION_GATE["id"] in unknowns:
                    _deck_cond = next(
                        (c for c in conditions_eval
                         if c["id"] == CLOUD_SEA_INVERSION_GATE["id"]), None)
                    _deck_cell = phys_gate_state(
                        _deck_cond or {"metric": CLOUD_SEA_INVERSION_METRIC},
                        hour_row["values"],
                        local_date=local_date, local_start_min=local_start_min)
                    deck_abstain_reason = (_deck_cell.get("reason_code")
                                           or CLOUD_SEA_DECK_UNVERIFIABLE)
                marginal = bool(marginal_ids) and status == "GUIDANCE_SATISFIED"
                local_stamp = at + timedelta(hours=local_offset)
                # CL-PHYS-03 §1: a haze-capped hour (visibility < 5 km, not a
                # white-out) stays GUIDANCE_SATISFIED — it is still shootable —
                # but it leaves good_hours and its QUALITY tier is capped below
                # 推薦, so no ✓ 推薦 can ever be built out of it.
                capped = (status == "GUIDANCE_SATISFIED"
                          and visibility_cap_applies(hour_row["values"]))
                day_key = local_stamp.date().isoformat()
                entry = days.setdefault(day_key, {"local_date": day_key, "hours": [],
                                                  "capped": set(), "marginal": set()})
                # CL-DATA-31: a qualifying hour bucket is stamped at its
                # EARLIEST passing sub-hour sample, never at the bucket start —
                # any()-aggregated narrow windows (sunrise/sunset ±40 min,
                # blue/golden hour) can sit entirely inside the second half of
                # the bucket, so a bucket-start label led the real window by
                # up to ~55 minutes (challenger audit 2026-11-08: sunrise
                # cards showed 05:00 for an ~06:05 sunrise whose window opens
                # ~05:25, while the sun was still below −10° at 05:00).
                # Weather conditions stay bucket-level (hourly grid data), so
                # the label is precise for the astro window within the bucket.
                # CL-UI-70 (CHALLENGER-13 P7, edge-bucket policy confirmed):
                # the precise sub-hour stamp is computed ONLY for
                # GUIDANCE_SATISFIED buckets. On an UNFAVORABLE day a window
                # metric can still pass one bucket (its day condition
                # pass_hours counts bucket-level passes), but no precise
                # stamp is emitted — good_hours stays empty for that day, so
                # a blue-hour day that failed on weather shows the bucket
                # label (17:00) in the hourly grid without the 17:25 precise
                # stamp its qualifying neighbours carry. That asymmetry is
                # the documented edge-bucket behaviour, not a bug; the
                # subject-cards layer never fabricates a hint from it.
                precise_local = None
                precise_off = None
                if status == "GUIDANCE_SATISFIED" and not capped:
                    window_metrics = [c["metric"] for c in conditions_eval
                                      if c["metric"] in TIME_WINDOW_METRICS]
                    if window_metrics:
                        profiles = window_pass_profiles(at, lat, lon,
                                                        events=events,
                                                        utc_offset_seconds=guard_offset_seconds)
                        for i, off in enumerate(WINDOW_SAMPLE_OFFSETS):
                            if all(profiles[m][i] for m in window_metrics):
                                precise_off = off
                                precise_local = (local_stamp
                                                 + timedelta(minutes=off)
                                                 ).strftime("%H:%M")
                                break
                qe = None
                if engine_v2:
                    qe = quality_engine.evaluate_hour(
                        contract.get("conditions_v2"), states,
                        hour_row["values"], astro_row,
                        status == "GUIDANCE_SATISFIED")
                    # CL-PHYS-03 §1 cap: haze never reaches 推薦; the honest
                    # S_quality is kept, only the tier ceiling moves. (Read via
                    # .get so the engine stays an ANNOTATION input — see
                    # CL-DATA-79 engine-bypass: verdicts never read the engine.)
                    engine_tier = qe.get("tier") if qe else None
                    if capped and engine_tier == "recommend":
                        qe = dict(qe, tier="good")
                    # CL-PHYS-05 §2 cap: a marginal (near-miss) hour is
                    # ○ 可拍 — it keeps its place in the published window, but
                    # it never reaches 推薦 (tier recommend). Same ceiling
                    # mechanism as the haze cap above, one line lower.
                    if marginal and qe and qe.get("tier") == "recommend":
                        qe = dict(qe, tier="good")
                    if (qe["eligible"] and not capped
                            and (best_s_quality is None
                                 or qe["s_quality"] > best_s_quality)):
                        best_s_quality = qe["s_quality"]
                if capped:
                    entry["capped"].add(local_stamp.strftime("%H:%M"))
                if marginal:
                    entry["marginal"].add(local_stamp.strftime("%H:%M"))
                entry["hours"].append({
                    "utc": hour_row["valid_at_utc"],
                    "local": local_stamp.strftime("%H:%M"),
                    "local_precise": precise_local,
                    "status": status,
                    "failed": fails,
                    "unknown": unknowns,
                    # Owner ruling 2026-12-03: the cloud-sea deck abstain and
                    # its named reason, so the hour is not a silent null.
                    **({"abstain_reason": deck_abstain_reason}
                       if deck_abstain_reason else {}),
                    # CL-PHYS-08: per-hour air quality — the four-level class
                    # (EXTREME_CLEAR / GOOD / HAZY / HEAVY_HAZE) plus the four
                    # numbers the card layer renders without a second call.
                    **air_quality_hour_fields(aq_assessment),
                    # CL-PHYS-05 §2: the advisory band that made this a
                    # near miss (○ 可拍) instead of 不宜 — metric ids only.
                    **({"marginal": sorted({c["metric"] for c in conditions_eval
                                            if c.get("id") in marginal_ids})}
                       if marginal else {}),
                    # CL-DATA-80: eligible hours only — ineligible hours carry
                    # no score fields (G=0 -> S_quality=0 by spec §4, tier ✗).
                    **({"s_quality": qe["s_quality"], "tier_v2": qe["tier"]}
                       if qe and qe["eligible"] else {}),
                })
                for cid, state in states.items():
                    day_verdict_counts.setdefault(day_key, {}).setdefault(
                        cid, {"PASS": 0, "FAIL": 0, "UNKNOWN": 0})[state] += 1
                hour_ctxs.append((at, hour_row, astro_row, states, status, capped))
                for row in detail_hour_rows(
                        hour_row, local_stamp, status, conditions_eval,
                        astro_row, states, precise_local, precise_off,
                        local_date=local_date,
                        local_start_min=local_start_min,
                        night_code=night_window_code(
                            contract.get("genre_template"),
                            local_stamp.hour, astro_row),
                        air_quality=aq_assessment):
                    entry.setdefault("detail_hours", []).append(row)
            day_out = []
            condition_by_id = {c["id"]: c for c in conditions_eval}
            for day_key in sorted(days):
                hours_out = days[day_key]["hours"]
                counts = {"GUIDANCE_SATISFIED": 0, "UNFAVORABLE": 0,
                          "NOT_EVALUABLE": 0}
                for h in hours_out:
                    counts[h["status"]] = counts.get(h["status"], 0) + 1
                if counts["GUIDANCE_SATISFIED"]:
                    state = "GUIDANCE_SATISFIED"
                elif counts["NOT_EVALUABLE"] and not counts["UNFAVORABLE"]:
                    state = "NOT_EVALUABLE"
                elif counts["UNFAVORABLE"]:
                    state = "UNFAVORABLE"
                else:
                    state = "NOT_EVALUABLE"
                conditions_day = conditions_day_rows(
                    condition_by_id, day_verdict_counts.get(day_key, {}),
                    len(hours_out))
                capped_hours = days[day_key].get("capped") or set()

                def _recommendable(h):
                    """GUIDANCE_SATISFIED and not haze-capped (CL-PHYS-03 §1)."""
                    return (h["status"] == "GUIDANCE_SATISFIED"
                            and h["local"] not in capped_hours)

                # CL-PHYS-03 §1 follow-up: a day whose every passing hour was
                # haze-capped has NO publishable window. Leaving it
                # GUIDANCE_SATISFIED made the card claim a recommendation with
                # nothing to show, and the day-cell could not print a window
                # (tw-205-P01 2026-12-04 in the 2026-11-27 refresh). Say the
                # truth: no window, not recommendable.
                _good_hours = [h.get("local_precise") or h["local"]
                               for h in hours_out if _recommendable(h)]
                # CL-UI-45 (方案 2S): the same window folded to the :00 hourly
                # buckets the forecast table renders. good_hours keeps the
                # precise stamp (cards print 05:55/16:35); the table gate reads
                # this additive field so a sub-hour stamp never disappears.
                _good_hours_hours = bucket_hours(_good_hours)
                _capped_only = state == "GUIDANCE_SATISFIED" and not _good_hours
                if _capped_only:
                    state = "UNFAVORABLE"
                _marginal_hours = [h.get("local_precise") or h["local"]
                                   for h in hours_out
                                   if h.get("marginal") and _recommendable(h)]
                day_out.append({
                    "local_date": day_key,
                    "state": state,
                    "capped_only": True if _capped_only else None,
                    # CL-DATA-31: good_hours carry the EARLIEST passing
                    # sub-hour instant (local_precise) when one was computed —
                    # never a bucket-start stamp earlier than the light window.
                    "good_hours": _good_hours,
                    # Additive: the :00 buckets that CONTAIN the good_hours
                    # stamps (05:55 -> 05:00? no: floor keeps the containing
                    # bucket only when the stamp is within it; 05:55 is inside
                    # the 05:00 bucket).
                    "good_hours_hours": _good_hours_hours,
                    # CL-PHYS-05 §2: the near-miss (○ 可拍) subset of the
                    # published window — a marginal hour is still a shootable
                    # hour, it just never carries 推薦. Empty unless a
                    # declared marginal band actually fired that day.
                    "marginal_hours": _marginal_hours,
                    # CL-DATA-80: per-hour QUALITY-engine scores for the same
                    # eligible buckets (additive; legacy consumers read
                    # good_hours unchanged).
                    **({"good_hours_v2": [
                        {"local": h.get("local_precise") or h["local"],
                         "s_quality": h["s_quality"], "tier_v2": h["tier_v2"]}
                        for h in hours_out
                        if _recommendable(h)
                        and "s_quality" in h]}
                       if engine_v2 else {}),
                    "hour_counts": counts,
                    "conditions": conditions_day,
                })
            def _snapshot(ctx):
                if ctx is None:
                    return None
                snap_at, snap_row, snap_astro, snap_states, snap_status, *_rest = ctx
                snap_local_date = (snap_at + timedelta(hours=local_offset)).date()
                snap_local_start = ((snap_at + timedelta(hours=local_offset)).hour * 60)
                return {
                    "utc": snap_row["valid_at_utc"],
                    "local": (snap_at + timedelta(hours=local_offset)).strftime("%Y-%m-%d %H:%M"),
                    "status": snap_status,
                    "conditions": [
                        {"id": c["id"], "metric": c["metric"],
                         "tier": c.get("condition_tier") or "MAIN", "role": c.get("role"),
                         "operator": c.get("operator") or "none",
                         "threshold": c.get("threshold"),
                         "value": condition_value(c, snap_row["values"], snap_astro,
                                                  local_date=snap_local_date,
                                                  local_start_min=snap_local_start),
                         "verdict": snap_states[c["id"]]}
                        for c in conditions_eval],
                }

            now_ctx = next((c for c in hour_ctxs if c[0] >= generated_at), None)
            # CL-PHYS-03 §1: the next recommendable hour is never a haze-capped
            # hour (it stays shootable, it is not 推薦).
            good_ctx = next((c for c in hour_ctxs
                             if c[4] == "GUIDANCE_SATISFIED"
                             and not (len(c) > 5 and c[5])), None)
            live = {"now": _snapshot(now_ctx), "next_good": _snapshot(good_ctx)}
            place_out["opportunities"].append({
                "opportunity_id": oid,
                "name_i18n": doc.get("name_i18n") or {},
                "genre_template": contract.get("genre_template"),
                "condition_contract_id": contract.get("contract_id"),
                "condition_contract_sha256": contract_sha,
                # CL-DATA-80: which evaluation engine produced this record.
                "engine": ("legacy_boolean" if not engine_v2
                           else "quality_engine_v2"),
                # S_rank = AGLI^0.35 * S_quality_best^0.65 (spec §4) over the
                # eligible hours of the 168h window; null when the place has no
                # AGLI (scoring paused) or no eligible hour.
                "s_rank": ({
                    "agli": agli_by_place.get(doc["place_id"]),
                    "s_quality_best": best_s_quality,
                    "value": quality_engine.s_rank(
                        agli_by_place.get(doc["place_id"]), best_s_quality),
                } if engine_v2 and best_s_quality is not None else None),
                "days": day_out,
                "live": live,
            })
            place_detail["opportunities"].append({
                "opportunity_id": oid,
                "name_i18n": doc.get("name_i18n") or {},
                "genre_template": contract.get("genre_template"),
                # CL-PHYS-03 §1: which hour buckets were haze-capped (shootable
                # but below 推薦). Exposed here — the details artifact is not
                # schema-gated — so the cap is observable without re-deriving
                # it, while the published bundle keeps its v0.1 shape.
                "days": [{"local_date": key, "hours": days[key]["detail_hours"],
                          "capped_hours": sorted(days[key].get("capped") or ()),
                          # CL-PHYS-05 §2: the near-miss (○ 可拍) hours, for
                          # the same reason capped_hours is published here.
                          "marginal_hours": sorted(days[key].get("marginal") or ())}
                         for key in sorted(days)],
                "live": live,
            })
            if place_out["place_id"] is None:
                place_out["place_id"] = doc["place_id"]
        place_out["name_i18n"] = names.get(place_out["place_id"], {})
        places_out.append(place_out)
        place_key = place_out["place_id"] or f"coord-{lat:.4f}-{lon:.4f}"
        place_detail["place_id"] = place_out["place_id"]
        place_detail["name_i18n"] = place_out["name_i18n"]
        place_detail["generated_at"] = generated_iso
        # CL-UI-08 provenance: the sub-hour sampling regime used for the
        # narrow astro window metrics (evaluations-details is not
        # schema-gated; evaluations-latest.json keeps its v0.1 shape).
        place_detail["astro_sampling"] = ASTRO_SAMPLING_PROVENANCE
        entry = detail_docs.get(place_key)
        if entry is None:
            detail_docs[place_key] = {"detail": place_detail, "groups": [
                {"coordinate": [lat, lon], "coordinate_source": group["source"],
                 "opportunity_ids": [o["opportunity_id"]
                                     for o in place_detail["opportunities"]]}]}
        else:
            entry["detail"]["opportunities"].extend(place_detail["opportunities"])
            entry["groups"].append(
                {"coordinate": [lat, lon], "coordinate_source": group["source"],
                 "opportunity_ids": [o["opportunity_id"]
                                     for o in place_detail["opportunities"]]})
        time.sleep(0.25)

    details_dir = Path(arguments.details_dir)
    details_dir.mkdir(parents=True, exist_ok=True)
    for place_key, entry in detail_docs.items():
        place_detail = entry["detail"]
        # CL-UI-25 merge provenance: when one place_id covers several
        # coordinate groups, the detail doc keeps the FIRST group's coordinate
        # at file level and annotates every opportunity (and a
        # coordinate_groups manifest) with the coordinate it was actually
        # evaluated at — never a silent overwrite of the earlier group.
        if len(entry["groups"]) > 1:
            for opp in place_detail["opportunities"]:
                group = next((g for g in entry["groups"]
                              if opp["opportunity_id"] in g["opportunity_ids"]), None)
                if group is not None:
                    opp["coordinate"] = group["coordinate"]
                    opp["coordinate_source"] = group["coordinate_source"]
            place_detail["coordinate_groups"] = [
                {"coordinate": g["coordinate"],
                 "coordinate_source": g["coordinate_source"],
                 "opportunity_ids": g["opportunity_ids"]}
                for g in entry["groups"]]
        (details_dir / f"{place_key}.json").write_text(
            json.dumps(place_detail, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8")

    # CL-CI-143: a run's provider cost is CHUNKS, not places — say so once, so
    # an operator can tell a batched run from a degraded one at a glance.
    print("BATCH_FETCH_SUMMARY chunk_size=%d coordinate_groups=%d "
          "forecast_requests=%d air_quality_requests=%d"
          % (_batch_size, len(_ordered_groups),
             adapter.REQUEST_COUNTS["forecast"],
             adapter.REQUEST_COUNTS["air_quality"]))

    # CL-CI-36: a place_id spanning several coordinate groups (CL-UI-25) must
    # appear ONCE in the published places list — the CL-UI-25 fix merged the
    # detail docs but left places_out with one entry per group, so the bundle
    # carried duplicate place rows (tw-002/us-005/us-011/us-013 each twice in
    # the 2026-11-12 cron bundle) and place_count overstated the product.
    # Merge by place_id: keep the first group's coordinate/provenance and
    # append later groups' opportunities (detail side already records the
    # per-opportunity coordinate in evaluations-details).
    merged_places = {}
    place_order = []
    for place_out in places_out:
        pid = place_out["place_id"]
        if pid in merged_places:
            merged_places[pid]["opportunities"].extend(place_out["opportunities"])
        else:
            merged_places[pid] = place_out
            place_order.append(pid)
    places_out = [merged_places[pid] for pid in place_order]

    # CL-CI-141 §1 reconciliation: anything scoped in that never became a
    # place row and was not already named gets a reason too. This is the
    # catch-all that makes a silent drop impossible — if the count moves, a
    # line in the log (and an entry here) explains it.
    evaluated_place_ids_out = {place_out["place_id"] for place_out in places_out}
    for place_id in in_scope_place_ids:
        if place_id in evaluated_place_ids_out:
            continue
        note_skipped_place(skipped_places, place_id, SKIP_NO_FORECAST,
                           detail="NOT_EVALUATED")
    # §3 resilience: a single named drop leaves the run PASS (the loss is
    # visible above); a region with NO surviving place is a hard failure.
    dropped_regions = regions_fully_dropped(in_scope_place_ids, skipped_places)
    run_status = "FAIL" if dropped_regions else "PASS"

    bundle = {
        "evaluation_bundle_version": BUNDLE_VERSION,
        "generated_at": generated_iso,
        "forecast_hours": arguments.forecast_hours,
        "guidance_only": True,
        "live_recommendation": False,
        "calibration_status": "PROVISIONAL_THRESHOLDS",
        "provider": {
            "name": "Open-Meteo",
            "licence": "CC BY 4.0",
            "urls": {"terms": "https://open-meteo.com/en/terms",
                     "licence": "https://open-meteo.com/en/licence"},
        },
        "limitations_i18n": {
            "zh-TW": "評估結果為 GUIDANCE 参考：門檻為 provisional/approved 題材模板值，"
                     "未經實拍校準，永不構成 FAVORABLE 保證。花季窗口由 seasonal-calendar"
                     ".json 例年窗/今年實況窗計算（owner 維護）；倒影題材水面狀態由風速/降水/"
                     "氣溫派生三級（鏡面/可拍/不宜），瀑布題材水量由過去 72h 累積雨量派生三級（枯水/平水/豐水，provisional 映射），潮汐決定型岸邊景點（天空之鏡類）誠實降級"
                     "為不可評估、拍攝前請自行查潮汐表。鳴門漩渦題材的大潮帶由朔望天文代理判定，精確潮流時刻請查官方潮見表。天氣為網格預報，不代表拍攝點實況。",
            "en": "Results are GUIDANCE only: thresholds are provisional/approved "
                  "genre-template values, not calibrated against real shoots, and never "
                  "constitute a FAVORABLE guarantee. Seasonal windows are computed from "
                  "seasonal-calendar.json (owner-maintained typical/current-season "
                  "windows); the reflection water-surface state is a derived three-level "
                  "proxy (mirror/shootable/unfit) from wind, precipitation and air "
                  "temperature, and tide-decided shoreline subjects degrade honestly to "
                  "not-evaluatable — check the tide table yourself before shooting. "
                  "Waterfall flow state is a derived three-level proxy (low/mid/high) "
                  "from the trailing 72h accumulated precipitation, and the Naruto "
                  "whirlpool spring-tide band is judged from the syzygy astronomy proxy "
                  "(exact current hours: official tide table). "
                  "Weather is grid forecast data, not on-site conditions.",
            "ja": "評価結果はGUIDANCE参考値です: 閾値は暫定/承認済みテンプレート値で、"
                  "実写検証されておらず、FAVORABLE保証にはなりません。開花窗口は"
                  "seasonal-calendar.json（例年窓・当年窓、owner管理）から算出。水面状態は"
                  "風速・降水・気温からの3段階派生（鏡面/撮影可/不適）。潮位で決まる海岸"
                  "被写体は誠実にnot_evaluatableへ降格 — 撮影前に干潮表を自身で確認して"
                  "ください。滝の水量状態は直前72h累積雨量からの3段階派生（low/mid/high）、"
                  "鳴門渦潮の大潮帯は朔望の天文代理で判定（正確な時刻は公式潮見表）。"
                  "天気はグリッド予報であり現地実況ではありません。",
        },
        "place_count": len(places_out),
        "opportunity_count": sum(len(p["opportunities"]) for p in places_out),
        "fetch_failures": failures,
        "skipped": skipped,
        # CL-CI-141 §2: NEW top-level field. A place this run could not
        # evaluate is named here with a reason — empty array when none.
        "skipped_places": skipped_places,
        "provider_runs_count": len(provider_runs),
        "places": places_out,
    }
    output = Path(arguments.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + "\n",
                      encoding="utf-8")
    archive = Path(arguments.archive)
    archive.mkdir(parents=True, exist_ok=True)
    stamp = generated_at.strftime("%Y%m%dT%H%M%SZ")
    (archive / f"bundle-{stamp}.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"status": run_status, "places": len(places_out),
                      "opportunities": bundle["opportunity_count"],
                      "failures": len(failures),
                      "skipped": len(skipped),
                      # CL-CI-141: the drops are part of the summary line, and
                      # every one of them was already named on its own
                      # SKIPPED_PLACE line above.
                      "skipped_places": skipped_places,
                      "dropped_regions": dropped_regions,
                      "bytes": output.stat().st_size}))
    if dropped_regions:
        print("EVALUATION_REGION_DEAD: every place dropped in region(s) %s — "
              "a whole-region loss is a hard failure, not a transient "
              "(see the SKIPPED_PLACE lines)" % ",".join(dropped_regions),
              file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Batch Open-Meteo forecast adapter for V2 opportunity evaluation.

Extends the scoped open_meteo_hourly pilot adapter to a batch, multi-place
research pipeline authorized by the owner (2026-10-26). Noncommercial
Open-Meteo use per the pilot gate terms review; no fabricated values.

Two calls per place:
- /v1/forecast: pilot ten fields + pressure-level vars (925/850 hPa) +
  legacy total cloudcover + visibility.
- /v1/air-quality: aerosol_optical_depth (CAMS 550 nm) plus the CL-PHYS-08
  surface particulate fields pm2_5 and dust (µg/m³) from the same CAMS
  product and the same hourly axis.

Derived quantities (documented approximations, never raw passthrough):
- cloud_cover_mid_and_high = max(mid, high) (worst of the two layers)
- lcl_height_m_agl = 125 * (T2m - Td2m) parcel LCL approximation (m AGL)
- temperature_delta_850_925_c = T850 - T925 (inversion indicator)
Missing cells become state=UNAVAILABLE cells; never zero-filled.
"""
from __future__ import annotations

import hashlib
import os
import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

FORECAST_FIELDS = [
    "temperature_2m", "dew_point_2m", "relative_humidity_2m",
    "cloudcover_low", "cloudcover_mid", "cloudcover_high", "cloudcover",
    "wind_speed_10m", "visibility", "precipitation", "precipitation_probability",
    # CL-DATA-74: snow-line fields for the snow_scene family (snowfall cm/h,
    # snow_depth m). A provider/model that does not carry a field leaves its
    # cells UNAVAILABLE — the derived snow_cover_state then fails closed as
    # UNKNOWN, never a fabricated "no snow".
    "snowfall", "snow_depth",
    "temperature_925hPa", "relative_humidity_925hPa",
    "temperature_850hPa", "relative_humidity_850hPa", "wind_speed_850hPa",
    "temperature_700hPa", "relative_humidity_700hPa", "wind_speed_700hPa",
    "temperature_600hPa", "relative_humidity_600hPa", "wind_speed_600hPa",
]
# CL-PHYS-08: the Air Quality API returns the surface particulate fields on the
# SAME hourly axis as aerosol_optical_depth (one CAMS request, one response), so
# the two extra fields ride the existing per-place request with no additional
# round trip. They are emitted as their own per-hour cells:
#   pm_2_5  µg/m³ (CAMS surface PM2.5)
#   dust    µg/m³ (CAMS dust component of PM)
AQ_FIELDS = ["aerosol_optical_depth", "pm2_5", "dust"]
# CL-DATA-06: the CAMS AOD product behind the Open-Meteo air-quality API is
# hard-capped at 168 hours (7 days) — requesting more than 168 is a 400
# provider error, so the AQ call is always clamped to this bound while the
# forecast call may span up to 384 hours. Hours past the clamp keep their
# forecast fields and carry aod_550nm=UNAVAILABLE (never zero-filled).
AQ_MAX_FORECAST_HOURS = 168
# CL-VIS-SRC: the model leg this adapter's visibility comes from.
#
# `/v1/forecast` above is called with NO `models=` parameter, so Open-Meteo
# resolves visibility (like every other field here) from its best_match chain —
# an unclamped series that can report 60+ km. The legacy shard producer
# (`fetch_data.OPEN_METEO_WEATHER_MODEL`) pins `gfs_seamless`, whose visibility
# field is clamped at 24 140 m (15 statute miles). The two paths publish the
# same parameter name and different products, so the value carries this marker
# from the moment it is normalised: a consumer may only print the
# 「≥ 24 km（資料上限）」 cap label for a KNOWN, capped leg, never for a
# best_match value and never for a value whose leg is unknown.
VISIBILITY_SOURCE = "best_match"
FORECAST_MAX_HOURS = 384  # Open-Meteo forecast API ceiling (16 days)
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
# A per-request wall clock. urllib applies it to every blocking socket
# operation (connect and read alike), so a black-holed peer costs at most this
# much per attempt instead of the OS default. 30 s was too generous: with the
# three transport attempts a single dead place could burn ~96 s, and 459 of
# them silently stalled a whole workflow for hours (the 2026-11-27 run sat in
# "Run batch evaluation" for 55 min with no progress). A 168 h payload is a few
# hundred KB, so 12 s is ample.
TIMEOUT_S = 12
# CL-CI-143: ONE request can carry many coordinates. Open-Meteo accepts
# comma-separated `latitude=`/`longitude=` lists on /v1/forecast and
# /v1/air-quality and answers with a JSON ARRAY whose entries follow the
# requested order (documented provider contract; see CL-DATA-124's
# fetch_data.prefetch_weather_batches for the same request shape). 468
# coordinate groups therefore cost 19 forecast round trips instead of 468 —
# measured live: 25 coordinates x 168 h = ~500 KB in ~3.2 s.
BATCH_SIZE = int(os.environ.get("CL_EVAL_BATCH_SIZE", "25"))
# CL-CI-146: the Air Quality endpoint is cheap per coordinate but slow per body:
# three aerosol series per hour (AOD, PM2.5, dust). Measured on 60 coordinates:
# AQ batch 25 → 18.0 s, AQ batch 10 → 22.7 s, so a SMALLER AQ batch is slower
# (each extra round trip costs more than the per-body gain). The size stays 25
# by default and is tunable per environment; the separation exists so an AQ
# outage can be throttled without touching the forecast leg.
AQ_BATCH_SIZE = int(os.environ.get("CL_EVAL_AQ_BATCH_SIZE", "25"))
# A batch body is N x a per-place body, so its read ceiling and wall clock are
# larger. 25 x 168 h x 24 fields measured ~0.5 MB / 3.2 s; 60 s covers a slow
# provider without letting one chunk eat the run budget.
BATCH_TIMEOUT_S = 60
MAX_BATCH_BODY_BYTES = 32 * 1024 * 1024
# Each echoed coordinate is snapped to its model grid cell (~0.25 deg step), so
# a correct echo may sit up to ~0.14 deg from the request. Anything past this
# is not the coordinate we asked for and must not be attributed to the place.
BATCH_COORDINATE_TOLERANCE_DEG = 0.5
# Belt and braces: a whole-run budget. When the provider degrades globally,
# failing fast with a named error beats a silent hour-long stall.
# CL-CI-143: with batched fetching a full 459-place run measured 457 s locally
# (network leg ~145 s of it), so the budget can be tight enough to be
# meaningful: 1200 s is 2.6x the measured run (headroom for a 2-core CI runner)
# while still failing loudly long before the 2400 s that let run #88 die at
# 397/468 places after 14 fetch failures.
# Override with CL_EVAL_RUN_BUDGET_S when running a different slice.
RUN_BUDGET_S = int(os.environ.get("CL_EVAL_RUN_BUDGET_S", "1200"))
# CL-CI-147: the 19 chunk requests of a full run are independent provider
# round trips, so they overlap. The provider is the shared resource, not this
# machine: FOUR is the ceiling, and it is a ceiling on REQUESTS IN FLIGHT, not
# on throughput — a worker cannot make a chunk faster, it only queues another
# one at the provider. Measured on 2026-12-01 (468 coordinate groups, 168 h):
# 111 s of provider time at one worker, and the whole 459-place run went
# 383 s -> 301 s with zero dropped places.
# Open-Meteo counts a multi-coordinate request as one call per LOCATION
# (X-RateLimit-Limit: 5000/h): a 25-coordinate chunk costs 25 calls, so four
# workers raise the per-minute location rate proportionally. 19 chunks x 25 =
# 475 locations per endpoint per run; at 4 in flight a probe on a partly-spent
# hourly quota dropped 150 of 468 air-quality locations to 429, while 3 in
# flight dropped 18. Three keeps most of the wall-clock win (fetch leg 120.8 s
# -> ~60 s) without walking into the limiter, so THREE ships as the default;
# 4-8 stay available for a known-clean quota via CL_EVAL_FETCH_WORKERS. A day
# that answers 429 still costs the same: the per-chunk backoff below is unchanged
# and a chunk that exhausts it drops only its own coordinates.
FETCH_WORKERS = max(1, int(os.environ.get("CL_EVAL_FETCH_WORKERS", "3")))
# The per-chunk courtesy pause the sequential path always had (forecast ->
# 0.25 s -> air quality, and 0.25 s between AQ sub-chunks). It is pacing WITHIN
# a worker: it is kept verbatim so one worker alone issues exactly the request
# rhythm the sequential loop did.
CHUNK_PACING_S = 0.25
# CL-CI-147: ONE deadline for the whole run, shared by every worker — never a
# deadline per worker (N workers must not buy N budgets). evaluate_batch sets
# this to its own `_run_started + RUN_BUDGET_S` before it starts fetching; a
# worker that finds the deadline passed publishes RUN_BUDGET_EXCEEDED for the
# coordinates it would have carried and issues no request at all. None means
# "no adapter-side deadline" (a standalone fetch_places call, and the tests).
RUN_DEADLINE_MONOTONIC = None
# Concurrency bookkeeping so a test can prove the worker count is honoured:
# `peak` never exceeds FETCH_WORKERS, and a chunk is counted as in flight for
# exactly the span in which it holds a provider request.
IN_FLIGHT = {"current": 0, "peak": 0}
IN_FLIGHT_LOCK = threading.Lock()

MAX_BODY_BYTES = 3 * 1024 * 1024
RETRIEVAL_FRESHNESS_S = 21600  # same operational cache-age bound as the pilot


class FetchFailure(Exception):
    pass


def _get_json(url, params, attempts=3, timeout=None, max_bytes=None):
    """GET one Open-Meteo response as JSON, with retry/backoff.

    CL-CI-143: `timeout` / `max_bytes` are per-call because a batched request
    carries many places (larger body, longer provider assembly time) while the
    single-place path keeps its tight 12 s / 3 MB bounds.
    """
    query = urllib.parse.urlencode(params)
    target = f"{url}?{query}"
    read_timeout = TIMEOUT_S if timeout is None else timeout
    read_ceiling = MAX_BODY_BYTES if max_bytes is None else max_bytes
    request = urllib.request.Request(target, headers={"User-Agent": "ChaseLights-v2-evaluation/0.1 research"})
    last_error = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=read_timeout) as response:
                status = response.status
                raw = response.read(read_ceiling + 1)
            if len(raw) > read_ceiling:
                raise FetchFailure("OVERSIZED_BODY")
            if status != 200:
                raise FetchFailure(f"HTTP_{status}")
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise FetchFailure("NOT_JSON") from error
            # A multi-coordinate answer is a LIST; only a dict carries the
            # provider's own {"error": true} envelope.
            if isinstance(payload, dict) and payload.get("error"):
                raise FetchFailure("PROVIDER_ERROR:" + str(payload.get("reason", ""))[:80])
            digest = hashlib.sha256(raw).hexdigest()
            return payload, target, digest
        except FetchFailure as error:
            code = str(error)
            last_error = error
            # 5xx and transport errors are retried with backoff; 4xx are not.
            if code.startswith("HTTP_5") or code.startswith("TRANSPORT_"):
                time.sleep(2 * (attempt + 1))
                continue
            raise
        except urllib.error.HTTPError as error:
            # CL-CI-143: urlopen RAISES HTTPError for any non-2xx, so the
            # `status != 200` branch above never sees them. Naming the real
            # code is what lets the batch splitter tell a rejected coordinate
            # (4xx -> worth isolating) from a provider outage (5xx/429 -> the
            # whole chunk is unhappy, splitting only multiplies round trips).
            status = int(getattr(error, "code", 0) or 0)
            last_error = FetchFailure(f"HTTP_{status}")
            if status == 429 or status >= 500:
                time.sleep(2 * (attempt + 1))
                continue
            raise last_error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_error = FetchFailure(f"TRANSPORT_{type(error).__name__}")
            time.sleep(2 * (attempt + 1))
    raise last_error


def _cell(value, unit, *, integer=False, minimum=None, maximum=None, source=None):
    """One normalised cell.

    `source` is the provenance marker of the model leg the value came from
    (CL-VIS-SRC). It rides the cell itself — never the hour row — so a value
    copied, merged or re-published downstream cannot lose the leg it was
    fetched from, and no consumer has to guess it from the field name.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return {"value": None, "unit": unit, "state": "UNAVAILABLE", "reason_code": "NULL_OR_INVALID"}
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        return {"value": None, "unit": unit, "state": "UNAVAILABLE", "reason_code": "OUT_OF_RANGE"}
    cell = {"value": value, "unit": unit, "state": "AVAILABLE", "reason_code": None}
    if source is not None:
        cell["source"] = source
    return cell


def _km(value):
    return None if value is None else value / 1000.0


def _lcl_height_m(t_c, td_c):
    if t_c is None or td_c is None:
        return None
    spread = t_c - td_c
    if spread < 0:
        return None  # super-saturated input: refuse rather than clamp
    return 125.0 * spread


def _lcl_cell(t_c, td_c):
    """LCL cell, keeping a REFUSED (supersaturated) input distinguishable.

    A negative T2m − Td2m spread means the air is at or beyond saturation:
    the parcel LCL is undefined, but the condition is itself the fog
    signature. Tagging the refusal (instead of the generic NULL_OR_INVALID)
    lets the evaluation layer fail the In-Cloud gate CLOSED on it, rather
    than mistaking the refusal for a merely absent observation.
    """
    if t_c is None or td_c is None:
        return _cell(None, "m", minimum=0)
    if t_c - td_c < 0:
        return {"value": None, "unit": "m", "state": "UNAVAILABLE",
                "reason_code": "SUPERSATURATED"}
    return _cell(_lcl_height_m(t_c, td_c), "m", minimum=0)


# CL-CI-21 fail-closed: no horizon default — every caller states the horizon
# explicitly; a missing argument raises instead of silently regressing to 72h.
def _require_horizon(forecast_hours, caller):
    if not isinstance(forecast_hours, int) or forecast_hours < 1:
        raise ValueError(
            f"{caller} requires an explicit positive forecast_hours, got {forecast_hours!r}")


def _forecast_params(lat, lon, forecast_hours):
    """The per-coordinate forecast request (one place)."""
    return {
        "latitude": f"{lat:.6f}", "longitude": f"{lon:.6f}",
        "forecast_hours": str(forecast_hours), "past_hours": "0",
        "timezone": "GMT", "timeformat": "unixtime", "cell_selection": "land",
        "temperature_unit": "celsius", "wind_speed_unit": "ms",
        "precipitation_unit": "mm", "hourly": ",".join(FORECAST_FIELDS),
    }


def _aq_params(lat, lon, forecast_hours):
    """The per-coordinate air-quality request (one place)."""
    return {
        "latitude": f"{lat:.6f}", "longitude": f"{lon:.6f}",
        # CL-DATA-06: AOD source ceiling — never request past 168h.
        "forecast_hours": str(min(forecast_hours, AQ_MAX_FORECAST_HOURS)),
        "timezone": "GMT",
        "hourly": ",".join(AQ_FIELDS),
    }


def _canonical_url(url, params):
    """The request URL for one coordinate, in the exact single-place form.

    A batched artifact still names the request IT stands for, one coordinate at
    a time, so provider provenance in the bundle is byte-for-byte what the
    single-place path publishes (CL-CI-143: batching must not change the
    artifact, only how many round trips produce it).
    """
    return f"{url}?{urllib.parse.urlencode(params)}"


def fetch_place(lat, lon, forecast_hours):
    """Return a normalized RAW_ONLY artifact for one coordinate."""
    _require_horizon(forecast_hours, "fetch_place")
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    forecast_params = _forecast_params(lat, lon, forecast_hours)
    aq_params = _aq_params(lat, lon, forecast_hours)
    forecast, forecast_url, forecast_sha = _get_json(FORECAST_URL, forecast_params)
    time.sleep(0.25)
    aq, aq_url, aq_sha = _get_json(AQ_URL, aq_params)
    return _artifact_from_payload(lat, lon, forecast, forecast_url, forecast_sha,
                                  aq, aq_url, aq_sha, retrieved_at)


def _aq_series_by_time(aq, field):
    """Index ONE air-quality hourly field by UTC-hour ISO key (CL-PHYS-08).

    The AQ API returns "YYYY-MM-DDTHH:00" (no zone marker) while the forecast
    axis is epoch seconds, so every field is normalised through this one
    mapping. A field the provider does not return (or a shorter series) simply
    yields fewer keys: those hours have no entry and their cells stay
    UNAVAILABLE downstream — never zero-filled (a 0 µg/m³ PM2.5 reads as
    pristine air). An AQ payload that failed to fetch entirely (aq is None in
    the batch path) maps to {} for the same reason.
    """
    hourly = aq.get("hourly") if isinstance(aq, dict) else None
    if not isinstance(hourly, dict):
        return {}
    times = hourly.get("time")
    series = hourly.get(field)
    if not isinstance(times, list) or not isinstance(series, list):
        return {}
    indexed = {}
    for stamp, value in zip(times, series):
        if isinstance(stamp, str):
            indexed[stamp.replace("Z", "") + "Z"] = value
    return indexed


def _artifact_from_payload(lat, lon, forecast, forecast_url, forecast_sha,
                           aq, aq_url, aq_sha, retrieved_at):
    """Normalize ONE location's forecast + air-quality payloads into an artifact.

    CL-CI-143: extracted verbatim from fetch_place so the single-place path and
    the batch path assemble the SAME artifact from the same provider payloads —
    the hourly variable list, units and Cell shape cannot drift between them.
    """
    hourly = forecast["hourly"]
    times = hourly["time"]
    if not times or any(not isinstance(t, int) for t in times):
        raise FetchFailure("INVALID_TIME_AXIS")
    for earlier, later in zip(times, times[1:]):
        if later - earlier != 3600:
            raise FetchFailure("NON_CONTIGUOUS_HOURS")
    # CL-PHYS-08: every AQ field is indexed through the SAME axis mapping, so a
    # field the provider omits leaves its own cells UNAVAILABLE (never a 0
    # that would read as pristine air), and the 168 h AQ ceiling keeps
    # pm_2_5/dust exactly as unavailable as aod_550nm past it.
    aod_by_time = _aq_series_by_time(aq, "aerosol_optical_depth")
    pm25_by_time = _aq_series_by_time(aq, "pm2_5")
    dust_by_time = _aq_series_by_time(aq, "dust")
    hours = []
    for index, t in enumerate(times):
        values = {
            "temperature_2m": _cell(_at(hourly, "temperature_2m", index), "°C"),
            "dew_point_2m": _cell(_at(hourly, "dew_point_2m", index), "°C"),
            "relative_humidity_2m": _cell(_at(hourly, "relative_humidity_2m", index), "%", minimum=0, maximum=100),
            "cloud_cover_low": _cell(_at(hourly, "cloudcover_low", index), "%", minimum=0, maximum=100),
            "cloud_cover_mid": _cell(_at(hourly, "cloudcover_mid", index), "%", minimum=0, maximum=100),
            "cloud_cover_high": _cell(_at(hourly, "cloudcover_high", index), "%", minimum=0, maximum=100),
            "cloud_cover_total": _cell(_at(hourly, "cloudcover", index), "%", minimum=0, maximum=100),
            "wind_speed_10m": _cell(_at(hourly, "wind_speed_10m", index), "m/s", minimum=0),
            "visibility": _cell(_km(_at(hourly, "visibility", index)), "km", minimum=0,
                                source=VISIBILITY_SOURCE),
            "precipitation": _cell(_at(hourly, "precipitation", index), "mm", minimum=0),
            "precipitation_probability": _cell(_at(hourly, "precipitation_probability", index), "%", minimum=0, maximum=100),
            # CL-DATA-74: snow fields (Open-Meteo units: snowfall cm/h,
            # snow_depth m). Cells stay UNAVAILABLE when the provider omits
            # them — fail-closed downstream, never zero-filled.
            "snowfall": _cell(_at(hourly, "snowfall", index), "cm", minimum=0),
            # CL-DATA-78 Phase 1 ETL standard (spec-quality-engine.md Â§2):
            # Open-Meteo snow_depth is metres; the standard key is cm
            # (value * 100). Replaces the legacy metre-valued `snow_depth`
            # cell — no numeric contract threshold ever referenced the old
            # field (CL-DATA-75 unit audit), the snow_cover_state derivation
            # is a >0 gate and unit-invariant.
            "snow_depth_cm": _cell(
                None if _at(hourly, "snow_depth", index) is None
                else _at(hourly, "snow_depth", index) * 100.0, "cm", minimum=0),
            "relative_humidity_925hpa": _cell(_at(hourly, "relative_humidity_925hPa", index), "%", minimum=0, maximum=100),
            "relative_humidity_850hpa": _cell(_at(hourly, "relative_humidity_850hPa", index), "%", minimum=0, maximum=100),
            "wind_speed_850hpa": _cell(_at(hourly, "wind_speed_850hPa", index), "m/s", minimum=0),
            "relative_humidity_700hpa": _cell(_at(hourly, "relative_humidity_700hPa", index), "%", minimum=0, maximum=100),
            "relative_humidity_600hpa": _cell(_at(hourly, "relative_humidity_600hPa", index), "%", minimum=0, maximum=100),
            "wind_speed_700hpa": _cell(_at(hourly, "wind_speed_700hPa", index), "m/s", minimum=0),
            "wind_speed_600hpa": _cell(_at(hourly, "wind_speed_600hPa", index), "m/s", minimum=0),
            "aod_550nm": _cell(
                aod_by_time.get(
                    datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:00Z")),
                "1", minimum=0, maximum=5),
            # CL-PHYS-08: surface particulate cells on the same hour axis and
            # the same 168 h AQ ceiling. UNAVAILABLE when the provider omits
            # them — never zero-filled (CL-PHYS-08: a missing PM2.5 must not
            # read as pristine air; the physics layer abstains instead).
            "pm_2_5": _cell(
                pm25_by_time.get(
                    datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:00Z")),
                "µg/m³", minimum=0, maximum=2000),
            "dust": _cell(
                dust_by_time.get(
                    datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:00Z")),
                "µg/m³", minimum=0, maximum=2000),
        }
        t925 = _at(hourly, "temperature_925hPa", index)
        t850 = _at(hourly, "temperature_850hPa", index)
        if t925 is not None and t850 is not None:
            delta = t850 - t925
        else:
            delta = None
        values["temperature_delta_850_925_c"] = _cell(delta, "°C")
        t700 = _at(hourly, "temperature_700hPa", index)
        t600 = _at(hourly, "temperature_600hPa", index)
        if t850 is not None and t700 is not None:
            values["temperature_delta_850_700_c"] = _cell(t700 - t850, "°C")
        else:
            values["temperature_delta_850_700_c"] = _cell(None, "°C")
        if t700 is not None and t600 is not None:
            values["temperature_delta_700_600_c"] = _cell(t600 - t700, "°C")
        else:
            values["temperature_delta_700_600_c"] = _cell(None, "°C")
        t2m = _at(hourly, "temperature_2m", index)
        td2m = _at(hourly, "dew_point_2m", index)
        values["lcl_height_m_agl"] = _lcl_cell(t2m, td2m)
        mid = _at(hourly, "cloudcover_mid", index)
        high = _at(hourly, "cloudcover_high", index)
        values["cloud_cover_mid_and_high"] = _cell(
            None if mid is None or high is None else max(mid, high),
            "%", minimum=0, maximum=100)
        hours.append({"valid_at_utc": datetime.fromtimestamp(t, timezone.utc)
                      .isoformat(timespec="seconds").replace("+00:00", "Z"),
                      "values": values})
    return {
        "adapter_version": "open-meteo-batch-0.1",
        "provider": "open-meteo",
        "place_coordinate": {"latitude": lat, "longitude": lon},
        "grid": {"latitude": forecast.get("latitude"), "longitude": forecast.get("longitude"),
                 "elevation_m": forecast.get("elevation")},
        "retrieved_at_utc": retrieved_at,
        "sources": [
            {"source_url": forecast_url, "source_sha256": forecast_sha,
             "kind": "forecast", "fields": FORECAST_FIELDS},
            {"source_url": aq_url, "source_sha256": aq_sha,
             "kind": "air_quality", "fields": AQ_FIELDS},
        ],
        "freshness_policy": {"max_age_seconds": RETRIEVAL_FRESHNESS_S},
        "notes": {
            "visibility": "Open-Meteo returns metres; normalized to km to match metric-vocabulary",
            "lcl_height_m_agl": "125*(T2m-Td2m) parcel approximation, metres above ground",
            "snow_depth_cm": "Open-Meteo snow_depth metres * 100; CL-DATA-78 Phase 1 standard key",
            "cloud_cover_mid_and_high": "max(mid, high) worst-layer",
            "pm_2_5": "CAMS surface PM2.5 via Open-Meteo air-quality, µg/m³; "
                      "UNAVAILABLE past the 168 h AQ ceiling (never 0)",
            "dust": "CAMS dust component of PM, µg/m³; UNAVAILABLE past the "
                    "168 h AQ ceiling (never 0)",
            "temperature_delta_850_925_c": "T850-T925 inversion indicator",
            "temperature_delta_850_700_c": "T850-T700 inversion indicator (mid elevations)",
            "temperature_delta_700_600_c": "T700-T600 inversion indicator (high-mountain spots)",
            "relative_humidity_700hpa": "elevation-bound lower-layer humidity",
            "relative_humidity_600hpa": "elevation-bound upper-layer humidity",
            "wind_speed_600hpa": "elevation-bound boundary-layer wind (high-mountain spots)",
            "wind_speed_700hpa": "elevation-bound boundary-layer wind (mid elevations)",
        },
        "hours": hours,
    }


# ---------------------------------------------------------------------------
# CL-CI-143 — multi-coordinate fetching.
#
# Open-Meteo answers one request carrying N comma-separated coordinates with a
# JSON ARRAY of N responses in REQUEST ORDER. The splitter below therefore maps
# by INDEX (the echoed coordinate is snapped to its model grid cell and is not
# a lookup key), and refuses any chunk whose element count does not match the
# request exactly — a mismatch drops the chunk to a size that can be diagnosed,
# never onto a neighbour's weather.
#
# Per-place failure semantics survive batching in three layers:
#   1. one bad ELEMENT (missing/!dict hourly, impossible coordinate echo) marks
#      only that place FETCH_FAILED;
#   2. a chunk-level provider error (HTTP 4xx/5xx, transport, count mismatch) is
#      bisected in halves down to single coordinates, so one malformed
#      coordinate cannot take its 24 neighbours down with it;
#   3. a single coordinate that still fails is reported as that place's
#      FetchFailure, exactly like the per-place path.
# ---------------------------------------------------------------------------
def _coordinate_lists(coords):
    return (",".join(f"{lat:.6f}" for lat, _lon in coords),
            ",".join(f"{lon:.6f}" for _lat, lon in coords))


def _batched_params(params_for_one, coords, forecast_hours):
    """The one-place parameter dict, with the coordinate pair widened to a list.

    Every other field (hourly list, units, timezone, AQ clamp) comes from the
    SAME builder the single-place path uses, so a batch cannot silently request
    a different variable set or unit than a single fetch.
    """
    params = params_for_one(coords[0][0], coords[0][1], forecast_hours)
    params["latitude"], params["longitude"] = _coordinate_lists(coords)
    return params


def _location_rows(payload, count, kind):
    """Split a multi-location response into exactly `count` rows, in order."""
    if isinstance(payload, dict):
        rows = [payload]
    elif isinstance(payload, list):
        rows = list(payload)
    else:
        raise FetchFailure(f"{kind}_MALFORMED_PAYLOAD")
    if len(rows) != count:
        raise FetchFailure(f"{kind}_COUNT_MISMATCH:{len(rows)}!={count}")
    return rows


def _coordinate_drift(row, lat, lon):
    """Degrees between the requested coordinate and the response's echo, or None."""
    echoed_lat, echoed_lon = row.get("latitude"), row.get("longitude")
    if echoed_lat is None or echoed_lon is None:
        return None
    try:
        return max(abs(float(echoed_lat) - float(lat)),
                   abs(float(echoed_lon) - float(lon)))
    except (TypeError, ValueError):
        return None


def _element_sha256(row):
    """Digest of ONE location's response element.

    The standalone body of a single-place request is not available inside a
    multi-location response, so this digests the element's canonical JSON. It
    identifies the provider bytes that produced the artifact; it is never
    published in the bundle (only source_url is).
    """
    canonical = json.dumps(row, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _coordinate_specific(failure):
    """True when a chunk failure is plausibly caused by ONE bad coordinate.

    Only those are worth bisecting. A 5xx, a 429, a transport error or a
    provider-wide envelope says the service is unhappy with the request as a
    whole: splitting it would multiply round trips exactly when the provider is
    already failing, so those apply to the chunk as it stands.
    """
    code = str(failure)
    if "COUNT_MISMATCH" in code or "MALFORMED" in code:
        return True
    return code.startswith("HTTP_4") and not code.startswith("HTTP_429")


def _bisect(fetch_chunk, coords, indices, forecast_hours, results, failure):
    """Apply a chunk-level failure to halves, so one bad coordinate stays local."""
    if len(indices) <= 1 or not _coordinate_specific(failure):
        for index in indices:
            results[index] = failure
        return
    middle = len(indices) // 2
    fetch_chunk(coords, indices[:middle], forecast_hours, results)
    fetch_chunk(coords, indices[middle:], forecast_hours, results)


# Round-trip bookkeeping for the run summary (CL-CI-143): a run's cost is
# chunks, not places, and the log should say so. CL-CI-147: workers increment
# it concurrently, so the increment is a locked read-modify-write (a bare `+=`
# can lose a count between two threads).
REQUEST_COUNTS = {"forecast": 0, "air_quality": 0}
REQUEST_COUNTS_LOCK = threading.Lock()


def _count_request(kind):
    with REQUEST_COUNTS_LOCK:
        REQUEST_COUNTS[kind] += 1


def _fetch_forecast_chunk(coords, indices, forecast_hours, results):
    pairs = [coords[i] for i in indices]
    try:
        _count_request("forecast")
        payload, _url, _sha = _get_json(
            FORECAST_URL, _batched_params(_forecast_params, pairs, forecast_hours),
            timeout=BATCH_TIMEOUT_S, max_bytes=MAX_BATCH_BODY_BYTES)
        rows = _location_rows(payload, len(pairs), "FORECAST")
    except FetchFailure as failure:
        _bisect(_fetch_forecast_chunk, coords, indices, forecast_hours,
                results, failure)
        return
    retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    for index, row in zip(indices, rows):
        if not isinstance(row, dict) or not isinstance(row.get("hourly"), dict):
            results[index] = FetchFailure("FORECAST_INVALID_LOCATION_ENTRY")
            continue
        lat, lon = coords[index]
        drift = _coordinate_drift(row, lat, lon)
        if drift is not None and drift > BATCH_COORDINATE_TOLERANCE_DEG:
            results[index] = FetchFailure(
                f"FORECAST_COORDINATE_DRIFT:{drift:.2f}deg")
            continue
        results[index] = {"forecast": row, "retrieved_at": retrieved_at}


def _fetch_aq_chunk(coords, indices, forecast_hours, results):
    pairs = [coords[i] for i in indices]
    try:
        _count_request("air_quality")
        payload, _url, _sha = _get_json(
            AQ_URL, _batched_params(_aq_params, pairs, forecast_hours),
            timeout=BATCH_TIMEOUT_S, max_bytes=MAX_BATCH_BODY_BYTES)
        rows = _location_rows(payload, len(pairs), "AIR_QUALITY")
    except FetchFailure as failure:
        _bisect(_fetch_aq_chunk, coords, indices, forecast_hours, results, failure)
        return
    for index, row in zip(indices, rows):
        if not isinstance(row, dict) or not isinstance(row.get("hourly", {})
                                                      .get("time"), list):
            results[index] = FetchFailure("AIR_QUALITY_INVALID_LOCATION_ENTRY")
            continue
        results[index]["aq"] = row


def _fetch_one_chunk(coords, indices, forecast_hours, results):
    """Fetch ONE chunk: forecast leg, pause, then the air-quality sub-chunks.

    CL-CI-147: this body is the sequential loop's per-chunk work, lifted
    verbatim so a worker runs exactly what the old loop ran — same request
    order, same 0.25 s pacing, same per-place semantics.
    """
    _fetch_forecast_chunk(coords, indices, forecast_hours, results)
    time.sleep(CHUNK_PACING_S)
    survivors = [i for i in indices if isinstance(results[i], dict)]
    # CL-PHYS-08/CL-CI-146: the air-quality call carries three aerosol fields
    # per hour, so a 25-coordinate AQ body takes far longer to generate than
    # the forecast body of the same size (the evaluation run went from ~3 min
    # to 15+ min when pm2_5/dust joined the request). AQ is therefore chunked
    # smaller — the forecast batch size does not change.
    aq_size = max(1, int(AQ_BATCH_SIZE))
    for aq_start in range(0, len(survivors), aq_size):
        aq_indices = survivors[aq_start:aq_start + aq_size]
        _fetch_aq_chunk(coords, aq_indices, forecast_hours, results)
        if aq_start + aq_size < len(survivors):
            time.sleep(CHUNK_PACING_S)


def _run_one_chunk(coords, indices, forecast_hours, results):
    """One worker's turn: honour the shared deadline, then fetch the chunk.

    Only the auction is budgeted. A chunk that has already started is allowed
    to finish (cancelling it mid-flight would not refund the provider's work),
    but no NEW chunk is started past the deadline — so the run's overshoot is
    bounded by one chunk, not by one chunk per worker.
    """
    deadline = RUN_DEADLINE_MONOTONIC
    if deadline is not None and time.monotonic() >= deadline:
        for index in indices:
            results[index] = FetchFailure("RUN_BUDGET_EXCEEDED")
        return
    with IN_FLIGHT_LOCK:
        IN_FLIGHT["current"] += 1
        IN_FLIGHT["peak"] = max(IN_FLIGHT["peak"], IN_FLIGHT["current"])
    try:
        _fetch_one_chunk(coords, indices, forecast_hours, results)
    except FetchFailure as failure:  # pragma: no cover - per-place paths catch first
        for index in indices:
            results[index] = failure
    except Exception as error:  # never let one worker kill the pool
        for index in indices:
            results[index] = FetchFailure(
                f"CHUNK_WORKER_ERROR:{type(error).__name__}")
    finally:
        with IN_FLIGHT_LOCK:
            IN_FLIGHT["current"] -= 1


def _worker_count(chunk_count):
    configured = int(FETCH_WORKERS)
    return max(1, min(configured, chunk_count))


def fetch_places(coords, forecast_hours):
    """Artifacts for several coordinates, BATCH_SIZE coordinates per request.

    Returns a list aligned with `coords`: each element is either the artifact
    dict or the FetchFailure that dropped THAT coordinate only. A whole-run
    caller can therefore keep its per-place SKIPPED_PLACE semantics unchanged.

    CL-CI-147: chunks are fetched by up to FETCH_WORKERS workers at once. Each
    worker writes only its own chunk's indices, so the slot contract (one
    artifact per input coordinate, in input order) is untouched by the
    concurrency; the artifacts are still assembled serially, in input order.
    """
    _require_horizon(forecast_hours, "fetch_places")
    pairs = [(float(lat), float(lon)) for lat, lon in coords]
    results = [None] * len(pairs)
    if not pairs:
        return results
    size = max(1, int(BATCH_SIZE))
    chunks = [list(range(start, min(start + size, len(pairs))))
              for start in range(0, len(pairs), size)]
    workers = _worker_count(len(chunks))
    if workers == 1:
        for indices in chunks:
            _run_one_chunk(pairs, indices, forecast_hours, results)
    else:
        with ThreadPoolExecutor(max_workers=workers,
                                thread_name_prefix="om-fetch") as pool:
            # Chunks are submitted in input order; the pool hands them out as
            # workers free up, which is the auction the deadline governs.
            list(pool.map(lambda indices: _run_one_chunk(
                pairs, indices, forecast_hours, results), chunks))
    artifacts = []
    for index, staged in enumerate(results):
        if not isinstance(staged, dict) or "forecast" not in staged:
            artifacts.append(staged)
            continue
        lat, lon = pairs[index]
        try:
            artifact = _artifact_from_payload(
                lat, lon, staged["forecast"],
                _canonical_url(FORECAST_URL,
                               _forecast_params(lat, lon, forecast_hours)),
                _element_sha256(staged["forecast"]),
                staged.get("aq"),
                _canonical_url(AQ_URL, _aq_params(lat, lon, forecast_hours)),
                (_element_sha256(staged["aq"])
                 if staged.get("aq") is not None else None),
                staged["retrieved_at"])
        except FetchFailure as failure:
            # A malformed payload (bad time axis, non-contiguous hours) drops
            # THIS coordinate only — the same per-place semantics the
            # single-place path has always had.
            artifacts.append(failure)
            continue
        artifacts.append(artifact)
    return artifacts


def fetch_trailing_precipitation(lat, lon, past_hours=72):
    """Trailing hourly precipitation series (CL-DATA-77 river_flow_state).

    One lightweight forecast call with `past_hours` + `forecast_hours=1`: the
    axis is `past_hours` history hours followed by the current hour, so the
    returned list is exactly the `past_hours` hourly precipitation values that
    END at the hour before the horizon start. The batch runner concatenates
    this series with the horizon precipitation cells and derives exact
    trailing-72h windows for every horizon hour (no extrapolation).

    Fail-closed: any missing/non-numeric hourly value stays None in the
    series; windows containing None degrade to UNKNOWN downstream — never a
    fabricated zero. Raises FetchFailure on provider/shape errors like every
    other adapter call.
    """
    if not isinstance(past_hours, int) or past_hours < 1 or past_hours > 92:
        raise ValueError(f"past_hours must be 1..92, got {past_hours!r}")
    params = {
        "latitude": f"{lat:.6f}", "longitude": f"{lon:.6f}",
        "hourly": "precipitation", "past_hours": str(past_hours),
        "forecast_hours": "1", "timezone": "GMT", "timeformat": "unixtime",
        "precipitation_unit": "mm",
    }
    payload, url, sha = _get_json(FORECAST_URL, params)
    hourly = payload.get("hourly") or {}
    times = hourly.get("time")
    series = hourly.get("precipitation")
    if not isinstance(times, list) or not isinstance(series, list):
        raise FetchFailure("INVALID_TRAILING_AXIS")
    if len(times) != past_hours + 1 or len(series) != past_hours + 1:
        raise FetchFailure("TRAILING_AXIS_LENGTH_MISMATCH")
    values = []
    for value in series[:past_hours]:
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value):
            values.append(None)
        else:
            values.append(float(value))
    return values, url, sha


def _at(hourly, key, index):
    series = hourly.get(key)
    if not isinstance(series, list) or index >= len(series):
        return None
    value = series[index]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)

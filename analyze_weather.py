import sys
import os
import json
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from zoneinfo import ZoneInfo
from pathlib import Path

# Production refresh validation trigger: 2026-09-26 12:15 +08
# B42 final validation: catalog manifest + local-midnight daily-summary regression.
from regions import get_spots
from fetch_data import (
    fetch_weather_for_spot,
    fetch_noaa_kp,
    fetch_noaa_kp_series,
    prefetch_air_quality_batches,
    prefetch_visibility_batches,
    prefetch_weather_batches,
    OPEN_METEO_WEATHER_MODEL,
    VISIBILITY_PROVIDER,
    I18N_MESSAGES,
    FACTOR_TEMPLATES,
)

# CL-DATA-124: a run that cannot refresh enough Places is not publishable.
# Overridable for tests and for an owner-ordered one-off run.
WEATHER_MIN_COVERAGE_FRACTION = float(
    os.environ.get("WEATHER_MIN_COVERAGE_FRACTION", "0.95")
)


def _metric_for_theme(item, theme):
    # B59: theme_scores is the current compatibility Theme contract.
    # tag_scores remains in published detail for one deprecation window but
    # production consumers must no longer depend on it.
    scores = item.get("theme_scores") or {}
    return scores.get(theme) or {}


def _metric_for_opportunity(item, opportunity_id):
    return (item.get("opportunity_scores") or {}).get(opportunity_id) or {}


def _window_for_metric(items, best_index, metric_getter):
    if not items:
        return None, None
    best_score = (metric_getter(items[best_index]) or {}).get("score", 0)
    threshold = max(55, best_score - 4)
    left = right = best_index
    while left > 0:
        score = (metric_getter(items[left - 1]) or {}).get("score", -1)
        if score < threshold:
            break
        left -= 1
    while right + 1 < len(items):
        score = (metric_getter(items[right + 1]) or {}).get("score", -1)
        if score < threshold:
            break
        right += 1
    start = items[left].get("time")
    right_metric = metric_getter(items[right]) or {}
    end = right_metric.get("temporal_end")
    if not end:
        try:
            end_dt = datetime.strptime(items[right].get("time"), "%Y-%m-%d %H:%M") + timedelta(hours=1)
            end = end_dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            end = items[right].get("time")
    return start, end


def _window_for_theme(items, best_index, theme):
    return _window_for_metric(items, best_index, lambda item: _metric_for_theme(item, theme))


def _window_for_opportunity(items, best_index, opportunity_id):
    if not items:
        return None, None

    def viable(item):
        metric = _metric_for_opportunity(item, opportunity_id) or {}
        return (
            metric.get("temporal_eligible") is not False
            and metric.get("runtime_eligible") is not False
            and metric.get("recommendation_eligible") is True
            and (item.get("access_open") is not False or metric.get("access_override") is True)
        )

    best_metric = _metric_for_opportunity(items[best_index], opportunity_id) or {}
    best_score = best_metric.get("score", 0)
    threshold = max(55, best_score - 4)
    left = right = best_index

    while left > 0 and viable(items[left - 1]):
        score = (_metric_for_opportunity(items[left - 1], opportunity_id) or {}).get("score", -1)
        if score < threshold:
            break
        left -= 1

    while right + 1 < len(items) and viable(items[right + 1]):
        score = (_metric_for_opportunity(items[right + 1], opportunity_id) or {}).get("score", -1)
        if score < threshold:
            break
        right += 1

    start = items[left].get("time")
    right_metric = _metric_for_opportunity(items[right], opportunity_id) or {}
    end = right_metric.get("temporal_end")
    if not end:
        try:
            end_dt = datetime.strptime(items[right].get("time"), "%Y-%m-%d %H:%M") + timedelta(hours=1)
            end = end_dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            end = items[right].get("time")
    return start, end


def _base_snapshot(item, metric, window_start=None, window_end=None):
    return {
        "score": metric.get("score", item.get("score", 0)),
        "status_key": metric.get("status_key", item.get("status_key")),
        "indicator_key": metric.get("indicator_key", item.get("indicator_key")),
        "factors": metric.get("factors", item.get("factors", [])),
        "best_time": item.get("time"),
        "best_time_utc": item.get("time_utc"),
        "window_start": window_start or item.get("time"),
        "window_end": window_end or item.get("time"),
        "timezone_abbr": item.get("timezone_abbr"),
        "kp": item.get("kp"),
        "kp_source": item.get("kp_source"),
        "cloud_base_agl": item.get("cloud_base_agl"),
        "cloud_base_asl": item.get("cloud_base_asl"),
        "cloud_base_delta": item.get("cloud_base_delta"),
        "camera_elevation": item.get("camera_elevation"),
        "temp": item.get("temp"),
        "rh": item.get("rh"),
        "c_low": item.get("c_low"),
        "c_mid": item.get("c_mid"),
        "c_high": item.get("c_high"),
        "wind": item.get("wind"),
        "visibility": item.get("visibility"),
        "astronomy_valid": item.get("astronomy_valid"),
        "access_open": item.get("access_open"),
        "sun_azimuth": item.get("sun_azimuth"),
        "sun_elevation": item.get("sun_elevation"),
        "moon_azimuth": item.get("moon_azimuth"),
        "moon_elevation": item.get("moon_elevation"),
        "moon_illumination": item.get("moon_illumination"),
        "galactic_core_azimuth": item.get("galactic_core_azimuth"),
        "galactic_core_elevation": item.get("galactic_core_elevation"),
    }


def _compact_snapshot(item, theme, window_start=None, window_end=None):
    metric = _metric_for_theme(item, theme)
    snap = _base_snapshot(item, metric, window_start, window_end)
    snap["theme"] = theme
    return snap


def _compact_opportunity_snapshot(item, opportunity, window_start=None, window_end=None):
    oid = opportunity.get("opportunity_id")
    metric = _metric_for_opportunity(item, oid)
    snap = _base_snapshot(item, metric, window_start, window_end)
    snap.update({
        "opportunity_id": oid,
        "opportunity_name": opportunity.get("name_zh"),
        "theme": opportunity.get("legacy_theme"),
        "runtime_policy": metric.get("runtime_policy", opportunity.get("runtime_policy")),
        "condition_state": metric.get("condition_state"),
        "score_confidence": metric.get("score_confidence"),
        "recommendation_state": metric.get("recommendation_state"),
        "recommendation_eligible": metric.get("recommendation_eligible"),
        "recommendation_reason_codes": metric.get("recommendation_reason_codes", []),
        "recommendation_blocker_codes": metric.get("recommendation_blocker_codes", []),
        "recommendation_confidence": metric.get("recommendation_confidence"),
        "recommendation_policy_version": metric.get("recommendation_policy_version"),
        "base_theme_score": metric.get("base_theme_score"),
        "formula_confidence": metric.get("formula_confidence", opportunity.get("formula_confidence")),
        "temporal_eligible": metric.get("temporal_eligible"),
        "temporal_reason": metric.get("temporal_reason"),
        "runtime_eligible": metric.get("runtime_eligible"),
        "access_override": metric.get("access_override", False),
    })
    return snap


LEGACY_DAILY_DAYS = 7  # CL-DATA-06R: legacy daily now spans the 7-day forecast window

# CL-CI-44: WMO weather-code severity order. Used only to break frequency ties
# when one local day carries several codes at the same count — the more
# "weathery" code wins so a card never advertises 晴 on a day that also had
# rain at the same frequency.
WMO_SEVERITY = {
    0: 0, 1: 1, 2: 2, 3: 3, 45: 4, 48: 4, 51: 5, 53: 5, 55: 5, 56: 5, 57: 5,
    61: 6, 63: 6, 65: 6, 66: 6, 67: 6, 71: 7, 73: 7, 75: 7, 77: 7,
    80: 8, 81: 8, 82: 8, 85: 8, 86: 8, 95: 9, 96: 9, 99: 9,
}
DAYTIME_HOURS = ("06:00", "18:00")


def _day_weather_block(items, winner=None):
    """Per-day weather summary for the card face + forecast modal (CL-CI-44).

    The card and the modal must show the SAME WMO code / temperature range /
    visibility for a day, so the daily projection carries the raw aggregate
    and every surface renders it. Two representative windows are published:

    * ``window`` — the winner opportunity's best window (the "主推時段").
      The frontend uses it while the window is still ahead and degrades to
      ``daytime`` once the day's shooting window has ended.
    * ``daytime`` — 06:00–18:00 dominant WMO code + median visibility, the
      honest fallback for a day whose windows are all in the past.

    ``temp_min``/``temp_max`` always span the whole local day (00:00–23:59),
    so the temperature range never changes when the window degrades.
    """
    rows = [h for h in (items or []) if isinstance(h, dict)]
    temps = []
    for h in rows:
        v = h.get("temp")
        if isinstance(v, (int, float)):
            temps.append(float(v))

    def _dominant_code(subset):
        freq = {}
        for h in subset:
            code = h.get("weather_code")
            if isinstance(code, (int, float)):
                code = int(code)
                freq[code] = freq.get(code, 0) + 1
        if not freq:
            return None
        return max(freq, key=lambda c: (freq[c], WMO_SEVERITY.get(c, 0)))

    def _median_vis(subset):
        vals = [float(h["visibility"]) for h in subset
                if isinstance(h.get("visibility"), (int, float))]
        if not vals:
            return None
        vals.sort()
        mid = len(vals) // 2
        if len(vals) % 2:
            return round(vals[mid], 1)
        return round((vals[mid - 1] + vals[mid]) / 2, 1)

    def _vis_model(subset):
        """Which provider the median visibility came from (CL-VIS-UNCAPPED).

        "best_match" = every contributing hour is an unclamped provider value;
        "mixed" = some hours fell back to the capped gfs series; "gfs_seamless"
        = the whole subset is the capped fallback. A consumer keeps the cap
        label for anything that is not "best_match".
        """
        sources = {h.get("visibility_source") for h in subset
                   if isinstance(h.get("visibility"), (int, float))}
        if not sources:
            return None
        if sources == {VISIBILITY_PROVIDER}:
            # A mixed-provider series can be flagged even when every source
            # reads best_match; the flags are the honest signal then.
            if any(h.get("visibility_unstable") for h in subset):
                return "mixed_unstable"
            return VISIBILITY_PROVIDER
        if VISIBILITY_PROVIDER in sources:
            return "mixed_unstable" if any(h.get("visibility_unstable") for h in subset) else "mixed"
        return OPEN_METEO_WEATHER_MODEL

    def _hour(h):
        return str(h.get("time", ""))[-5:]

    daytime = [h for h in rows if DAYTIME_HOURS[0] <= _hour(h) <= DAYTIME_HOURS[1]]
    block = {
        "temp_min": round(min(temps), 1) if temps else None,
        "temp_max": round(max(temps), 1) if temps else None,
        "daytime": {
            "weather_code": _dominant_code(daytime),
            "visibility_km": _median_vis(daytime),
            "visibility_model": _vis_model(daytime),
        },
        "window": None,
    }
    if isinstance(winner, dict):
        ws = winner.get("window_start")
        we = winner.get("window_end")
        if ws and we:
            win_items = [h for h in rows if ws <= str(h.get("time", "")) <= we]
            if win_items:
                block["window"] = {
                    "start": ws,
                    "end": we,
                    "weather_code": _dominant_code(win_items),
                    "visibility_km": _median_vis(win_items),
                    "visibility_model": _vis_model(win_items),
                }
    return block


def _build_day_summaries(hourly, themes, opportunities=None, local_today=None):
    future = [h for h in hourly if not h.get("is_past")]
    by_date = defaultdict(list)
    all_local_dates = set()
    for h in hourly:
        if h.get("local_date"):
            all_local_dates.add(h["local_date"])
    for h in future:
        if h.get("local_date"):
            by_date[h["local_date"]].append(h)

    researched = [
        opportunity for opportunity in (opportunities or [])
        if opportunity.get("opportunity_id") and opportunity.get("name_zh")
    ]

    dates = sorted(by_date)
    # Near local midnight, the next forecast hour may already belong to tomorrow.
    # Keep the local calendar day visible when it exists in the 24h history but
    # has no future rows left; its researched Opportunities then correctly fall
    # through to the existing no_viable_opportunity state instead of making the
    # entire Place disappear from the homepage.
    if local_today and local_today in all_local_dates and local_today not in by_date:
        dates = [local_today] + dates

    days = []
    for date in dates[:LEGACY_DAILY_DAYS]:
        items = sorted(by_date.get(date, []), key=lambda x: x.get("time_utc", ""))

        # Opportunity-first summaries are authoritative for researched Places.
        opportunity_summaries = {}
        for opportunity in researched:
            oid = opportunity["opportunity_id"]
            candidates = [
                (i, (_metric_for_opportunity(it, oid) or {}).get("score", -1))
                for i, it in enumerate(items)
                if (
                    (_metric_for_opportunity(it, oid) or {}).get("temporal_eligible") is not False
                    and (_metric_for_opportunity(it, oid) or {}).get("runtime_eligible") is not False
                    and (_metric_for_opportunity(it, oid) or {}).get("recommendation_eligible") is True
                    and (
                        it.get("access_open") is not False
                        or (_metric_for_opportunity(it, oid) or {}).get("access_override") is True
                    )
                )
            ]
            candidates = [x for x in candidates if x[1] >= 0]
            if not candidates:
                continue
            best_idx, _ = max(candidates, key=lambda x: x[1])
            ws, we = _window_for_opportunity(items, best_idx, oid)
            opportunity_summaries[oid] = _compact_opportunity_snapshot(
                items[best_idx], opportunity, ws, we
            )

        # Keep Theme summaries for schema-9 backward compatibility only.
        theme_summaries = {}
        for theme in themes:
            candidates = [
                (i, (_metric_for_theme(it, theme) or {}).get("score", -1))
                for i, it in enumerate(items)
            ]
            candidates = [x for x in candidates if x[1] >= 0]
            if not candidates:
                continue
            best_idx, _ = max(candidates, key=lambda x: x[1])
            ws, we = _window_for_theme(items, best_idx, theme)
            theme_summaries[theme] = _compact_snapshot(items[best_idx], theme, ws, we)

        if opportunity_summaries:
            winner_id = max(opportunity_summaries, key=lambda oid: opportunity_summaries[oid]["score"])
            winner = dict(opportunity_summaries[winner_id])
            winner["research_pending"] = False
            winner["no_viable_opportunity"] = False
        elif researched:
            # Research exists, but every researched Opportunity is temporally
            # impossible in the remaining hours of this local day. Do not invent
            # a winner from the least-bad impossible timestamp.
            winner = {
                "theme": None,
                "score": None,
                "research_pending": False,
                "no_viable_opportunity": True,
                "status_key": "NO_VIABLE_OPPORTUNITY",
                "indicator_key": "NO_VIABLE_OPPORTUNITY",
                "factors": [],
            }
        else:
            # A Place without curated Photography Opportunities may keep legacy
            # Theme metrics for compatibility/weather inspection, but it must
            # not publish a photography recommendation score. Research first.
            winner = {
                "theme": None,
                "score": None,
                "research_pending": True,
                "no_viable_opportunity": False,
                "status_key": "OPPORTUNITY_DATA_INSUFFICIENT",
                "indicator_key": "OPPORTUNITY_DATA_INSUFFICIENT",
                "factors": [],
            }

        days.append({
            "date": date,
            "all": winner,
            "opportunities": opportunity_summaries,
            "themes": theme_summaries,
            # CL-CI-44: the card face and the forecast modal both read this
            # block, so WMO / temperature range / visibility can never drift
            # between the two surfaces.
            "weather": _day_weather_block(items, winner),
        })
    return days


def _summary_daily_projection(days):
    """Remove legacy Theme compatibility maps from published daily summaries.

    _build_day_summaries() keeps Theme summaries internally for compatibility
    and regression coverage. Current and checked B31-era frontends consume
    day["all"] and day["opportunities"], so publishing day["themes"] duplicates
    legacy compatibility data and dominates summary payload size.
    """
    projected = []
    for day in days or []:
        if not isinstance(day, dict):
            projected.append(day)
            continue
        row = dict(day)
        row.pop("themes", None)
        projected.append(row)
    return projected


def _summary_spot_projection(summary):
    """Apply the published-summary projection to fresh or stale fallback rows."""
    if not isinstance(summary, dict):
        return summary
    projected = dict(summary)
    projected["daily"] = _summary_daily_projection(projected.get("daily", []))
    return projected


def _detail_hourly_projection(hourly):
    """Remove duplicated diagnostics that are already nested in Opportunity scores.

    fetch_data keeps the top-level opportunity_runtime map for internal/debug
    compatibility while scoring. Every Opportunity score already embeds the
    same diagnostic under opportunity_scores[opportunity_id]["runtime"], so
    publishing both copies in every hourly row wastes substantial shard space.
    """
    projected = []
    for item in hourly or []:
        if not isinstance(item, dict):
            projected.append(item)
            continue
        row = dict(item)
        row.pop("opportunity_runtime", None)
        projected.append(row)
    return projected


def _load_public_tier():
    """對外顯示範圍（owner 2027-01-02：只顯示可驗證與台北／新北的點）。

    沒有設定檔時回傳 None，代表「不啟用」——所有景點照舊輸出，維持回溯相容。
    """
    import json as _json
    from pathlib import Path as _Path
    path = _Path(__file__).resolve().parent / "data" / "v2" / "public-tier.json"
    if not path.exists():
        return None
    try:
        doc = _json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    core = {entry["place_id"] for entry in doc.get("core", []) if entry.get("place_id")}
    elev = {pid: v for pid, v in (doc.get("elevation_overrides") or {}).items()
            if isinstance(v, dict) and v.get("elevation_m") is not None}
    return {"core": core, "elevation": elev}


PUBLIC_TIER = _load_public_tier()


def analyze_spot(spot, kp_rows=None):
    raw = fetch_weather_for_spot(spot, "zh-TW", kp_rows=kp_rows)
    if not isinstance(raw, dict) or not raw:
        return None, None

    common = {
        "spot_id": spot.get("spot_id"),
        "name_i18n": spot.get("name_i18n", {}),
        "name_local": spot.get("name_local", ""),
        "category": spot.get("category", ""),
        "admin_areas": spot.get("admin_areas", []),
        "scenes": spot.get("scenes", []),
        "themes": spot.get("themes", []),
        "opportunities": spot.get("opportunities", []),
        "product_status": spot.get("product_status", "keep"),
        "active_in_catalog": spot.get("active_in_catalog", True),
        "lat": spot.get("lat"),
        "lon": spot.get("lon"),
        "elevation": (PUBLIC_TIER["elevation"][spot["spot_id"]]["elevation_m"]
                      if PUBLIC_TIER and spot.get("elevation") is None
                      and spot.get("spot_id") in PUBLIC_TIER["elevation"]
                      else spot.get("elevation")),
        "public_tier": (("core" if spot.get("spot_id") in PUBLIC_TIER["core"] else "hidden")
                        if PUBLIC_TIER else "core"),
        "api_elevation": raw.get("api_elevation"),
        "timezone": raw.get("timezone"),
        "timezone_abbr": raw.get("timezone_abbr"),
        "utc_offset_seconds": raw.get("utc_offset_seconds"),
        "view_azimuth": raw.get("view_azimuth", spot.get("view_azimuth")),
        "view_tolerance": raw.get("view_tolerance", spot.get("view_tolerance")),
        "access_mode": raw.get("access_mode", spot.get("access_mode")),
        "access_hours": spot.get("access_hours"),
        "access_hours_windows": spot.get("access_hours_windows"),
        "access_hours_source": spot.get("access_hours_source"),
        "access_note_i18n": spot.get("access_note_i18n"),
        "map_query": spot.get("map_query"),
        "navigation_target": spot.get("navigation_target"),
        "coordinate_source": spot.get("coordinate_source"),
        "coordinate_confidence": spot.get("coordinate_confidence"),
        "bortle_class": spot.get("bortle_class"),
        "dark_sky_score": spot.get("dark_sky_score"),
        "light_pollution_source": spot.get("light_pollution_source"),
        "light_pollution_confidence": spot.get("light_pollution_confidence"),
        # CL-VIS-UNCAPPED: provenance for this Place's visibility column.
        # "best_match" = unclamped provider values; "gfs_seamless"/"mixed" =
        # (some) hours fell back to the capped gfs series. Published so a
        # consumer can tell a real 24.1 from a ceiling.
        "visibility_model": raw.get("visibility_model"),
        "visibility_series_flags": raw.get("visibility_series_flags"),
        "visibility_status": raw.get("visibility_status"),
        "visibility_reason": raw.get("visibility_reason"),
    }
    hourly = raw.get("hourly_forecast", [])
    local_today = None
    timezone_name = raw.get("timezone") or spot.get("timezone") or "UTC"
    try:
        local_today = datetime.now(timezone.utc).astimezone(ZoneInfo(timezone_name)).date().isoformat()
    except (KeyError, ValueError):
        # Unknown provider timezone should not block weather generation; the
        # summary simply keeps the previous available-date behavior.
        pass

    summary = dict(common)
    summary_days = _build_day_summaries(
        hourly,
        spot.get("themes", []),
        spot.get("opportunities", []),
        local_today=local_today,
    )
    summary["daily"] = summary_days
    summary = _summary_spot_projection(summary)

    details = dict(common)
    details["hourly_forecast"] = _detail_hourly_projection(hourly)
    return summary, details


def _active_spots(region):
    """Return only product-active Places; retired tombstones never reach output."""
    return [
        spot for spot in get_spots(region)
        if spot.get("active_in_catalog", True)
    ]


def _load_previous_spot_map(path):
    """Load the last committed weather rows for transient-failure fallback."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError, TypeError):
        return {}
    return {
        row.get("spot_id"): row
        for row in (payload.get("spots", []) or [])
        if isinstance(row, dict) and row.get("spot_id")
    }


def _load_previous_detail_shard_map(region, shard_root=Path("weather_details")):
    """Load last committed per-Place detail shards for transient-failure fallback."""
    shard_dir = Path(shard_root) / region
    rows = {}
    for shard_path in shard_dir.glob("*.json"):
        try:
            payload = json.loads(shard_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            continue
        detail = payload.get("spot") if isinstance(payload, dict) else None
        spot_id = detail.get("spot_id") if isinstance(detail, dict) else None
        if spot_id:
            rows[spot_id] = detail
    return rows


def _mark_stale(row, reason):
    row = dict(row)
    row["data_stale"] = True
    row["data_stale_reason"] = reason
    return row


def main():
    region = sys.argv[1].lower() if len(sys.argv) > 1 else "tw"
    spots = _active_spots(region)
    if not spots:
        print(f"❌ 找不到區域 [{region}] 的景點清單！")
        raise SystemExit(1)

    kp_rows = fetch_noaa_kp_series()
    kp_info = fetch_noaa_kp()
    now_utc_str = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    summary_name = f"{region}_weather.json"
    previous_summaries = _load_previous_spot_map(summary_name)
    previous_details = _load_previous_detail_shard_map(region)

    # CL-DATA-124: one batched multi-location request per group of Places
    # replaces the per-Place forecast call that 429'd the tail of every run.
    batch_stats = prefetch_weather_batches(spots)
    print(
        f"🌐 {region}: {batch_stats['places']} place(s) prefetched in "
        f"{batch_stats['requests']} batched request(s); {batch_stats['cached']} cached"
    )
    # CL-PHYS-08: the published shards now carry per-hour PM2.5 / dust / AOD.
    # One batched air-quality call per chunk of Places — the forecast prefetch
    # pattern, no per-Place request.
    aq_stats = prefetch_air_quality_batches(spots)
    print(
        f"🌫 {region}: air quality prefetched for {aq_stats['cached']}/"
        f"{aq_stats['places']} place(s) in {aq_stats['requests']} batched request(s)"
    )
    # CL-VIS-UNCAPPED: one batched visibility-only (best_match) request per
    # chunk — the forecast payload stays on gfs_seamless for every other field.
    # A failed chunk keeps gfs visibility for its Places and marks them; it
    # never fails the run.
    vis_stats = prefetch_visibility_batches(spots)
    print(
        f"👁 {region}: visibility (best_match) prefetched for {vis_stats['cached']}/"
        f"{vis_stats['places']} place(s) in {vis_stats['requests']} batched request(s)"
    )

    summaries, details = [], []
    fresh_spot_ids, stale_spot_ids, skipped_spot_ids = [], [], []
    # Detail shards to (re)write this run. A place that fell back to its
    # previous row is NOT in this list: see preserved_shard_names below.
    shard_writes = []
    preserved_shard_names = set()
    for n, spot in enumerate(spots, 1):
        print(f"[{n}/{len(spots)}] {spot['name_i18n'].get('zh-TW')} ...")
        summary, detail = analyze_spot(spot, kp_rows=kp_rows)
        spot_id = spot.get("spot_id")
        if summary:
            summary["data_stale"] = False
            detail["data_stale"] = False
            summaries.append(summary)
            shard_writes.append(detail)
            fresh_spot_ids.append(spot_id)
            continue

        previous_summary = previous_summaries.get(spot_id)
        previous_detail = previous_details.get(spot_id)
        if previous_summary and previous_detail:
            print(f"  ↳ using previous committed weather row for {spot_id}")
            summaries.append(
                _mark_stale(_summary_spot_projection(previous_summary), "weather_fetch_failed")
            )
            stale_spot_ids.append(spot_id)
            # CL-DATA-124: the previous detail shard is left BYTE-IDENTICAL.
            # Rewriting it with this run's `updated_at` and yesterday's contents
            # is exactly what let the sidecar's per-shard freshness check pass on
            # day-old weather; the sidecar's freshness gate only works if a
            # skipped place keeps its old stamp.
            preserved_shard_names.add(f"{spot_id}.json")
        else:
            print(
                f"  ⚠ no weather for {spot_id} and no previous shard to fall back to; "
                "leaving it out of this run"
            )
            skipped_spot_ids.append(spot_id)

    total = len(spots)
    covered = len(summaries)
    coverage = covered / total if total else 0.0
    print(
        f"📊 {region}: coverage {covered}/{total} ({coverage:.1%}) — "
        f"fresh={len(fresh_spot_ids)} stale_fallback={len(stale_spot_ids)} "
        f"skipped={len(skipped_spot_ids)}"
    )
    if coverage < WEATHER_MIN_COVERAGE_FRACTION:
        # Fail closed, but name every place so the next run is diagnosable.
        missing = sorted(set(skipped_spot_ids) | set(stale_spot_ids))
        raise SystemExit(
            f"ERROR WEATHER_COVERAGE_FLOOR: {region} covered {covered}/{total} "
            f"({coverage:.1%}) < floor {WEATHER_MIN_COVERAGE_FRACTION:.0%}; "
            f"missing place ids: {', '.join(missing)}"
        )
    if len(fresh_spot_ids) + len(stale_spot_ids) != len(summaries) or (
        len(fresh_spot_ids) + len(stale_spot_ids) + len(skipped_spot_ids) != total
    ):
        raise RuntimeError(
            f"Weather catalog completeness regression: active={total} "
            f"summary={len(summaries)} fresh={len(fresh_spot_ids)} "
            f"stale={len(stale_spot_ids)} skipped={len(skipped_spot_ids)}"
        )
    if stale_spot_ids:
        print(f"⚠ stale Place ids ({len(stale_spot_ids)}): {', '.join(sorted(stale_spot_ids))}")

    base_meta = {
        # CL-VIS-UNCAPPED: schema 11 adds `visibility_model` provenance and
        # per-hour `visibility_source` to the summary/detail shards. Readers
        # already accept 7-11 (assets/app.js MIN/MAX_SCHEMA_VERSION), so old
        # cached schema-10 shards stay readable during CDN turnover.
        "schema_version": 11,
        "updated_at": now_utc_str,
        "region": region,
        "latest_kp": kp_info.get("kp_index") if kp_info else None,
        "latest_kp_source": kp_info.get("source") if kp_info else "unavailable",
        "total_spots": len(summaries),
        "stale_spot_count": len(stale_spot_ids),
        "stale_spot_ids": stale_spot_ids,
    }
    summary_data = {
        **base_meta,
        "translations": {"messages": I18N_MESSAGES, "factors": FACTOR_TEMPLATES},
        "spots": summaries,
    }
    with open(summary_name, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, ensure_ascii=False, separators=(",", ":"))

    # B45: per-Place 96H detail shards are the only persisted detail artifact.
    # CL-DATA-124: only rows fetched by THIS run are rewritten; a stale fallback
    # keeps the shard already on disk (and its original `updated_at`), which is
    # what the now-sidecar's per-shard freshness check reads.
    shard_dir = Path("weather_details") / region
    shard_dir.mkdir(parents=True, exist_ok=True)
    expected_shard_names = set(preserved_shard_names)
    written = 0
    for detail in shard_writes:
        spot_id = detail.get("spot_id")
        if not spot_id:
            raise RuntimeError("Cannot publish weather detail shard without spot_id")
        shard_name = f"{spot_id}.json"
        expected_shard_names.add(shard_name)
        shard_payload = {
            **base_meta,
            "spot_id": spot_id,
            "data_stale": bool(detail.get("data_stale")),
            "spot": detail,
        }
        with (shard_dir / shard_name).open("w", encoding="utf-8") as f:
            json.dump(shard_payload, f, ensure_ascii=False, separators=(",", ":"))
        written += 1

    # A Place with no data and no previous shard still owns its old file: never
    # delete a shard we merely failed to refresh this run.
    for spot_id in skipped_spot_ids:
        if spot_id:
            expected_shard_names.add(f"{spot_id}.json")

    # Remove shards for Places that have been retired from the active catalog.
    for existing in shard_dir.glob("*.json"):
        if existing.name not in expected_shard_names:
            existing.unlink()

    print(f"✅ {summary_name}: {len(summaries)} spots")
    print(
        f"✅ {shard_dir.as_posix()}/: {written} place detail shard(s) rewritten, "
        f"{len(preserved_shard_names)} left untouched (stale fallback)"
    )


if __name__ == "__main__":
    main()

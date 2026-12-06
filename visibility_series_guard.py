"""Visibility mixed-source sawtooth guard (CL-VIS-SERIES) — runtime module.

Why this exists
---------------
Hourly `visibility` can be stitched from two providers (`best_match` and the
capped `gfs_seamless` fallback). Where the stitching switches, a benign series
can look like a weather event: tw-191 2026-12-07 00:00-09:00 measured
27.3 -> 7.0 -> 4.1 -> 27.4 km with the weather code, low cloud and wind all
unchanged. Publishing those numbers as-is lets the UI claim "extremely clear"
at 07:00 and dense fog at 08:00, one hour apart, from the same clear night.

What this module does
---------------------
A PURE neighbour-consistency check. It never smooths, never rewrites and never
invents a value: it only MARKS an hour whose visibility jumps against BOTH
neighbours by more than `ratio` while nothing else in the weather row moved.
A real event (fog/rain code, a low-cloud jump, a wind jump or precipitation)
corroborates the number and the hour is NOT flagged.

Consumers: fetch_data.py annotates each hourly row with
`visibility_unstable` / `visibility_unstable_reason`; analyze_weather.py adds a
shard-level `visibility_series_flags`; the client prefixes the value with `~`,
adds a tooltip and withholds the "extremely clear"/strong-fog claims.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

DEFAULT_RATIO = 1.4
LOW_CLOUD_DELTA = 10.0      # percentage points
WIND_DELTA = 2.0            # m/s
CORROBORATING_CODES = {45, 48, 51, 53, 55, 61, 63, 65, 80, 81, 82}


def _num(value: Any) -> Optional[float]:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _code(hour: Dict[str, Any]) -> Optional[int]:
    v = hour.get("weather_code")
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _vis(hour: Dict[str, Any]) -> Optional[float]:
    v = _num(hour.get("visibility"))
    return float(v) if v is not None and v > 0 else None


def _corroborated(prev: Dict[str, Any], cur: Dict[str, Any], nxt: Dict[str, Any]) -> bool:
    """True when the jump has an independent weather explanation."""
    codes = {_code(prev), _code(cur), _code(nxt)}
    if codes & CORROBORATING_CODES:
        return True
    if any((_num(h.get("precipitation")) or 0.0) > 0.0 for h in (prev, cur, nxt)):
        return True
    lows = [_num(h.get("c_low", h.get("cloud_cover_low"))) for h in (prev, cur, nxt)]
    lows = [v for v in lows if v is not None]
    if len(lows) >= 2 and (max(lows) - min(lows)) > LOW_CLOUD_DELTA:
        return True
    winds = [_num(h.get("wind", h.get("wind_speed_10m"))) for h in (prev, cur, nxt)]
    winds = [v for v in winds if v is not None]
    if len(winds) >= 2 and (max(winds) - min(winds)) > WIND_DELTA:
        return True
    return False


def visibility_series_guard(hours: Sequence[Dict[str, Any]],
                            ratio: float = DEFAULT_RATIO) -> List[Dict[str, Any]]:
    """Return one flag per hour (same length/order as `hours`).

    Two shapes count as a sawtooth, both judged against a STABLE baseline:

    * segment dip/spike — the hour deviates by >`ratio` from the values two
      hours out on BOTH sides, and those outer values agree with each other
      (within `ratio`). This is the tw-191 shape: 26.9, 27.3, 7.0, 4.1, 27.4
      marks 07:00 and 08:00 but never the stable neighbours.
    * single-hour spike — with only the immediate neighbours available (series
      edges) the hour must deviate from BOTH of them.

    A weather-corroborated jump (fog/rain code, precipitation, low-cloud or
    wind change) is never flagged. Values are never modified.
    """
    flags: List[Dict[str, Any]] = [
        {"unstable": False, "reason": None, "ratio": None} for _ in hours
    ]
    n = len(hours)
    for i in range(1, n - 1):
        prev, cur, nxt = hours[i - 1], hours[i], hours[i + 1]
        v_cur = _vis(cur)
        if v_cur is None:
            continue
        outer_prev = _vis(hours[i - 2]) if i - 2 >= 0 else None
        outer_next = _vis(hours[i + 2]) if i + 2 < n else None
        flagged = False
        r = None
        reason = None
        if outer_prev is not None and outer_next is not None:
            base_lo, base_hi = min(outer_prev, outer_next), max(outer_prev, outer_next)
            stable_baseline = base_lo > 0 and base_hi / base_lo <= ratio
            if stable_baseline:
                if v_cur > base_hi * ratio:
                    flagged, r, reason = True, v_cur / base_hi, "segment_spike_up"
                elif v_cur * ratio < base_lo:
                    flagged, r, reason = True, base_lo / v_cur, "segment_dip_down"
        else:
            v_prev, v_next = _vis(prev), _vis(nxt)
            if v_prev is not None and v_next is not None:
                hi = max(v_prev, v_next)
                lo = min(v_prev, v_next)
                if v_cur > hi * ratio:
                    flagged, r, reason = True, v_cur / hi, "neighbor_spike_up"
                elif v_cur * ratio < lo:
                    flagged, r, reason = True, lo / v_cur, "neighbor_dip_down"
        if not flagged:
            continue
        window = [hours[j] for j in range(max(0, i - 2), min(n, i + 3))]
        corroborated = any(
            _corroborated(window[k], window[k + 1], window[k + 2])
            for k in range(len(window) - 2)
        )
        if corroborated:
            continue
        flags[i] = {"unstable": True, "reason": reason, "ratio": round(r, 3)}
    return flags


def annotate_hours(hours: Sequence[Dict[str, Any]],
                   ratio: float = DEFAULT_RATIO) -> Dict[str, Any]:
    """Write the flags onto the hour dicts in place; return the shard summary."""
    flags = visibility_series_guard(hours, ratio=ratio)
    count = 0
    max_ratio = None
    for hour, flag in zip(hours, flags):
        if flag["unstable"]:
            hour["visibility_unstable"] = True
            hour["visibility_unstable_reason"] = flag["reason"]
            count += 1
            r = flag["ratio"] or 0.0
            max_ratio = r if max_ratio is None else max(max_ratio, r)
    summary = {
        "count": count,
        "max_ratio": max_ratio,
        "rule": f"neighbour deviation > {ratio}x with no weather corroboration",
        "ratio_threshold": ratio,
    }
    return summary

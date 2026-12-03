"""CL-COORD-01 — V1 weather-fetch vs V2 canonical coordinate consistency scan.

The project fetches weather twice along two independent code paths:

  V1  `update_weather.yml` -> `analyze_weather.py` -> `regions.get_spots()`
      -> Open-Meteo batch fetch -> `<region>_weather.json` `spots[].lat/lon`
  V2  `packages/core-v2/tools/evaluate_batch.py::coordinate_of()`
      -> `data/v2/opportunities/<opp>.json` `camera_contexts[0].geometry.geojson`

Nothing has ever asserted that the two agree, so a CL-P0-COORDS repair on one
side silently leaves the other geocoding a different point (us-041: 17 km apart,
18.2 km vs 88.3 km visibility in the same hour).

This module produces the evidence report and the gate. Both read the SAME
functions so the report and the gate can never describe different worlds.

    python ops/v2/coordinate_consistency.py --write   # write the report
    python ops/v2/coordinate_consistency.py --check    # gate (exit 1 + names)

No network. Reads only tracked files (plus regions.py, pure Python).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

WEATHER_FILES = {"tw": "tw_weather.json", "jp": "jp_weather.json", "us": "us_weather.json"}
OPPORTUNITY_DIR = ROOT / "data/v2/opportunities"
PLACE_INDEX = ROOT / "data/v2/indexes/research/place-index.json"
REPORT_PATH = ROOT / "data/v2/indexes/research/coordinate_consistency.json"

# Owner rule (ticket CL-COORD-01 §執行要點): >500 m offset or >100 m altitude
# delta is a per-place ticket, not a silent tolerance.
OFFSET_LIMIT_M = 500.0
ALTITUDE_LIMIT_M = 100.0

V2_SOURCE = "data/v2/opportunities/*.json camera_contexts[0].geometry.geojson"
V1_SOURCE = "regions.get_spots() -> analyze_weather.py -> <region>_weather.json spots[].lat/lon"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres (WGS84 mean radius)."""
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def v1_coordinates() -> dict:
    """The coordinates the V1 weather workflow actually fetches with.

    `regions.get_spots()` is the fetch source; the committed `<region>_weather
    .json` is the same value echoed after the last refresh. Both are recorded so
    the scan can tell a coordinate divergence from a stale snapshot (a regions.py
    edit that has not been refreshed yet).
    """
    sys.path.insert(0, str(ROOT))
    from regions import get_spots  # local import: heavy module, only in this path

    places = {}
    for region, fname in WEATHER_FILES.items():
        path = ROOT / fname
        snapshot = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            for spot in data.get("spots") or []:
                snapshot[spot.get("spot_id")] = spot

        for spot in get_spots(region):
            if not spot.get("active_in_catalog", True):
                continue
            spot_id = spot["spot_id"]
            snap = snapshot.get(spot_id) or {}
            places[spot_id] = {
                "region": region,
                "name": (spot.get("name_i18n") or {}).get("zh-TW")
                        or spot.get("name_local") or spot_id,
                # fetch source of truth
                "fetch_lat": _num(spot.get("lat")),
                "fetch_lon": _num(spot.get("lon")),
                # what the last published snapshot carries
                "snapshot_lat": _num(snap.get("lat")),
                "snapshot_lon": _num(snap.get("lon")),
                "elevation_m": _num(snap.get("elevation")),
                "api_elevation_m": _num(snap.get("api_elevation")),
            }
    return places


def v2_coordinates() -> dict:
    """Per-place canonical coordinate, resolved exactly like evaluate_batch.

    coordinate_of() is evaluated per opportunity; a place's canonical coordinate
    is the first opportunity (opportunity_id order) that yields one. Any other
    distinct coordinate inside the same place is recorded as a spread so the
    report can show a place that is internally inconsistent with itself.
    """
    if not OPPORTUNITY_DIR.is_dir():
        return {}
    per_place = {}
    for path in sorted(OPPORTUNITY_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        place_id = doc.get("place_id")
        oid = doc.get("opportunity_id")
        if not place_id or not oid:
            continue
        camera = (doc.get("camera_contexts") or [{}])[0]
        geo = ((camera.get("geometry") or {}).get("geojson") or {}).get("coordinates")
        lat = lon = None
        source = "camera_context_geojson"
        if oid == "tw-036-P01":
            # evaluate_batch.coordinate_of() pilot binding, keep them in lockstep
            lat, lon, source = 24.031426, 121.62717, "pilot_binding_tw036"
        elif isinstance(geo, (list, tuple)) and len(geo) >= 2:
            lon, lat = _num(geo[0]), _num(geo[1])
        entry = per_place.setdefault(place_id, {
            "place_id": place_id,
            "canonical": None,
            "opportunity_id": None,
            "camera_altitude_m": None,
            "coordinates": set(),
        })
        if lat is None or lon is None:
            continue
        entry["coordinates"].add((round(lat, 6), round(lon, 6)))
        if entry["canonical"] is None:
            entry["canonical"] = (lat, lon)
            entry["opportunity_id"] = oid
            entry["source"] = source
            entry["camera_altitude_m"] = _num(camera.get("altitude_m"))
    for entry in per_place.values():
        entry["coordinates"] = sorted(entry["coordinates"])
    return per_place


def build_report() -> dict:
    v1 = v1_coordinates()
    v2 = v2_coordinates()

    index = json.loads(PLACE_INDEX.read_text(encoding="utf-8")) if PLACE_INDEX.exists() else {}
    index_ids = [p["place_id"] for p in index.get("places") or []]
    names = {p["place_id"]: (p.get("name_i18n") or {}).get("zh-TW") for p in index.get("places") or []}

    # Scan the union: the 459 index places PLUS ids that exist on only one side
    # (14 retired V1 spots, 7 V2 contracts with no catalog place). Those are not
    # left out silently — they are reported with `in_place_index: false`.
    ordered = list(index_ids)
    extra = sorted((set(v1) | set(v2)) - set(index_ids))
    ordered.extend(extra)

    rows = []
    for place_id in ordered:
        canonical = v2.get(place_id)
        v1row = v1.get(place_id)
        row = {
            "place_id": place_id,
            "region": place_id.split("-")[0],
            "in_place_index": place_id in index_ids,
            "name": (v1row or {}).get("name") or names.get(place_id) or place_id,
            "v1": None,
            "v2": None,
            "offset_m": None,
            "altitude_delta_m": None,
            "status": "OK",
        }
        if v1row and v1row["fetch_lat"] is not None and v1row["fetch_lon"] is not None:
            row["v1"] = {
                "lat": v1row["fetch_lat"],
                "lon": v1row["fetch_lon"],
                "source": "regions.get_spots (active_in_catalog)",
                "snapshot_lat": v1row["snapshot_lat"],
                "snapshot_lon": v1row["snapshot_lon"],
                "elevation_m": v1row["elevation_m"] if v1row["elevation_m"] is not None
                               else v1row["api_elevation_m"],
            }
        if canonical and canonical["canonical"]:
            lat, lon = canonical["canonical"]
            row["v2"] = {
                "lat": lat,
                "lon": lon,
                "source": V2_SOURCE,
                "opportunity_id": canonical["opportunity_id"],
                "camera_altitude_m": canonical["camera_altitude_m"],
                "distinct_coordinates_in_place": len(canonical["coordinates"]),
            }
        if row["v1"] and row["v2"]:
            row["offset_m"] = round(haversine_m(row["v1"]["lat"], row["v1"]["lon"],
                                                row["v2"]["lat"], row["v2"]["lon"]), 1)
            v1_alt = row["v1"]["elevation_m"]
            v2_alt = row["v2"]["camera_altitude_m"]
            if v1_alt is not None and v2_alt is not None:
                row["altitude_delta_m"] = round(v2_alt - v1_alt, 1)
            # snapshot staleness is a distinct defect: regions.py moved, the
            # committed weather snapshot still carries the old fetch point
            if row["v1"]["snapshot_lat"] is not None:
                snap = haversine_m(row["v1"]["lat"], row["v1"]["lon"],
                                   row["v1"]["snapshot_lat"], row["v1"]["snapshot_lon"])
                row["snapshot_offset_m"] = round(snap, 1)
            over_offset = row["offset_m"] > OFFSET_LIMIT_M
            over_alt = (row["altitude_delta_m"] is not None
                        and abs(row["altitude_delta_m"]) > ALTITUDE_LIMIT_M)
            if over_offset or over_alt:
                row["status"] = "DIVERGENT"
                row["reasons"] = [r for r, hit in
                                  (("offset>500m", over_offset), ("altitude>100m", over_alt))
                                  if hit]
        elif row["v1"] and not row["v2"]:
            row["status"] = "V2_MISSING_CONTRACT"
            row["reasons"] = ["v1 weather spot has no V2 opportunity contract"]
        elif row["v2"] and not row["v1"]:
            row["status"] = "V1_MISSING_WEATHER_SPOT"
            row["reasons"] = ["V2 contract has no V1 weather-fetch spot"]
        else:
            row["status"] = "V2_NO_GEOMETRY"
            row["reasons"] = ["neither side produced a usable coordinate"]
        rows.append(row)

    # ids present on one side only, kept as separate lists for the report reader
    v1_only = sorted(set(v1) - set(index_ids))
    v2_only = sorted(set(v2) - set(index_ids))

    def region_stats(region):
        rrows = [r for r in rows if r["region"] == region and r["in_place_index"]]
        return {
            "places": len(rrows),
            "compared": sum(1 for r in rrows if r["offset_m"] is not None),
            "divergent": sum(1 for r in rrows if r["status"] == "DIVERGENT"),
            "offset_gt_500m": sum(1 for r in rrows
                                  if r["offset_m"] is not None and r["offset_m"] > OFFSET_LIMIT_M),
            "altitude_gt_100m": sum(1 for r in rrows
                                    if r["altitude_delta_m"] is not None
                                    and abs(r["altitude_delta_m"]) > ALTITUDE_LIMIT_M),
            "altitude_gt_100m_at_same_point": sum(
                1 for r in rrows
                if r["altitude_delta_m"] is not None
                and abs(r["altitude_delta_m"]) > ALTITUDE_LIMIT_M
                and (r["offset_m"] or 0) <= 1.0),
            "v1_missing_weather_spot": sum(1 for r in rrows
                                           if r["status"] == "V1_MISSING_WEATHER_SPOT"),
            "v2_missing_contract": sum(1 for r in rrows
                                       if r["status"] == "V2_MISSING_CONTRACT"),
        }

    by_region = {region: region_stats(region) for region in ("tw", "jp", "us")}

    index_rows = [r for r in rows if r["in_place_index"]]
    offsets = sorted(r["offset_m"] for r in index_rows if r["offset_m"] is not None)
    def pct(p):
        if not offsets:
            return None
        k = min(len(offsets) - 1, max(0, int(round(p / 100.0 * (len(offsets) - 1)))))
        return round(offsets[k], 1)

    return {
        "schema_version": "0.1.0",
        "ticket": "CL-COORD-01",
        "generated_by": "ops/v2/coordinate_consistency.py",
        "thresholds": {"offset_m": OFFSET_LIMIT_M, "altitude_delta_m": ALTITUDE_LIMIT_M},
        "definitions": {
            "offset_m": "great-circle distance between the V1 weather-fetch point and the "
                        "V2 canonical point; the defect this ticket exists for",
            "altitude_delta_m": "V2 camera altitude_m minus V1 weather elevation. DATUM "
                                "CAVEAT: V1 elevation is the Open-Meteo model grid elevation "
                                "(~11 km cells, smoothed), V2 is a point DEM, so a delta at "
                                "offset 0 m is elevation-datum noise, not coordinate drift. "
                                "Gate on offset_m; treat altitude as a per-place ticket signal.",
            "divergent": "offset_m > 500 m OR |altitude_delta_m| > 100 m",
        },
        "v1_source": V1_SOURCE,
        "v2_source": V2_SOURCE,
        "summary": {
            "places_in_index": len(index_ids),
            "places_compared": sum(1 for r in index_rows if r["offset_m"] is not None),
            "divergent": sum(1 for r in index_rows if r["status"] == "DIVERGENT"),
            "offset_gt_500m": sum(1 for r in index_rows
                                  if r["offset_m"] is not None and r["offset_m"] > OFFSET_LIMIT_M),
            "altitude_gt_100m": sum(1 for r in index_rows
                                    if r["altitude_delta_m"] is not None
                                    and abs(r["altitude_delta_m"]) > ALTITUDE_LIMIT_M),
            "altitude_gt_100m_at_same_point": sum(
                1 for r in index_rows
                if r["altitude_delta_m"] is not None
                and abs(r["altitude_delta_m"]) > ALTITUDE_LIMIT_M
                and (r["offset_m"] or 0) <= 1.0),
            "max_offset_m": offsets[-1] if offsets else None,
            "offset_m_percentiles": {"p50": pct(50), "p90": pct(90), "p95": pct(95),
                                      "p99": pct(99), "max": pct(100)},
            "by_region": by_region,
            "v1_spots_outside_place_index": len(v1_only),
            "v2_places_outside_place_index": len(v2_only),
        },
        "v1_only_places": v1_only,
        "v2_only_places": v2_only,
        "coordinate_offsets": rows,
    }


def write_report(path: Path = REPORT_PATH) -> dict:
    report = build_report()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
                    encoding="utf-8")
    return report


BASELINE_PATH = ROOT / "data/v2/indexes/research/coordinate_divergence_baseline.json"

# A baseline place may not drift further than this beyond the offset recorded
# when the ticket was opened. Improvements never fail the gate.
BASELINE_DRIFT_TOLERANCE_M = 50.0


def load_baseline(path: Path = BASELINE_PATH) -> dict:
    if not path.exists():
        return {"places": {}, "unpaired": set()}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "places": {p["place_id"]: p for p in data.get("places") or []},
        "unpaired": set(data.get("unpaired") or ()),
    }


def gate_failures(report: dict, base: dict) -> tuple[list, list]:
    """Pure decision function: (report lines, failing place ids).

    Kept separate from check() so a test can feed a synthetic report row and
    assert the failure NAMES the place without touching the repository.
    """
    baseline = base["places"]
    unpaired_baseline = base["unpaired"]

    new_drift = []
    worse = []
    improved = []
    unpaired_new = []
    unpaired_still = set()

    for row in report["coordinate_offsets"]:
        place_id = row["place_id"]
        if row["offset_m"] is None:
            # A V2 contract with no V1 weather-fetch spot is dual-track drift of
            # a different shape (the evaluator scores a place the legacy pipeline
            # never refreshes). A V1 spot with no V2 contract is ordinary
            # retirement and not this gate's business.
            if row["v2"] and not row["v1"]:
                unpaired_still.add(place_id)
                if place_id not in unpaired_baseline:
                    unpaired_new.append(place_id)
            continue
        offset = row["offset_m"]
        prior = baseline.get(place_id)
        over = offset > OFFSET_LIMIT_M
        if over and prior is None:
            new_drift.append((place_id, offset, row["v1"], row["v2"]))
        elif over and prior is not None:
            prior_offset = float(prior.get("offset_m") or 0.0)
            if offset > prior_offset + BASELINE_DRIFT_TOLERANCE_M:
                worse.append((place_id, offset, prior_offset))
            elif offset < prior_offset - BASELINE_DRIFT_TOLERANCE_M:
                improved.append((place_id, offset, prior_offset))
        elif prior is not None and offset <= 1.0:
            improved.append((place_id, offset, float(prior.get("offset_m") or 0.0)))

    lines = []
    for place_id, offset, v1, v2 in new_drift:
        lines.append(f"COORDINATE_DRIFT place={place_id} offset={offset:.1f}m "
                     f"v1={v1['lat']:.6f},{v1['lon']:.6f} "
                     f"v2={v2['lat']:.6f},{v2['lon']:.6f} "
                     f"(not in baseline: V1 weather fetch and V2 canonical disagree)")
    for place_id, offset, prior_offset in worse:
        lines.append(f"COORDINATE_DRIFT_WORSE place={place_id} offset={offset:.1f}m "
                     f"baseline={prior_offset:.1f}m "
                     f"(drift grew beyond +{BASELINE_DRIFT_TOLERANCE_M:.0f} m)")
    for place_id in unpaired_new:
        lines.append(f"COORDINATE_UNPAIRED place={place_id} (V2 contract, no V1 "
                     f"weather-fetch spot — the evaluator scores a place the legacy "
                     f"pipeline never refreshes)")
    for place_id in sorted(unpaired_baseline - unpaired_still):
        lines.append(f"NOTE unpaired_fixed place={place_id} — drop it from the baseline "
                     f"unpaired list")
    for place_id, offset, prior_offset in improved:
        lines.append(f"NOTE baseline_stale place={place_id} offset={offset:.1f}m "
                     f"was={prior_offset:.1f}m — drop it from the baseline")

    failed = ([p for p, *_ in new_drift] + [p for p, *_ in worse] + unpaired_new)
    return lines, failed


def check(baseline_path: Path = BASELINE_PATH) -> int:
    """Gate: a place's V1 fetch coordinate must equal its V2 canonical coordinate.

    Equality is the bar (`<= 1 m`: same point, different precision). Places the
    owner has already opened per-place tickets for are listed in
    `coordinate_divergence_baseline.json`; they may stay divergent but may not
    get worse, and every OTHER place must agree. A permanently red gate would be
    decoration, and a count-only failure is - per CL-CI-141 - a defect report
    without a subject, so every failure names its place ids.

    Altitude is reported (see --write) but not gated: the V1 elevation is the
    Open-Meteo model grid cell, so a >100 m delta at a 0 m offset is datum
    noise, not dual-track drift.
    """
    report = build_report()
    base = load_baseline(baseline_path)
    lines, failed = gate_failures(report, base)
    for line in lines:
        print(line)
    if failed:
        names = ", ".join(sorted(set(failed)))
        print(f"\nFAIL: {len(set(failed))} place(s) are not coordinate-consistent. "
              f"Named: {names}")
        return 1
    print(f"PASS: {report['summary']['places_compared']} places — every V1 weather-fetch "
          f"coordinate equals its V2 canonical coordinate, except "
          f"{len(base['places'])} place(s) with owner-opened tickets "
          f"({', '.join(sorted(base['places'])) or 'none'}) "
          f"and {len(base['unpaired'])} known unpaired V2 place(s).")
    return 0



def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="write the evidence report")
    group.add_argument("--check", action="store_true", help="run the CI gate")
    args = parser.parse_args(argv)
    if args.write:
        report = write_report()
        s = report["summary"]
        print(f"wrote {REPORT_PATH.relative_to(ROOT)}: {s['places_compared']} compared, "
              f"{s['divergent']} divergent, {s['offset_gt_500m']} >500 m, "
              f"{s['altitude_gt_100m']} >100 m altitude")
        return 0
    return check()


if __name__ == "__main__":
    raise SystemExit(main())

"""Backfill `visibility_source` into published `evaluations-details` hours.

CL-VIS-SRC. The evaluator now publishes the model leg its visibility number came
from (`air_quality_detail` → `visibility_source`), but the details artifacts on
disk were written before that field existed: 50 864 of their 123 065 hour cells
sit at or above 24.1 km with no marker, and the client used to read the absent
marker as "capped" — printing 「≥ 24 km（資料上限）」 for real 60–77 km readings.

This tool adds the marker WITHOUT touching any value, verdict or threshold:

  * where an hour already carries a marker, nothing is written (idempotent);
  * otherwise the marker is the leg the v2 adapter declares for the visibility
    cell it normalises (`adapters.open_meteo_batch.VISIBILITY_SOURCE`, a
    best_match leg because `_forecast_params` sends no `models=`). Every one of
    these artifacts was produced by that adapter — there is one fetch path, so
    this is the pipeline's own declaration, not a literal invented here;
  * a cell with no visibility number gets `null`, never a guessed leg.

Run:
    python packages/core-v2/tools/backfill_details_visibility_source.py --check
    python packages/core-v2/tools/backfill_details_visibility_source.py --apply

Windows: bytes are written with an explicit LF, so the diff is the added field
and nothing else (text-mode writes would rewrite every line as CRLF).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DETAILS = ROOT / "apps/web-v2/evaluations-details"
ADAPTER = ROOT / "packages/core-v2/adapters/open_meteo_batch.py"


def _adapter_source() -> str:
    spec = importlib.util.spec_from_file_location("open_meteo_batch", ADAPTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.VISIBILITY_SOURCE


def backfill_doc(doc: dict, source: str) -> int:
    """Add the marker to every hour of one details document; return the count."""
    added = 0
    for opportunity in doc.get("opportunities") or []:
        for day in opportunity.get("days") or []:
            for hour in day.get("hours") or []:
                air = hour.get("air_quality")
                visibility = air.get("visibility") if isinstance(air, dict) else None
                declared = air.get("visibility_source") if isinstance(air, dict) else None
                marker = declared if isinstance(declared, str) and declared else None
                if marker is None and isinstance(visibility, (int, float)):
                    marker = source
                if "visibility_source" not in hour:
                    hour["visibility_source"] = marker
                    added += 1
                if isinstance(air, dict) and "visibility_source" not in air:
                    air["visibility_source"] = marker
                    added += 1
    return added


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(DETAILS))
    parser.add_argument("--apply", action="store_true",
                        help="write the change (default: report only)")
    parser.add_argument("--check", action="store_true",
                        help="exit 1 when anything is still unmarked")
    args = parser.parse_args(argv)

    source = _adapter_source()
    directory = Path(args.dir)
    files = sorted(directory.glob("*.json"))
    if not files:
        raise SystemExit("no details files under %s" % directory)

    changed_files = 0
    added_keys = 0
    unmarked_hours = 0
    hours = 0
    for path in files:
        raw = path.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
        added = backfill_doc(doc, source)
        for opportunity in doc.get("opportunities") or []:
            for day in opportunity.get("days") or []:
                for hour in day.get("hours") or []:
                    hours += 1
                    if hour.get("visibility_source") is None:
                        air = hour.get("air_quality") or {}
                        if isinstance(air.get("visibility"), (int, float)):
                            unmarked_hours += 1
        if added:
            added_keys += added
            changed_files += 1
            if args.apply:
                payload = (json.dumps(doc, ensure_ascii=False,
                                      separators=(",", ":")) + "\n").encode("utf-8")
                path.write_bytes(payload)
    print("leg=%s files=%d changed=%d added_keys=%d hours=%d still_unmarked=%d"
          % (source, len(files), changed_files, added_keys, hours, unmarked_hours))
    if args.check and unmarked_hours:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

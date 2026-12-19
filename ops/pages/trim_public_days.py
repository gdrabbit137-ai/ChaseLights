#!/usr/bin/env python3
"""WEB-FREE-2D — trim the PUBLIC day artifacts to today + tomorrow.

The public site (and the App's free tier) shows two days; the seven-day data is
served by the Worker to Pro accounts. Trimming happens here, at publish time, so
the repository keeps the full artifacts and `update_evaluations.yml` is never
touched (owner red line).

Inputs (inside the built dist directory):
  apps/web-v2/evaluations-latest.json
  data/v2/evaluations/subject-cards-<stamp>.json

Usage: python3 trim_public_days.py <dist_dir> [--days 2]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_DAYS = 2


def keep_dates(dates, days: int) -> list[str]:
    """Today (Asia/Taipei) onward, `days` of them; otherwise the last `days`.

    Taking the first N of the whole set shipped yesterday's date as one of the
    two public days — that is a day nobody can shoot any more.
    """
    ordered = sorted({d for d in dates if isinstance(d, str) and len(d) == 10})
    today = datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()
    forward = [d for d in ordered if d >= today]
    return forward[:days] if forward else ordered[-days:]


def trim_evaluations(path: Path, days: int) -> tuple[int, int]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    places = doc.get("places") or []
    all_dates = [d.get("local_date") for p in places for o in p.get("opportunities") or []
                 for d in o.get("days") or []]
    keep = set(keep_dates(all_dates, days))
    dropped = 0
    for place in places:
        for opp in place.get("opportunities") or []:
            before = len(opp.get("days") or [])
            opp["days"] = [d for d in opp.get("days") or [] if d.get("local_date") in keep]
            dropped += before - len(opp["days"])
    doc["public_window_days"] = days
    doc["public_window_dates"] = sorted(keep)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(keep), dropped


def trim_subject_cards(path: Path, days: int) -> tuple[int, int]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    places = doc.get("places") or {}
    all_dates = []
    for pid, by_date in places.items():
        if pid == "spot_names" or not isinstance(by_date, dict):
            continue
        all_dates.extend([d for d in by_date if isinstance(d, str) and len(d) == 10])
    keep = set(keep_dates(all_dates, days))
    dropped = 0
    for pid, by_date in list(places.items()):
        if pid == "spot_names" or not isinstance(by_date, dict):
            continue
        for d in [d for d in by_date if isinstance(d, str) and len(d) == 10 and d not in keep]:
            by_date.pop(d, None)
            dropped += 1
    doc["public_window_days"] = days
    doc["public_window_dates"] = sorted(keep)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(keep), dropped


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: trim_public_days.py <dist_dir> [--days N]", file=sys.stderr)
        return 64
    root = Path(argv[1])
    days = DEFAULT_DAYS
    if "--days" in argv:
        days = int(argv[argv.index("--days") + 1])
    if not root.is_dir():
        print(f"trim_public_days: {root} is not a directory", file=sys.stderr)
        return 64

    worked = 0
    ev = root / "apps" / "web-v2" / "evaluations-latest.json"
    if ev.is_file():
        kept, dropped = trim_evaluations(ev, days)
        print(f"trim_public_days: evaluations-latest.json → {kept} day(s), {dropped} day row(s) dropped")
        worked += 1

    for sc in sorted((root / "data" / "v2" / "evaluations").glob("subject-cards-[0-9]*.json")):
        kept, dropped = trim_subject_cards(sc, days)
        print(f"trim_public_days: {sc.name} → {kept} day(s), {dropped} place-day(s) dropped")
        worked += 1

    if not worked:
        print("trim_public_days: nothing to trim (no public day artifacts in dist)", file=sys.stderr)
        return 65
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

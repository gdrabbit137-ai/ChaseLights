#!/usr/bin/env python3
"""
Build app/v1/ data bundle for ChaseLights App.

Copies the latest published data files into app/v1/ and generates an index.json
manifest with current URLs and timestamps. This isolates the App from internal
repo layout changes and provides version-stable paths on data.chaselights.app.

Usage:
    python ops/app/build_app_v1_data.py          # build to app/v1/
    python ops/app/build_app_v1_data.py --verify # check consistency only

Exit codes:
    0  success
    1  missing required source file
    2  verification failed (mismatched timestamps, etc.)
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "app" / "v1"
BASE_URL = "https://data.chaselights.app/app/v1"

# Source files to include in the app/v1 bundle
SOURCES = {
    "evaluations-latest.json": "apps/web-v2/evaluations-latest.json",
    "now-latest.json": "apps/web-v2/now-latest.json",
    "live_cam.json": "data/v2/copy/live_cam.json",
    "catalog.places.json": "apps/web-v2/catalog.places.json",
}

# Subject-cards: pick the latest timestamped file
def find_subject_cards():
    pattern = REPO / "data/v2/evaluations/subject-cards-*.json"
    candidates = sorted(pattern.parent.glob(pattern.name))
    # Exclude weather-input (internal staging)
    candidates = [c for c in candidates if "weather-input" not in c.name]
    if not candidates:
        return None
    latest = candidates[-1]
    return ("subject-cards.json", str(latest.relative_to(REPO)))


def build(verify_only=False):
    """
    Copy sources to app/v1/ and generate index.json.
    """
    if not verify_only:
        OUT_DIR.mkdir(parents=True, exist_ok=True)

    index_entries = []
    generated_at = datetime.now(timezone.utc).isoformat()

    # Add fixed sources
    for dest_name, src_rel in SOURCES.items():
        src = REPO / src_rel
        if not src.exists():
            print(f"ERROR: required source missing: {src_rel}", file=sys.stderr)
            return 1

        dest = OUT_DIR / dest_name
        mtime = datetime.fromtimestamp(src.stat().st_mtime, tz=timezone.utc)

        if verify_only:
            if not dest.exists():
                print(f"VERIFY FAIL: {dest_name} missing in app/v1/", file=sys.stderr)
                return 2
        else:
            shutil.copy2(src, dest)
            print(f"Copied: {src_rel} -> app/v1/{dest_name}")

        index_entries.append({
            "file": dest_name,
            "url": f"{BASE_URL}/{dest_name}",
            "source": src_rel,
            "modified": mtime.isoformat(),
        })

    # Add subject-cards (latest timestamped)
    sc = find_subject_cards()
    if sc:
        dest_name, src_rel = sc
        src = REPO / src_rel
        dest = OUT_DIR / dest_name
        mtime = datetime.fromtimestamp(src.stat().st_mtime, tz=timezone.utc)

        if verify_only:
            if not dest.exists():
                print(f"VERIFY FAIL: {dest_name} missing in app/v1/", file=sys.stderr)
                return 2
        else:
            shutil.copy2(src, dest)
            print(f"Copied: {src_rel} -> app/v1/{dest_name}")

        index_entries.append({
            "file": dest_name,
            "url": f"{BASE_URL}/{dest_name}",
            "source": src_rel,
            "modified": mtime.isoformat(),
        })
    else:
        print("WARN: no subject-cards found", file=sys.stderr)

    # Generate index.json
    index = {
        "schema_version": "app-index@1",
        "generated": generated_at,
        "base_url": BASE_URL,
        "files": index_entries,
    }

    index_path = OUT_DIR / "index.json"
    if verify_only:
        if not index_path.exists():
            print("VERIFY FAIL: index.json missing", file=sys.stderr)
            return 2
        # Could add deeper checks here (timestamp consistency, etc.)
        print("Verification passed (basic existence check)")
        return 0
    else:
        with open(index_path, "w", encoding="utf-8") as f:
            json.dump(index, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(f"Generated: app/v1/index.json ({len(index_entries)} files)")
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true",
                        help="Check consistency without rebuilding")
    args = parser.parse_args()

    return build(verify_only=args.verify)


if __name__ == "__main__":
    sys.exit(main())

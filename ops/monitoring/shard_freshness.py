#!/usr/bin/env python3
"""Weather-shard freshness heartbeat (CL-CI-150).

Background
----------
On 2026-12-02 the 3-hourly ``update_weather.yml`` stopped firing and the
per-place weather shards under ``weather_details/<region>/<place>.json`` went
15 hours stale. Nothing noticed until an evaluation run tried to publish: the
now-sidecar failed closed (``NOW_SIDECAR_STALE_SHARDS 459/459``), withdrew
``now-latest.json`` and every card silently fell back to the day chip. The
first person told about it was a visitor.

This script is the early warning. It reads the ``updated_at`` stamp of a small
SAMPLE of shards spread across the regions and exits non-zero when the NEWEST
sampled stamp is older than a threshold (default 6 h = two 3-hour schedule
periods). Reading the newest stamp — not the oldest — means the gate answers
"did the refresh run at all?", which is exactly what broke; individual late
shards stay a sidecar concern.

Transport
---------
Shards live in Cloudflare R2, not in git, so this reuses the repo's one R2
path: ``ops/pages/r2_pull.py`` (same ``R2_*`` environment variables, same
boto3 client). Listing ``weather_details/`` is a single ``list_objects_v2``
call for ~473 keys; each sampled shard is then fetched with an 8 KiB ranged
GET, because every real shard puts ``updated_at`` in the first ~40 bytes. No
new credentials, no new transport.

When no R2 credentials are present the script falls back to the published data
plane over HTTPS (``data.chaselights.app``), using the place list from the
already-published ``apps/web-v2/now-latest.json`` — the same URL shape the
browser uses.

Offline use
-----------
``--sample-file`` (or ``SHARD_FRESHNESS_SAMPLE``) reads the sample from a JSON
fixture instead of the network, which is how the tests run:

    {"sampled_at": "2026-12-02T09:00:00Z",
     "shards": [{"key": "weather_details/tw/tw-1.json",
                 "updated_at": "2026-12-02T08:00:00Z"}, ...]}

Exit codes
----------
    0  fresh        newest sampled stamp within the threshold
    2  stale        newest sampled stamp older than the threshold
    3  no sample    nothing readable / empty sample (never a quiet pass)
    4  bad config   threshold or --now unparseable, unknown --source
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MAX_AGE_HOURS = 6.0
ENV_MAX_AGE_HOURS = "SHARD_FRESHNESS_MAX_AGE_HOURS"
ENV_SAMPLE_FILE = "SHARD_FRESHNESS_SAMPLE"
DEFAULT_SAMPLE_SIZE = 20
SHARD_PREFIX = "weather_details/"
DEFAULT_HTTP_BASE = "https://data.chaselights.app"
NOW_SIDECAR_URL = "https://chaselights.app/apps/web-v2/now-latest.json"
STAMP_READ_BYTES = 8192

EXIT_OK = 0
EXIT_STALE = 2
EXIT_NO_SAMPLE = 3
EXIT_BAD_CONFIG = 4

OK_CODE = "SHARD_FRESHNESS_OK"
STALE_CODE = "SHARD_FRESHNESS_STALE"
NO_SAMPLE_CODE = "SHARD_FRESHNESS_NO_SAMPLE"


class StaleSample(RuntimeError):
    """Nothing usable could be sampled — fail loudly, never pass quietly."""


# --------------------------------------------------------------- time helpers
def parse_instant(value) -> datetime:
    """ISO-8601 (Z or an offset, optional fraction) -> aware UTC datetime."""
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value or "").strip()
        if not text:
            raise ValueError("empty instant")
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fmt_hours(hours: float) -> str:
    return "%.1fh" % hours


# ------------------------------------------------------------ sample building
def select_sample(keys, size: int = DEFAULT_SAMPLE_SIZE) -> list[str]:
    """One key out of each of ``size`` even slices of the sorted key list.

    Sorted keys group by region prefix (jp/, tw/, us/), so even slicing spreads
    the sample across regions instead of landing inside one.
    """
    ordered = sorted(keys)
    if not ordered:
        return []
    count = min(max(1, size), len(ordered))
    picked = []
    for i in range(count):
        idx = (i * len(ordered)) // count
        key = ordered[idx]
        if key not in picked:
            picked.append(key)
    return picked


def region_of(key: str) -> str:
    parts = key.split("/")
    return parts[1] if len(parts) > 2 else "?"


def _stamp_from_head(head: bytes):
    """Pull ``updated_at`` out of the first bytes of a shard document."""
    marker = b'"updated_at"'
    idx = head.find(marker)
    if idx < 0:
        return None
    tail = head[idx + len(marker):]
    colon = tail.find(b":")
    if colon < 0:
        return None
    after = tail[colon + 1:].lstrip()
    if not after.startswith(b'"'):
        return None
    end = after.find(b'"', 1)
    if end < 0:
        return None
    try:
        return after[1:end].decode("utf-8").strip() or None
    except UnicodeDecodeError:
        return None


def _merge_stamp(sample: list[dict], key: str, head: bytes) -> None:
    stamp = _stamp_from_head(head)
    if stamp:
        sample.append({"key": key, "updated_at": stamp})
    else:
        sample.append({"key": key, "error": "no updated_at in first %d bytes" % STAMP_READ_BYTES})


def sample_from_r2(size: int = DEFAULT_SAMPLE_SIZE) -> list[dict]:
    """List weather_details/ through r2_pull's client, stamp-read the sample."""
    pages = Path(__file__).resolve().parents[1] / "pages"
    if str(pages) not in sys.path:
        sys.path.insert(0, str(pages))
    import r2_pull  # noqa: PLC0415 — only needed on the live path

    bucket = os.environ.get("R2_BUCKET", "chaselights-data")
    s3 = r2_pull.client()
    keys = [key for key, _size in r2_pull.list_keys(s3, bucket, SHARD_PREFIX) if key.endswith(".json")]
    if not keys:
        raise StaleSample("no objects under %s in %s" % (SHARD_PREFIX, bucket))

    sample: list[dict] = []
    for key in select_sample(keys, size):
        try:
            obj = s3.get_object(Bucket=bucket, Key=key, Range="bytes=0-%d" % (STAMP_READ_BYTES - 1))
            _merge_stamp(sample, key, obj["Body"].read(STAMP_READ_BYTES))
        except Exception as exc:  # noqa: BLE001 — one bad key must not hide the rest
            sample.append({"key": key, "error": "%s: %s" % (type(exc).__name__, exc)})
    return sample


def sample_from_http(size: int = DEFAULT_SAMPLE_SIZE,
                     base_url: str = DEFAULT_HTTP_BASE,
                     sidecar_url: str = NOW_SIDECAR_URL,
                     timeout: float = 30.0) -> list[dict]:
    """Public data-plane fallback: place ids from now-latest.json, ranged GETs."""
    with urllib.request.urlopen(sidecar_url, timeout=timeout) as resp:  # noqa: S310
        sidecar = json.loads(resp.read().decode("utf-8"))
    places = sidecar.get("places") or {}
    keys = ["%s%s/%s.json" % (SHARD_PREFIX, pid.split("-", 1)[0], pid) for pid in places]
    if not keys:
        raise StaleSample("now-latest.json lists no places")

    sample: list[dict] = []
    for key in select_sample(keys, size):
        url = "%s/%s" % (base_url.rstrip("/"), key)
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-%d" % (STAMP_READ_BYTES - 1)})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                head = resp.read(STAMP_READ_BYTES)
            if not _stamp_from_head(head):
                with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310
                    head = resp.read()
            _merge_stamp(sample, key, head)
        except Exception as exc:  # noqa: BLE001
            sample.append({"key": key, "error": "%s: %s" % (type(exc).__name__, exc)})
    return sample


def load_sample_file(path) -> tuple[list[dict], datetime | None]:
    """Read an injected sample fixture. Unreadable file -> StaleSample."""
    try:
        doc = json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise StaleSample("sample file %s unreadable (%s)" % (path, exc)) from exc
    if isinstance(doc, list):
        shards, sampled_at = doc, None
    elif isinstance(doc, dict):
        shards, sampled_at = doc.get("shards"), doc.get("sampled_at")
    else:
        raise StaleSample("sample file %s is neither a list nor an object" % (path,))
    if not isinstance(shards, list):
        raise StaleSample("sample file %s has no 'shards' list" % (path,))
    try:
        stamp = parse_instant(sampled_at) if sampled_at else None
    except ValueError as exc:
        raise StaleSample("sample file %s has a bad sampled_at (%s)" % (path, exc)) from exc
    return [s for s in shards if isinstance(s, dict)], stamp


# ------------------------------------------------------------------ judgement
def evaluate(sample: list[dict], now: datetime, max_age_hours: float) -> dict:
    """Judge one sample. Raises StaleSample when the sample proves nothing."""
    if not isinstance(sample, list) or not sample:
        raise StaleSample("sample is empty — no shard was read")

    readable, unreadable = [], []
    newest = None
    for entry in sample:
        stamp = entry.get("updated_at") if isinstance(entry, dict) else None
        try:
            parsed = parse_instant(stamp) if stamp else None
        except ValueError:
            parsed = None
        if parsed is None:
            unreadable.append(entry.get("key") if isinstance(entry, dict) else repr(entry))
            continue
        readable.append(entry)
        if newest is None or parsed > newest[1]:
            newest = (entry.get("key"), parsed, stamp)

    if newest is None:
        raise StaleSample("none of the %d sampled shards carried a readable updated_at" % len(sample))

    regions = sorted({region_of(str(e.get("key") or "")) for e in readable})
    age_hours = (now - newest[1]).total_seconds() / 3600.0
    result = {
        "ok": age_hours <= max_age_hours,
        "newest_key": newest[0],
        "newest_updated_at": newest[2],
        "age_hours": round(age_hours, 2),
        "max_age_hours": max_age_hours,
        "sampled": len(sample),
        "readable": len(readable),
        "unreadable": unreadable,
        "regions": regions,
        "now": now.isoformat().replace("+00:00", "Z"),
    }
    newest_text = str(newest[2] or "")
    try:
        newest_text = parse_instant(newest[2]).isoformat().replace("+00:00", "Z")
    except ValueError:
        pass
    if result["ok"]:
        result["code"] = OK_CODE
        result["message"] = (
            "%s newest_updated_at=%s age=%s <= %s threshold "
            "(sampled=%d readable=%d regions=%s)"
            % (OK_CODE, newest_text, fmt_hours(age_hours), fmt_hours(max_age_hours),
               len(sample), len(readable), ",".join(regions) or "?")
        )
    else:
        result["code"] = STALE_CODE
        result["message"] = (
            "%s newest sampled shard %s has updated_at=%s — age %s > %s threshold "
            "(sampled=%d readable=%d unreadable=%d regions=%s). "
            "The 3-hourly weather refresh has not produced fresh shards."
            % (STALE_CODE, newest[0], newest_text, fmt_hours(age_hours), fmt_hours(max_age_hours),
               len(sample), len(readable), len(unreadable), ",".join(regions) or "?")
        )
    return result


def max_age_from_env(default: float = DEFAULT_MAX_AGE_HOURS) -> float:
    raw = os.environ.get(ENV_MAX_AGE_HOURS)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError("%s=%r is not a number" % (ENV_MAX_AGE_HOURS, raw)) from exc
    if value <= 0:
        raise ValueError("%s=%r must be > 0" % (ENV_MAX_AGE_HOURS, raw))
    return value


# ----------------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Weather shard freshness heartbeat")
    ap.add_argument("--max-age-hours", type=float, default=None,
                    help="threshold in hours (default %s; env %s)" % (DEFAULT_MAX_AGE_HOURS, ENV_MAX_AGE_HOURS))
    ap.add_argument("--sample-size", type=int, default=DEFAULT_SAMPLE_SIZE,
                    help="how many shards to read (default %d)" % DEFAULT_SAMPLE_SIZE)
    ap.add_argument("--source", choices=("auto", "r2", "http", "file"), default="auto",
                    help="auto = R2 when credentials exist, else public HTTPS")
    ap.add_argument("--sample-file", default=os.environ.get(ENV_SAMPLE_FILE),
                    help="read the sample from this JSON fixture instead of the network")
    ap.add_argument("--base-url", default=DEFAULT_HTTP_BASE)
    ap.add_argument("--now", default=None, help="override the wall clock (ISO-8601)")
    ap.add_argument("--json", action="store_true", help="print the verdict as JSON")
    args = ap.parse_args(argv)

    try:
        max_age = args.max_age_hours if args.max_age_hours is not None else max_age_from_env()
        now = parse_instant(args.now) if args.now else datetime.now(timezone.utc)
    except ValueError as exc:
        print("SHARD_FRESHNESS_BAD_CONFIG %s" % exc, file=sys.stderr)
        return EXIT_BAD_CONFIG
    if max_age <= 0:
        print("SHARD_FRESHNESS_BAD_CONFIG max age must be > 0", file=sys.stderr)
        return EXIT_BAD_CONFIG

    try:
        if args.source == "file" or args.sample_file:
            if not args.sample_file:
                raise StaleSample("--source file needs --sample-file")
            sample, sampled_at = load_sample_file(args.sample_file)
            if args.now is None and sampled_at is not None:
                now = sampled_at
        elif args.source == "r2" or (args.source == "auto" and _r2_ready()):
            sample = sample_from_r2(args.sample_size)
        else:
            sample = sample_from_http(args.sample_size, args.base_url)
    except StaleSample as exc:
        print("%s %s" % (NO_SAMPLE_CODE, exc), file=sys.stderr)
        return EXIT_NO_SAMPLE

    try:
        verdict = evaluate(sample, now, max_age)
    except StaleSample as exc:
        print("%s %s" % (NO_SAMPLE_CODE, exc), file=sys.stderr)
        return EXIT_NO_SAMPLE

    if args.json:
        print(json.dumps(verdict, ensure_ascii=False, indent=2))
    else:
        print(verdict["message"], file=sys.stdout if verdict["ok"] else sys.stderr)
    if verdict["unreadable"]:
        print("unreadable shards: %s" % ", ".join(str(k) for k in verdict["unreadable"]), file=sys.stderr)
    return EXIT_OK if verdict["ok"] else EXIT_STALE


def _r2_ready() -> bool:
    return all(os.environ.get(k) for k in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_ENDPOINT"))


if __name__ == "__main__":
    sys.exit(main())

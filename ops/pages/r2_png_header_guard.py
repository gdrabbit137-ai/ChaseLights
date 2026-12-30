#!/usr/bin/env python3
"""Keep the weathergrid PNG objects' Cache-Control honest.

Why this exists
---------------
``weathergrid/png/**`` frames are rewritten in place every cycle under fixed
names (``f000.png``, ``f012.png`` ...), so they must NOT be served with an
immutable cache: a client that cached f000.png for a year keeps showing the
previous cycle. ``ops/pages/r2_sync.py`` sets ``public, max-age=600`` for those
keys, but at least one producer uploads them from outside this repository and
still writes the old ``max-age=31536000, immutable`` metadata. Cache-Control
lives on the object, so a code change in this repo cannot correct what that
producer writes.

This guard re-stamps any PNG object whose Cache-Control drifted, so a rogue
uploader is corrected within one run instead of being served stale until
somebody notices.

Usage:
    python ops/pages/r2_png_header_guard.py            # dry-run: report drift
    python ops/pages/r2_png_header_guard.py --apply    # re-stamp drifted keys

Credentials (S3 API): R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY, optional
R2_BUCKET / R2_ENDPOINT.

Exit codes: 0 nothing to do / all re-stamped; 1 some re-stamp failed;
2 credentials missing.
"""
from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

PREFIX = "weathergrid/png/"
TARGET_CACHE_CONTROL = "public, max-age=600"
DEFAULT_BUCKET = "chaselights-data"
DEFAULT_ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "218303e56b40f3bc72f70bcc975fda64")


def client(endpoint: str):
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise SystemExit("boto3 is required (pip install boto3)")
    ak = os.environ.get("R2_ACCESS_KEY_ID")
    sk = os.environ.get("R2_SECRET_ACCESS_KEY")
    if not ak or not sk:
        print("R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY are not set", file=sys.stderr)
        raise SystemExit(2)
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=ak,
        aws_secret_access_key=sk,
        region_name="auto",
        config=Config(signature_version="s3v4", max_pool_connections=32),
    )


def list_keys(s3, bucket: str):
    token = None
    while True:
        kwargs = {"Bucket": bucket, "Prefix": PREFIX, "MaxKeys": 1000}
        if token:
            kwargs["ContinuationToken"] = token
        page = s3.list_objects_v2(**kwargs)
        for obj in page.get("Contents", []):
            yield obj["Key"]
        if not page.get("IsTruncated"):
            return
        token = page.get("NextContinuationToken")


def restamp(s3, bucket: str, key: str, apply: bool) -> str:
    head = s3.head_object(Bucket=bucket, Key=key)
    if head.get("CacheControl") == TARGET_CACHE_CONTROL:
        return "ok"
    if not apply:
        return "drift"
    s3.copy_object(
        Bucket=bucket,
        Key=key,
        CopySource={"Bucket": bucket, "Key": key},
        MetadataDirective="REPLACE",
        ContentType=head.get("ContentType") or "image/png",
        CacheControl=TARGET_CACHE_CONTROL,
    )
    return "fixed"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="re-stamp drifted objects")
    ap.add_argument("--bucket", default=os.environ.get("R2_BUCKET", DEFAULT_BUCKET))
    ap.add_argument("--endpoint", default=os.environ.get(
        "R2_ENDPOINT", f"https://{DEFAULT_ACCOUNT}.r2.cloudflarestorage.com"))
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    s3 = client(args.endpoint)
    keys = list(list_keys(s3, args.bucket))
    if not keys:
        raise SystemExit(f"no objects under {PREFIX} in {args.bucket} — refusing to report a clean pass")

    counts = {"ok": 0, "drift": 0, "fixed": 0, "failed": 0}
    drifted = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(restamp, s3, args.bucket, k, args.apply): k for k in keys}
        for fut in as_completed(futures):
            key = futures[fut]
            try:
                result = fut.result()
            except Exception as exc:  # noqa: BLE001 - report and keep going
                counts["failed"] += 1
                print(f"  FAIL {key}: {exc}", file=sys.stderr)
                continue
            counts[result] += 1
            if result == "drift":
                drifted.append(key)

    print(f"scanned={len(keys)} ok={counts['ok']} drift={counts['drift']} "
          f"fixed={counts['fixed']} failed={counts['failed']}")
    if drifted:
        for key in sorted(drifted)[:10]:
            print(f"  drift: {key}")
        if len(drifted) > 10:
            print(f"  ... {len(drifted) - 10} more")
    if not args.apply and drifted:
        print("dry-run: pass --apply to re-stamp")
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())

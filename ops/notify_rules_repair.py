#!/usr/bin/env python3
"""CL-UX-03 one-off repair: delete notify_rules rows that address nothing.

The bell popover used to mount its per-subject rows with only the place id, so
tapping 日出 / 夕陽 created a PLACE-level rule (opportunity_id NULL) instead of a
subject rule, and any mount rendered without a resolvable place id could write a
rule with an empty place_id. Rows like that are never what a member meant: they
carry neither a place, nor a subject, nor custom conditions, so the cron can
never match them and the card client can never render them back.

This tool lists them and (with --apply) deletes them THROUGH THE PUBLIC API
(DELETE /api/v1/notify/rules/<id>, the same route the member UI uses), so
nothing else on the account is touched.

What is NEVER deleted:
  * a legitimate place-level rule  (place_id set, opportunity_id null)
  * a subject rule                 (place_id + opportunity_id set)
  * a custom-conditions rule       (custom_conditions set — the private-point
                                    mode stores opportunity_id NULL by contract)

Usage
-----
  # 1) dry run on a saved GET /api/v1/notify/rules payload (safe, offline)
  python ops/notify_rules_repair.py --payload ops/notify_rules_sample.json

  # 2) the real repair: list, then delete
  python ops/notify_rules_repair.py --base https://chaselights.app \
      --cookie "cl_at=<your access cookie>" --apply

The cookie is the `cl_at` HttpOnly session cookie your browser already holds;
copy its value from devtools (Application → Cookies → chaselights.app) while
signed in as the affected member. The owner account is the only one expected to
need this repair, and the tool refuses to run without --apply for deletions.

Exit codes: 0 = ok (nothing to do, or everything deleted), 1 = a delete failed,
2 = usage/api error.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

RULES_PATH = "/api/v1/notify/rules"


def _blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def is_orphan(rule: dict) -> bool:
    """True only for the bug's rule shape: no place, no subject, no conditions."""
    if not isinstance(rule, dict):
        return False
    if not _blank(rule.get("custom_conditions")):
        return False  # private-point custom mode — legitimate, keep it
    if not _blank(rule.get("opportunity_id")):
        return False  # a real subject rule — keep it
    return _blank(rule.get("place_id"))


def select_orphans(rules) -> list:
    return [r for r in (rules or []) if is_orphan(r)]


def classify(rules) -> dict:
    """Counts per rule class, so the report can prove nothing else is touched."""
    out = {"total": 0, "orphan": 0, "place_level": 0, "subject": 0, "custom": 0}
    for r in rules or []:
        out["total"] += 1
        if is_orphan(r):
            out["orphan"] += 1
        elif not _blank(r.get("custom_conditions") if isinstance(r, dict) else None):
            out["custom"] += 1
        elif not _blank(r.get("opportunity_id") if isinstance(r, dict) else None):
            out["subject"] += 1
        else:
            out["place_level"] += 1
    return out


def _request(method: str, url: str, cookie: str, http=None):
    """One JSON request. `http` is injectable so tests never hit the network."""
    if http is not None:
        return http(method, url)
    req = urllib.request.Request(url, method=method)
    req.add_header("Accept", "application/json")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as exc:  # 401/404/5xx all surface honestly
        body = exc.read().decode("utf-8") or "{}"
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"error": body[:200]}


def fetch_rules(base: str, cookie: str, http=None) -> list:
    status, body = _request("GET", base.rstrip("/") + RULES_PATH, cookie, http)
    if status != 200 or not isinstance(body, dict):
        raise SystemExit(f"GET {RULES_PATH} failed: HTTP {status} {body}")
    return list(body.get("rules") or [])


def delete_rule(base: str, cookie: str, rule_id: str, http=None) -> bool:
    status, body = _request(
        "DELETE", base.rstrip("/") + RULES_PATH + "/" + str(rule_id), cookie, http
    )
    return status == 200 and isinstance(body, dict) and body.get("ok") is True


def repair(rules, base: str, cookie: str, apply: bool, http=None, out=None) -> dict:
    out = out or (lambda *_: None)
    summary = classify(rules)
    doomed = select_orphans(rules)
    out(f"notify_rules: {summary['total']} total | orphan={summary['orphan']} "
        f"place_level={summary['place_level']} subject={summary['subject']} custom={summary['custom']}")
    for r in doomed:
        out(f"  orphan: id={r.get('id')!r} place_id={r.get('place_id')!r} "
            f"opportunity_id={r.get('opportunity_id')!r} created_at={r.get('created_at')!r}")
    deleted, failed = [], []
    if apply:
        for r in doomed:
            rid = r.get("id")
            if not rid:
                continue
            if delete_rule(base, cookie, rid, http):
                deleted.append(rid)
                out(f"  deleted {rid}")
            else:
                failed.append(rid)
                out(f"  FAILED  {rid}")
    out(f"repair: {len(deleted)} deleted, {len(failed)} failed, "
        f"{len(doomed) - len(deleted) - len(failed)} pending"
        + ("" if apply else " (dry run — pass --apply to delete)"))
    return {"summary": summary, "orphans": [r.get("id") for r in doomed],
            "deleted": deleted, "failed": failed}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--payload", help="saved GET /api/v1/notify/rules JSON (offline dry run)")
    ap.add_argument("--base", default="https://chaselights.app", help="site origin")
    ap.add_argument("--cookie", default="", help='session cookie, e.g. "cl_at=..."')
    ap.add_argument("--apply", action="store_true", help="actually DELETE the orphans")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    args = ap.parse_args(argv)

    if args.payload:
        with open(args.payload, encoding="utf-8") as fh:
            body = json.load(fh)
        rules = body.get("rules") if isinstance(body, dict) else body
        if rules is None:
            print("payload carries no rules[]", file=sys.stderr)
            return 2
    else:
        if not args.cookie:
            print("--cookie is required for a live run (or use --payload offline)", file=sys.stderr)
            return 2
        rules = fetch_rules(args.base, args.cookie)

    sink = (lambda *_a, **_k: None) if args.json else (lambda msg: print(msg))
    result = repair(rules, args.base, args.cookie, apply=args.apply, out=sink)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

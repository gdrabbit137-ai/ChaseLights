#!/usr/bin/env python3
"""Validate every shipped opportunity contract against its pinned schema.

CL-PLAYABLE-160: the postmerge ``w2-real-records`` gate used to pass all 884
contract paths on one command line. Windows caps a command line at 32767
characters, so the gate died with ``WinError 206 (filename or extension too
long)`` the moment the tree grew past ~800 contracts — a local-environment
failure that would have forced the local harness red while CI ubuntu (ARG_MAX
~2 MB) stayed green. The directory is enumerated here instead, in-process, so
the gate measures the contracts and not the shell.

Validation itself is NOT reimplemented: it imports the pinned W1 validator
(``specs/v2/tests/validate_contract.py``) and calls its ``validate_record``
per document, so schema selection by ``schema_version`` and the reference
checks stay exactly the W1-owned code.

Exit code 0 only when every contract validates.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR_PATH = ROOT / "specs/v2/tests/validate_contract.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("w1_validate_contract",
                                                  VALIDATOR_PATH)
    if spec is None or spec.loader is None:
        raise SystemExit("FAIL: cannot load the W1 validator at " + str(VALIDATOR_PATH))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", default=str(ROOT / "data/v2/opportunities"),
                        help="directory of opportunity contracts to validate")
    args = parser.parse_args(argv)
    validator = _load_validator()
    files = sorted(Path(args.dir).glob("*.json"))
    if not files:
        print("FAIL: no contracts found under " + str(args.dir), file=sys.stderr)
        return 2
    failed = []
    for path in files:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            errors = validator.validate_record(record)
        except (OSError, ValueError) as exc:
            errors = [str(exc)]
        rel = path.relative_to(ROOT) if path.is_absolute() else path
        if errors:
            failed.append(rel)
            print("FAIL %s: %s" % (rel, "; ".join(errors)))
        else:
            print("PASS %s" % rel)
    print(json.dumps({"contracts": len(files), "failed": len(failed)}))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

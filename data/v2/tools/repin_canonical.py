"""Re-pin changed canonical records in data/v2/indexes/research/source-lock.json.

Updates blob_sha/sha256 for every record whose working-tree bytes differ from
the pin. commit_sha is set to the task-branch HEAD (bytes live on this branch;
the reviewer/PM gate re-verifies). LF bytes as committed convention.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

# Resolve the repo from this tool's own location (parents[3]) so the pin works
# from any worktree/checkout; the historical absolute path remains available
# as an optional argv[1] override.
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
LOCK = ROOT / "data/v2/indexes/research/source-lock.json"


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def committed_blob(commit_sha, path):
    """Blob id of `path` at `commit_sha`, or None when the commit lacks it."""
    try:
        out = subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-tree", commit_sha, path],
            stderr=subprocess.DEVNULL).decode().strip()
    except subprocess.CalledProcessError:
        return None
    return out.split()[2] if out else None


def main():
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    head = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"]).decode().strip()
    changed = []
    for rec in lock["canonical_records"]:
        path = ROOT / rec["path"]
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != rec["sha256"] or blob(raw) != rec["blob_sha"]:
            rec["sha256"] = hashlib.sha256(raw).hexdigest()
            rec["blob_sha"] = blob(raw)
            rec["commit_sha"] = head
            changed.append(rec["path"])
        elif committed_blob(rec["commit_sha"], rec["path"]) != rec["blob_sha"]:
            # Bytes are already pinned but the pinned commit does not actually
            # carry them (a repin that ran before the commit landed, or a later
            # commit that rewrote the file without re-pinning). The pin is then
            # not provenance, and research_index rejects it as commit:path
            # mismatch; point it at the commit that now holds these bytes.
            rec["commit_sha"] = head
            changed.append(rec["path"])
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    print(json.dumps({"repinned": len(changed), "head": head}, ensure_ascii=False))
    for c in changed:
        print(" -", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())

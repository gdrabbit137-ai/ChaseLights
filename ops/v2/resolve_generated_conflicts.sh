#!/usr/bin/env bash
# Resolve conflicts in CL-DATA generated artifacts by REGENERATION, never by hand.
#
# Ten artifacts under data/v2 + apps/web-v2 are derived from the canonical records:
#   apps/web-v2/{catalog.v2.json,browse-index.v2.json,bundle-digests.mjs}
#   data/v2/indexes/research/{index-status,manifest,place-index,topic-index}.json
#   data/v2/tests/fixtures/task-x/{browse-query,date-query}.json
# Every merge of a data ticket collides on all of them. Picking a side is wrong:
# the only correct resolution is "take anything, then rebuild from the records".
#
# Usage: bash ops/v2/resolve_generated_conflicts.sh <repo-root>
# Requires: CHASELIGHTS_W1_SPEC_ROOT pointing at the pinned W1 specs/v2 checkout.
set -uo pipefail
ROOT="${1:-.}"
cd "$ROOT" || exit 2
PY="${PYTHON:-python}"

CONFLICTED=$(git status --porcelain | awk '$1=="UU"||$1=="AA"{print $2}')
BASE=$(printf '%s\n' "$CONFLICTED" | grep -E '^(apps/web-v2/(catalog\.v2\.json|browse-index\.v2\.json|bundle-digests\.mjs)|data/v2/indexes/research/.*\.json|data/v2/tests/fixtures/task-x/.*\.json)$')

if [ -z "$BASE" ]; then
  echo "no generated-artifact conflicts; nothing to do"
else
  echo "== taking one side of $(printf '%s\n' "$BASE" | wc -l) generated artifacts"
  # shellcheck disable=SC2086
  git checkout --theirs -- $BASE
  # shellcheck disable=SC2086
  git add $BASE
fi

# Anything left conflicted is NOT a generated artifact — a human must look.
LEFT=$(git status --porcelain | awk '$1=="UU"||$1=="AA"{print $2}')
if [ -n "$LEFT" ]; then
  echo "STOP: non-generated conflicts need a human:" >&2
  echo "$LEFT" >&2
  exit 3
fi

echo "== repin"
"$PY" data/v2/tools/repin_canonical.py . || exit 4
echo "== research index"
if ! "$PY" data/v2/tools/research_index.py build --w1-root "$CHASELIGHTS_W1_SPEC_ROOT"; then
  echo "== index rejected the fixtures; syncing their index_revision and retrying"
  NEW=$("$PY" - <<'EOF'
import json, pathlib
p = pathlib.Path('data/v2/indexes/research/index-status.json')
print(json.loads(p.read_text(encoding='utf-8'))['index_revision'])
EOF
)
  "$PY" - "$NEW" <<'EOF'
import json, pathlib, sys
new = sys.argv[1]
for name in ('browse-query.json', 'date-query.json'):
    p = pathlib.Path('data/v2/tests/fixtures/task-x') / name
    doc = json.loads(p.read_text(encoding='utf-8'))
    doc['index_revision'] = new
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('updated', name, '->', new)
EOF
  "$PY" data/v2/tools/research_index.py build --w1-root "$CHASELIGHTS_W1_SPEC_ROOT" || exit 5
fi

echo "== web catalog + digests"
"$PY" data/v2/migration/build_web_catalog.py || exit 6
echo "== locales"
"$PY" scripts/i18n_extract.py || exit 7
echo "== integration pins"
"$PY" ops/v2/sync_integration_sources.py --accept-decrease || exit 8

echo "== idempotence check"
git add -A >/dev/null 2>&1
H1=$(git write-tree)
"$PY" data/v2/tools/research_index.py build --w1-root "$CHASELIGHTS_W1_SPEC_ROOT" >/dev/null 2>&1
"$PY" data/v2/migration/build_web_catalog.py >/dev/null 2>&1
git add -A >/dev/null 2>&1
H2=$(git write-tree)
if [ "$H1" = "$H2" ]; then
  echo "IDEMPOTENT: $H1"
else
  echo "NOT IDEMPOTENT: $H1 -> $H2 (investigate before committing)" >&2
  exit 9
fi

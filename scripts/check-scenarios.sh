#!/usr/bin/env bash
# Every scenario in a spec marked "Status: done" must be referenced by a test, unless its
# heading is tagged "(manual)" or "(retired by NNN)" (spec 048). A retired spec's status isn't "done", so it's skipped.
# Run from the repo root: scripts/check-scenarios.sh
set -euo pipefail
cd "$(dirname "$0")/.."
missing=0; checked=0
for spec in specs/*/spec.md; do
  grep -q '^\*\*Repo:\*\*.*\*\*Status:\*\* done' "$spec" || continue
  while read -r id; do
    checked=$((checked + 1))
    if ! grep -rqE "\"$id[\": ]" backend/tests web/src mobile/test mobile/screens 2>/dev/null; then
      echo "✗ $id ($spec) has no test"; missing=1
    fi
  done < <(grep -E '^### SC-[0-9]{3}-[0-9]{2} ' "$spec" | grep -v '(manual)' | grep -v '(retired' | awk '{print $2}')
done
[ "$missing" -eq 0 ] && echo "✓ all $checked automated scenarios in done specs have tests"
exit $missing

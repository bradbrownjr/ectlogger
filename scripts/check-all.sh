#!/usr/bin/env bash
# ========== EVERY AUTOMATED CHECK, IN ONE COMMAND ==========
#
#   scripts/check-all.sh            backend tests, frontend typecheck/lint/tests, docs
#   scripts/check-all.sh --quick    the same without the backend suite
#
# Stops at the first failure and says which check failed. Run it before
# every commit that goes to beta or production; scripts/deploy-prod.sh runs
# it on the merged code unless told --skip-checks.
#
# Not covered here, and still needed when it applies: the real-data smoke
# test for a change that assumes something about existing rows (see
# "Real-Data Smoke Testing" in .github/copilot-instructions.md).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
QUICK=0
[[ "${1:-}" == "--quick" ]] && QUICK=1

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nFAILED: %s\n' "$1" >&2; exit 1; }

if (( ! QUICK )); then
  step "Backend tests"
  (cd "$ROOT/backend" && venv/bin/python -m pytest -q -p no:warnings) || fail "backend tests"
fi

step "Frontend typecheck"
(cd "$ROOT/frontend" && npx tsc --noEmit) || fail "frontend typecheck"

step "Frontend lint"
(cd "$ROOT/frontend" && npx eslint src --quiet) || fail "frontend lint"

step "Frontend tests"
(cd "$ROOT/frontend" && npx vitest run) || fail "frontend tests"

step "Docs"
(cd "$ROOT" && python3 scripts/check-docs.py) || fail "docs checker"

printf '\nAll checks passed%s.\n' "$( (( QUICK )) && echo ' (backend suite skipped)')"

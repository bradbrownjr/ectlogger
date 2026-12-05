#!/usr/bin/env bash
# ========== DEPLOY A BRANCH TO BETA ==========
#
#   scripts/deploy-beta.sh                       deploy main
#   scripts/deploy-beta.sh feature/log-corrections
#
# Beta is this same host (never ssh to it). The script works on beta's own
# checkout, not the one it is run from:
#   1. checks out and pulls the branch
#   2. if the update adds migrations: backs up the database, then runs only
#      those migrations, oldest first
#   3. restarts the backend if backend files or migrations changed
#   4. rebuilds the frontend if frontend files changed, and checks that
#      version.json names the commit that was deployed
# The branch must be pushed first: beta pulls from GitHub.
set -euo pipefail

BETA=/home/bradb/ectlogger
BRANCH=${1:-main}

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nFAILED: %s\n' "$1" >&2; exit 1; }

cd "$BETA"
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || fail "beta's checkout has uncommitted changes; look before deploying"

OLD=$(git rev-parse HEAD)
step "Checking out $BRANCH"
git fetch -q origin
git checkout -q "$BRANCH"
git pull -q --ff-only origin "$BRANCH" || fail "could not fast-forward $BRANCH"
NEW=$(git rev-parse HEAD)
SHORT=$(git rev-parse --short=8 HEAD)
echo "$(git log --oneline -1)"

if [[ "$OLD" == "$NEW" ]]; then
  echo "Already at $SHORT; rebuilding nothing."
  exit 0
fi

CHANGED=$(git diff --name-only "$OLD" "$NEW")
MIGRATIONS=$(git diff --name-only --diff-filter=A "$OLD" "$NEW" -- 'backend/migrations/[0-9]*.py' | sort)

# ---- Migrations (database backed up first) ----
if [[ -n "$MIGRATIONS" ]]; then
  BACKUP="backend/ectlogger.db.bak-$(date +%Y%m%d-%H%M%S)"
  step "Backing up the database to $BACKUP"
  cp backend/ectlogger.db "$BACKUP"
  for m in $MIGRATIONS; do
    step "Migration $(basename "$m")"
    (cd backend && venv/bin/python "migrations/$(basename "$m")") || fail "migration $m (backup: $BETA/$BACKUP)"
  done
fi

# ---- Backend ----
if [[ -n "$MIGRATIONS" ]] || grep -q '^backend/' <<<"$CHANGED"; then
  step "Restarting the backend"
  sudo -n systemctl restart ectlogger
  sleep 3
  [[ "$(sudo -n systemctl is-active ectlogger)" == "active" ]] || fail "backend did not come back up: sudo -n systemctl status ectlogger"
  echo "active"
fi

# ---- Frontend ----
if grep -q '^frontend/' <<<"$CHANGED"; then
  step "Building the frontend"
  (cd frontend && npm run build 2>&1 | tail -2)
  [[ -f frontend/dist/index.html ]] || fail "build left no dist/index.html"
  grep -q "\"$SHORT\"" frontend/dist/version.json || fail "version.json does not name $SHORT: $(cat frontend/dist/version.json)"
fi

printf '\nBeta is on %s (%s).\n' "$BRANCH" "$SHORT"

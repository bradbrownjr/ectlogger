#!/usr/bin/env bash
# ========== DEPLOY A BRANCH TO BETA ==========
#
#   scripts/deploy-beta.sh                       deploy main
#   scripts/deploy-beta.sh feature/log-corrections
#
# Beta is this same host (never ssh to it). The script works on beta's own
# checkout, not the one it is run from:
#   1. checks out and pulls the branch
#   2. if the update adds numbered migrations: backs up the database, then
#      runs only those, oldest first (they stop at 111; Alembic follows)
#   3. if backend files changed: installs the package versions in requirements-tested.txt,
#      then asks scripts/upgrade_db.py whether the database is behind the
#      code's Alembic revisions; if so, backs up (once) and upgrades
#   4. installs any frontend package the lockfile adds, then restarts the
#      backend if backend files or migrations changed
#   5. rebuilds the frontend if frontend files changed, and checks that
#      version.json names the commit that was deployed and the page answers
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

BACKUP=""
backup_db() {
  [[ -n "$BACKUP" ]] && return 0
  BACKUP="backend/ectlogger.db.bak-$(date +%Y%m%d-%H%M%S)"
  step "Backing up the database to $BACKUP"
  cp backend/ectlogger.db "$BACKUP"
}

# ---- Numbered migrations (database backed up first) ----
if [[ -n "$MIGRATIONS" ]]; then
  backup_db
  for m in $MIGRATIONS; do
    step "Migration $(basename "$m")"
    (cd backend && venv/bin/python "migrations/$(basename "$m")") || fail "migration $m (backup: $BETA/$BACKUP)"
  done
fi

# ---- Python packages, then Alembic revisions ----
if grep -qE '^backend/requirements(-tested)?\.txt$' <<<"$CHANGED"; then
  step "Installing new Python packages"
  (cd backend && venv/bin/pip install -q -r requirements.txt -r requirements-tested.txt && venv/bin/pip check) || fail "installing the Python packages"
fi
if grep -q '^backend/' <<<"$CHANGED"; then
  step "Database schema"
  rc=0; (cd backend && venv/bin/python scripts/upgrade_db.py --check) || rc=$?
  if [[ $rc -eq 1 ]]; then
    backup_db
    (cd backend && venv/bin/python scripts/upgrade_db.py) || fail "upgrade_db.py (backup: $BETA/$BACKUP)"
  elif [[ $rc -ne 0 ]]; then
    fail "upgrade_db.py --check could not read the database (exit $rc)"
  fi
fi

# ---- Frontend packages ----
# Before the restart: the service also starts beta's page server, which can't
# load while npm is replacing its files.
if grep -qx 'frontend/package-lock.json' <<<"$CHANGED"; then
  step "Installing new frontend packages"
  (cd frontend && npm install --no-audit --no-fund) || fail "npm install"
  git diff --quiet -- frontend/package-lock.json || fail "npm install changed frontend/package-lock.json; the committed one is out of step with package.json"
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

# ---- The page answers ----
timeout 60 bash -c 'until curl -sf -o /dev/null http://localhost:3000/; do sleep 1; done' \
  || fail "nothing answers on port 3000: journalctl -u ectlogger, then sudo -n systemctl restart ectlogger"

printf '\nBeta is on %s (%s).\n' "$BRANCH" "$SHORT"

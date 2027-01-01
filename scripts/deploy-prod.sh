#!/usr/bin/env bash
# ========== DEPLOY TO PRODUCTION ==========
#
#   scripts/deploy-prod.sh                            deploy main as it is on GitHub
#   scripts/deploy-prod.sh feature/log-corrections    merge the branch into main first
#   ... --skip-checks                                 skip check-all.sh (already run on this code)
#   ... --skip-beta                                   leave beta alone (it is testing another branch,
#                                                     such as release/v2, whose database main can't read)
#
# Run it from the development checkout on the beta host, only after Brad has
# approved the change and its changelog wording (and has not said "hold prod").
#
#   1. Safety: stops if any net is active or in its lobby, or anyone other
#      than KC1JMH did something in the last 15 minutes. No override: wait.
#   2. Merges the branch into main (when given), installs any frontend
#      package this checkout is missing, runs check-all.sh, pushes.
#   3. Pulls on production. If the update adds numbered migrations: backs
#      up production's database, then runs only those, oldest first. If
#      backend files changed: installs the package versions in requirements-tested.txt,
#      then runs scripts/upgrade_db.py when it says the database is behind
#      the code's Alembic revisions (backing up first, once).
#   4. If frontend files changed: builds in this checkout (never beta's, so
#      step 6 still sees beta's update) with production's own VITE_API_URL
#      (read from production, never beta's .env), ships dist/, and checks
#      version.json and the bundle's API address.
#   5. Restarts the backend if backend files or migrations changed.
#   6. Brings beta's checkout to the same main with deploy-beta.sh.
#   7. Confirms production is up with check-prod-live.sh: service, API and
#      database, site, version.json, bundle, and no errors logged since the
#      deploy started.
set -euo pipefail

PROD=ectlogger@app.ectlogger.us
DEV=$(cd "$(dirname "$0")/.." && pwd)
BRANCH=""
SKIP_CHECKS=0
SKIP_BETA=0
for arg in "$@"; do
  case "$arg" in
    --skip-checks) SKIP_CHECKS=1 ;;
    --skip-beta) SKIP_BETA=1 ;;
    -*) echo "unknown option $arg" >&2; exit 2 ;;
    *) BRANCH=$arg ;;
  esac
done

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nFAILED: %s\n' "$1" >&2; exit 1; }
remote() { ssh -o BatchMode=yes "$PROD" "$@"; }

# Production's clock, for reading its log from the start of this deploy
STARTED=$(remote "date '+%Y-%m-%d %H:%M:%S'")

# ---- 1. Safety check ----
step "Safety check: live nets and active users on production"
# prod-db-ro prints its "(N rows)" line on stderr, so capture both.
NETS=$("$DEV/scripts/prod-db-ro" "SELECT id, name, status FROM nets WHERE UPPER(status) IN ('ACTIVE','LOBBY')" 2>&1)
USERS=$("$DEV/scripts/prod-db-ro" "SELECT callsign, last_active FROM users WHERE last_active > datetime('now', '-15 minutes') AND callsign != 'KC1JMH' ORDER BY last_active DESC" 2>&1)
echo "$NETS"; echo "$USERS"
if ! grep -qx '(0 rows)' <<<"$NETS" || ! grep -qx '(0 rows)' <<<"$USERS"; then
  fail "a net is live or someone is active on production. Wait, or deploy to beta only."
fi

# ---- 2. Merge, check, push ----
cd "$DEV"
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || fail "uncommitted changes in $DEV"
git fetch -q origin
git checkout -q main
git pull -q --ff-only origin main
if [[ -n "$BRANCH" && "$BRANCH" != "main" ]]; then
  step "Merging $BRANCH into main"
  git merge -q --no-ff "origin/$BRANCH" -m "Merge $BRANCH" || fail "merge conflict; resolve by hand"
fi
# The checks and the build both run here, so new packages are needed before either.
if ! (cd frontend && npm ls >/dev/null 2>&1); then
  step "Installing new frontend packages"
  (cd frontend && npm install --no-audit --no-fund) || fail "npm install; main is merged locally but NOT pushed (git reset --hard origin/main to undo)"
  git diff --quiet -- frontend/package-lock.json || fail "npm install changed frontend/package-lock.json; main is NOT pushed"
fi
if (( ! SKIP_CHECKS )); then
  step "Running every check on the merged code"
  "$DEV/scripts/check-all.sh" || fail "checks failed; main is merged locally but NOT pushed (git reset --hard origin/main to undo)"
fi
git push -q origin main
SHORT=$(git rev-parse --short=8 HEAD)
echo "main is $(git log --oneline -1)"

# ---- 3. Pull on production; migrations ----
OLD=$(remote "cd ~/ectlogger && git rev-parse HEAD")
step "Pulling on production"
remote "cd ~/ectlogger && git pull -q --ff-only origin main && git log --oneline -1"
CHANGED=$(git diff --name-only "$OLD" HEAD)
MIGRATIONS=$(git diff --name-only --diff-filter=A "$OLD" HEAD -- 'backend/migrations/[0-9]*.py' | sort)

BACKUP=""
backup_db() {
  [[ -n "$BACKUP" ]] && return 0
  BACKUP="backend/ectlogger.db.bak-$(date +%Y%m%d-%H%M%S)"
  step "Backing up production's database to ~/ectlogger/$BACKUP"
  remote "cd ~/ectlogger && cp backend/ectlogger.db $BACKUP"
}

if [[ -n "$MIGRATIONS" ]]; then
  backup_db
  for m in $MIGRATIONS; do
    step "Migration $(basename "$m")"
    remote "cd ~/ectlogger/backend && venv/bin/python migrations/$(basename "$m")" \
      || fail "migration $m on production (backup: ~/ectlogger/$BACKUP). The backend was NOT restarted."
  done
fi

if grep -qE '^backend/requirements(-tested)?\.txt$' <<<"$CHANGED"; then
  step "Installing new Python packages on production"
  remote "cd ~/ectlogger/backend && venv/bin/pip freeze > venv/packages-before.txt && venv/bin/pip install -q -r requirements.txt -r requirements-tested.txt && venv/bin/pip check" \
    || fail "installing the Python packages on production. The backend was NOT restarted. To go back: venv/bin/pip install --no-deps -r venv/packages-before.txt in ~/ectlogger/backend"
fi
if grep -q '^backend/' <<<"$CHANGED"; then
  step "Production's database schema"
  rc=0; remote "cd ~/ectlogger/backend && venv/bin/python scripts/upgrade_db.py --check" || rc=$?
  if [[ $rc -eq 1 ]]; then
    backup_db
    remote "cd ~/ectlogger/backend && venv/bin/python scripts/upgrade_db.py" \
      || fail "upgrade_db.py on production (backup: ~/ectlogger/$BACKUP). The backend was NOT restarted."
  elif [[ $rc -ne 0 ]]; then
    fail "upgrade_db.py --check on production could not read the database (exit $rc). The backend was NOT restarted."
  fi
fi

# ---- 4. Frontend: build on beta with production's API address, ship ----
if grep -q '^frontend/' <<<"$CHANGED"; then
  API_URL=$(remote "grep '^VITE_API_URL=' ~/ectlogger/frontend/.env | cut -d= -f2-")
  [[ "$API_URL" == https://app.ectlogger.us/* ]] || fail "unexpected VITE_API_URL on production: '$API_URL'"
  step "Building the production frontend (VITE_API_URL=$API_URL)"
  OUT="$DEV/frontend/dist-prod"
  rm -rf "$OUT"
  (cd "$DEV/frontend" && VITE_API_URL="$API_URL" npx vite build --outDir dist-prod 2>&1 | tail -2)
  [[ -f "$OUT/index.html" ]] || fail "build left no index.html"
  grep -q "\"$SHORT\"" "$OUT/version.json" || fail "built version.json does not name $SHORT"
  TARBALL=$(mktemp --suffix=.tar.gz)
  tar czf "$TARBALL" -C "$OUT" .
  step "Shipping the frontend"
  scp -q "$TARBALL" "$PROD:/tmp/prod-dist.tar.gz"
  remote "cd ~/ectlogger/frontend && rm -rf dist && mkdir dist && tar xzf /tmp/prod-dist.tar.gz -C dist && rm /tmp/prod-dist.tar.gz"
  rm -rf "$TARBALL" "$OUT"
fi

# ---- 5. Backend ----
if [[ -n "$MIGRATIONS" ]] || grep -q '^backend/' <<<"$CHANGED"; then
  step "Restarting production's backend"
  remote "sudo -n /usr/bin/systemctl restart ectlogger"
  sleep 4
  [[ "$(remote 'sudo -n /usr/bin/systemctl is-active ectlogger')" == "active" ]] \
    || fail "backend is not active: ssh $PROD 'sudo -n /usr/bin/systemctl status ectlogger'"
  echo "active"
fi

# ---- 6. Beta follows main ----
if (( SKIP_BETA )); then
  step "Leaving beta on its own branch (--skip-beta)"
else
  step "Bringing beta to the same main"
  "$DEV/scripts/deploy-beta.sh" main
fi

# ---- 7. Production is up ----
step "Confirming production is up"
"$DEV/scripts/check-prod-live.sh" "$SHORT" "$STARTED"

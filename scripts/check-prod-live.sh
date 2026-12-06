#!/usr/bin/env bash
# ========== IS PRODUCTION UP AND RUNNING THE RIGHT CODE? ==========
#
#   scripts/check-prod-live.sh                  check against production's git HEAD
#   scripts/check-prod-live.sh 19c18f4a         check that this commit is live
#   scripts/check-prod-live.sh 19c18f4a "2026-12-06 00:05:00"
#                                               ... and no errors logged since then
#
# scripts/deploy-prod.sh runs it at the end of every deploy; it can be run
# on its own at any time. Fails on the first problem and says which.
#
#   1. The service is active and production's checkout is at the commit.
#   2. The API answers: /api/health, and /api/nets/ returns JSON, so the
#      database is reachable too. Retries for 60 s while the backend starts.
#   3. The site: the home page is 200 and is the app, version.json names
#      the commit or an earlier one with no frontend change since (read the
#      body: a missing file is answered with the home page at 200), and the
#      bundle it loads is 200, calls production's API and never beta's.
#   4. The backend's log since the given time (default: 10 minutes ago)
#      has no traceback, ERROR line or 5xx response.
set -euo pipefail

PROD=ectlogger@app.ectlogger.us
SITE=https://app.ectlogger.us
API="$SITE/api"
DEV=$(cd "$(dirname "$0")/.." && pwd)

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nFAILED: %s\n' "$1" >&2; exit 1; }
remote() { ssh -o BatchMode=yes "$PROD" "$@"; }
# Status code of a GET, and its body in $BODY
get() { BODY=$(curl -s -m 20 -w '\n%{http_code}' "$1"); CODE=${BODY##*$'\n'}; BODY=${BODY%$'\n'*}; }

EXPECT=${1:-$(remote "cd ~/ectlogger && git rev-parse --short=8 HEAD")}
SINCE=${2:-$(remote "date -d '-10 min' '+%Y-%m-%d %H:%M:%S'")}

# ---- 1. Service and checkout ----
step "Service and checkout"
[[ "$(remote 'sudo -n /usr/bin/systemctl is-active ectlogger')" == "active" ]] || fail "ectlogger service is not active"
HEAD=$(remote "cd ~/ectlogger && git rev-parse --short=8 HEAD")
[[ "$HEAD" == "${EXPECT:0:8}" ]] || fail "production's checkout is at $HEAD, expected $EXPECT"
echo "service active, checkout at $HEAD"

# ---- 2. API ----
step "API"
for _ in $(seq 1 12); do
  get "$API/health"
  [[ "$CODE" == 200 && "$BODY" == *healthy* ]] && break
  sleep 5
done
[[ "$CODE" == 200 && "$BODY" == *healthy* ]] || fail "$API/health answered $CODE: ${BODY:0:200}"
echo "/api/health 200"
get "$API/nets/"
[[ "$CODE" == 200 && "$BODY" == \[* ]] || fail "$API/nets/ answered $CODE: ${BODY:0:200}"
echo "/api/nets/ 200 (database reachable)"

# ---- 3. Site ----
step "Site"
get "$SITE/"
[[ "$CODE" == 200 && "$BODY" == *'id="root"'* ]] || fail "$SITE/ answered $CODE or is not the app"
BUNDLE=$(grep -o 'assets/index-[^"]*\.js' <<<"$BODY" | head -1)
[[ -n "$BUNDLE" ]] || fail "the home page names no assets/index-*.js bundle"
echo "home page 200"
get "$SITE/version.json"
# The frontend is rebuilt only when frontend files change, so the build it
# names can be older than the checkout. That is right when the build is an
# ancestor of the commit and no frontend file changed since it.
BUILD=$(sed -n 's/.*"buildId":"\([0-9a-f]\{7,40\}\)".*/\1/p' <<<"$BODY")
[[ "$CODE" == 200 && -n "$BUILD" ]] || fail "version.json is '${BODY:0:200}', not a build id"
git -C "$DEV" cat-file -e "$BUILD^{commit}" 2>/dev/null || git -C "$DEV" fetch -q origin
git -C "$DEV" merge-base --is-ancestor "$BUILD" "$EXPECT" 2>/dev/null \
  || fail "version.json names $BUILD, which is not part of $EXPECT"
git -C "$DEV" diff --quiet "$BUILD" "$EXPECT" -- frontend/ \
  || fail "version.json names $BUILD, but frontend files changed between it and ${EXPECT:0:8}: the frontend was not rebuilt"
echo "version.json $BODY (no frontend change since)"
get "$SITE/$BUNDLE"
[[ "$CODE" == 200 ]] || fail "$BUNDLE answered $CODE"
[[ "$BODY" == *"$API"* ]] || fail "$BUNDLE does not call $API"
[[ "$BODY" != *ectbeta* ]] || fail "$BUNDLE mentions ectbeta: built with beta's API address"
echo "$BUNDLE 200, calls $API"

# ---- 4. Backend log ----
step "Backend log since $SINCE"
ERRORS=$(remote "journalctl -q -u ectlogger --since '$SINCE' --no-pager" | grep -E 'Traceback|\[ERROR\]|" 5[0-9][0-9] ' || true)
[[ -z "$ERRORS" ]] || fail "errors in the backend log since $SINCE:
$(head -20 <<<"$ERRORS")"
echo "no errors"

printf '\nProduction is up and running %s.\n' "$HEAD"

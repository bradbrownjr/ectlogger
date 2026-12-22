#!/usr/bin/env bash
# Renders every ad in this folder to PNG: <ad>/<ad>-letter.png (1275x1650,
# Slack and Instagram) and <ad>/<ad>-4x5.png (1080x1350, Facebook).
# Needs a Chromium headless shell. Playwright's is used if CHROME is not set:
#   npx playwright install chromium-headless-shell
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CHROME="${CHROME:-$(ls -d "$HOME"/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell 2>/dev/null | sort -V | tail -1)}"
[ -x "$CHROME" ] || { echo "No Chromium headless shell found; set CHROME." >&2; exit 1; }

shot() { # html, width, height, png
  "$CHROME" --no-sandbox --allow-file-access-from-files --hide-scrollbars \
    --window-size="$2,$3" --screenshot="$4" "file://$1" 2>/dev/null
  echo "wrote $4"
}

for dir in "$HERE"/*/; do
  dir="${dir%/}"
  ad="$(basename "$dir")"
  [ -f "$dir/letter.html" ] && shot "$dir/letter.html" 1275 1650 "$dir/$ad-letter.png"
  [ -f "$dir/4x5.html" ] && shot "$dir/4x5.html" 1080 1350 "$dir/$ad-4x5.png"
done

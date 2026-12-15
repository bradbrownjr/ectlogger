#!/usr/bin/env bash
# Build this checkout's documentation site into frontend/dist, so a test instance
# (ectteams.lynwood.us) serves its own branch's pages at /docs/ beside the app.
# Run after `npm run build` (which empties dist/), and build the frontend with
# VITE_DOCS_ORIGIN set to the instance's own address so Help links come here
# (frontend/src/utils/docsLinks.ts). Production never runs this: its docs are
# GitHub Pages, built from main.
#
# Needs jekyll and the plugins _config.yml names (see DEVELOPMENT.md "Docs for a
# test instance").
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dist="$root/frontend/dist"
[ -f "$dist/index.html" ] || { echo "No frontend build in $dist: run npm run build first." >&2; exit 1; }
site="$(mktemp -d)"
trap 'rm -rf "$site"' EXIT
(cd "$root" && jekyll build --quiet -d "$site")
rm -rf "$dist/docs" "$dist/assets/css" "$dist/assets/js"
cp -r "$site/docs" "$dist/docs"
# The site's stylesheets and scripts sit in assets/css and assets/js, beside
# (never on top of) the app bundle's own files in assets/.
cp -r "$site/assets/css" "$site/assets/js" "$dist/assets/"
cp "$site/search.json" "$dist/search.json"
echo "Docs built into $dist/docs"

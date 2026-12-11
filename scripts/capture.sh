#!/usr/bin/env bash
set -euo pipefail
url=${1:?URL required}
png=${2:?PNG path required}
chrome=${CHROME_BIN:-google-chrome}
mkdir -p "$(dirname "$png")"
profile=$(mktemp -d)
trap 'rm -rf "$profile"' EXIT
opts=(--headless --no-sandbox --disable-gpu --hide-scrollbars --window-size=1440,960
  --virtual-time-budget=10000 "--user-data-dir=$profile")
"$chrome" "${opts[@]}" --dump-dom "$url" >"$profile/page.html"
grep -q '>Connected<' "$profile/page.html"
grep -q 'PostgreSQL stores these sample records' "$profile/page.html"
"$chrome" "${opts[@]}" "--screenshot=$png" "$url"
test -s "$png"

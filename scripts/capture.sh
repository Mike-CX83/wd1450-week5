#!/usr/bin/env bash
set -euo pipefail
url=${1:?URL required}
png=${2:?PNG path required}
chrome=${CHROME_BIN:-google-chrome}
profile=$(mktemp -d)
browser_pid=
cleanup() {
  if [[ -n "$browser_pid" ]]; then kill "$browser_pid" 2>/dev/null || true; wait "$browser_pid" 2>/dev/null || true; fi
  rm -rf "$profile"
}
trap cleanup EXIT
mkdir -p "$(dirname "$png")"
"$chrome" --headless --no-sandbox --disable-gpu --hide-scrollbars --window-size=1440,960 \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=0 "--user-data-dir=$profile" \
  about:blank >"$profile/chrome.log" 2>&1 &
browser_pid=$!
for attempt in {1..100}; do
  [[ -s "$profile/DevToolsActivePort" ]] && break
  if ! kill -0 "$browser_pid" 2>/dev/null; then cat "$profile/chrome.log" >&2; exit 1; fi
  sleep 0.1
done
port=$(head -n 1 "$profile/DevToolsActivePort")
node "$(dirname "$0")/capture.mjs" "$port" "$url" "$profile/verified.png"
mv "$profile/verified.png" "$png"

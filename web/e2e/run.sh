#!/usr/bin/env bash
# Browser end-to-end tests: build a tiny corpus and its results through the real CLI in a
# temporary directory, build the web app, then run Playwright against the static build and
# the live backend. Nothing in the repository is written except web/dist.
set -euo pipefail
cd "$(dirname "$0")/.."
root="${OPENRF_E2E_ROOT:-$(mktemp -d)}"
log="$root/chain.log"
openrf() {
  uv run --directory .. openrf --data "$root/data" "$@" >>"$log" 2>&1 \
    || { echo "openrf $* failed; log follows" >&2; cat "$log" >&2; exit 1; }
}
mkdir -p "$root"
openrf corpus --n 40 --samples 16384 --seed 7
openrf pipeline
openrf experiments --fast --out "$root/experiments"
npm run build >/dev/null
OPENRF_E2E_ROOT="$root" npx playwright test "$@"

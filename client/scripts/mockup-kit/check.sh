#!/usr/bin/env bash
# Fails when the committed mockup kit in skills/vueda-mockups/ differs from a
# fresh build. `just check-mockup-kit` and the CircleCI client-mockup-kit job
# both run this script.
set -euo pipefail

client="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
root="$(dirname "$client")"
kit="$root/skills/vueda-mockups"
fresh="$(mktemp -d)"
trap 'rm -rf "$fresh"' EXIT

cd "$client"
node scripts/mockup-kit/build.mjs "$fresh/kit" > "$fresh/build.log" 2>&1 || {
    cat "$fresh/build.log"
    exit 1
}

status=0
for path in assets snapshots scripts/parts.json page.html gallery.html; do
    diff -rq "$fresh/kit/$path" "$kit/$path" || status=1
done
if [ "$status" -ne 0 ]; then
    echo "The mockup kit is out of date. Run: just build-mockup-kit"
fi
exit "$status"

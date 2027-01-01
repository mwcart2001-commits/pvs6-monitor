#!/bin/bash
#
# pvs6-monitor updater
# --------------------
# Usage: bash update.sh        (as your normal user, not with sudo)
#
# Pulls the latest code and runs only the steps it needs: rebuild the dashboard,
# restart a service, or run the full installer. It compares against the last
# version that was fully applied, so a failed update is retried next time.

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT=/var/www/pvs6

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

# wait_for_reading <start time>   (a reading newer than that, seen through the web server)
wait_for_reading() {
    local ts
    for _ in $(seq 36); do
        ts=$(curl -fsS http://localhost/api/health 2>/dev/null \
            | sed -nE 's/.*"last_reading_timestamp":([0-9]+).*/\1/p') || true
        [ "${ts:-0}" -le "$1" ] || return 0
        sleep 5
    done
    return 1
}

[ "$(id -u)" -ne 0 ] || fail "run this as your normal user, without sudo"
cd "$DIR"
record="$(git rev-parse --git-path pvs6-applied)"    # written here and by install.sh

step "Getting the latest code"
self=$(git rev-parse HEAD:update.sh 2>/dev/null || true)
git pull --ff-only || fail "could not get the latest code, see the message above"
# Continue with the new version of this script if it changed
[ "$self" = "$(git rev-parse HEAD:update.sh)" ] || exec bash "$DIR/update.sh"

head=$(git rev-parse HEAD)
applied=$(cat "$record" 2>/dev/null || true)

if [ -z "$applied" ] || ! git cat-file -e "$applied^{commit}" 2>/dev/null; then
    step "No record of the last update, so running the full installer once"
    exec bash "$DIR/install.sh"
fi
if [ "$applied" = "$head" ]; then
    printf '\nAlready up to date.\n'
    exit 0
fi

# === WHAT CHANGED =============================================================
full="" web=0 api=0 collector=0
changed=$(git diff --name-only --no-renames "$applied" "$head")
while IFS= read -r file; do
    case "$file" in
        "") ;;
        install.sh | deploy/* | backend_api/requirements.txt) full="$file" ;;
        solar-dashboard/package.json | solar-dashboard/package-lock.json) full="$file" ;;
        # Not part of the running app, or read fresh each time it is used
        *.md | docs/* | .github/* | .gitignore | backend_api/tests/* | scripts/*) ;;
        update.sh | config.example.toml | export_csv.py) ;;
        solar-dashboard/*) web=1 ;;
        backend_api/*) api=1 ;;
        pvs6.py) collector=1 ;;
        site_config.py) api=1 collector=1 ;;
        *) full="$file" ;;    # unknown: play it safe
    esac
done <<< "$changed"

if [ -n "$full" ]; then
    step "$full changed, so running the full installer"
    exec bash "$DIR/install.sh"
fi

# === APPLY ====================================================================
if [ "$web" -eq 1 ]; then
    step "Building the dashboard"
    (
        cd "$DIR/solar-dashboard"
        [ -d node_modules ] || npm ci
        npm run build
    )
    sudo cp -r "$DIR/solar-dashboard/dist/." "$WEB_ROOT/"
fi

services=()
[ "$collector" -eq 0 ] || services+=(pvs6-collector)
[ "$api" -eq 0 ] || services+=(pvs6-api)
if [ "${#services[@]}" -gt 0 ]; then
    step "Restarting ${services[*]}"
    started=$(date +%s)
    sudo systemctl restart "${services[@]}"
    echo "Waiting for a new reading (up to 3 minutes)"
    wait_for_reading "$started" \
        || fail "no new readings. See: journalctl -u pvs6-collector -u pvs6-api -n 50"
fi

echo "$head" > "$record"
printf '\nDone.'
[ "$web" -eq 0 ] || printf ' Press Ctrl+F5 on the dashboard to see the new version.'
[ "$web" -eq 1 ] || [ "${#services[@]}" -gt 0 ] || printf ' Nothing needed rebuilding or restarting.'
printf '\n'

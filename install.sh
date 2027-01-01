#!/bin/bash
#
# pvs6-monitor installer for Raspberry Pi OS / Debian
# ---------------------------------------------------
# Usage: bash install.sh        (as your normal user, not with sudo)
#
# Installs packages, creates config.toml, builds the dashboard, and sets up the
# collector, API, nightly backup and web server. Optionally emails you when a
# backup fails and uploads backups to OneDrive. Safe to run again: config.toml and
# the database are never overwritten, and any system file it replaces is first
# copied to <file>.bak-<timestamp>. For updates, use update.sh instead.

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_USER="$(id -un)"
WEB_ROOT=/var/www/pvs6
ALERT_FILE="$HOME/.config/pvs6/alert.env"
ONEDRIVE_REMOTE=onedrive:pvs6-monitor-backups    # same as in deploy/pvs6-onedrive.service
STAMP=$(date +"%Y%m%d-%H%M%S")

step() { printf '\n==> %s\n' "$1"; }
fail() { printf '\nERROR: %s\n' "$1" >&2; exit 1; }

# install_file <source> <destination>   (as root, keeping a copy of a different old file)
install_file() {
    if sudo test -e "$2"; then
        sudo cmp -s "$1" "$2" && return 0
        sudo cp -a "$2" "$2.bak-$STAMP"
        echo "Kept your old $2 as $2.bak-$STAMP"
    fi
    sudo install -m 644 "$1" "$2"
}

# ask <question>   (yes only on y/yes; anything else, or no input, is no)
ask() {
    local answer=""
    read -rp "$1 [y/N]: " answer || true
    [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]
}

# Ask for mail settings and save them only if a test email goes out.
setup_email() {
    local address="" password="" url="" new
    echo "For Gmail you need an app password: https://myaccount.google.com/apppasswords"
    read -rp "Email address: " address || true
    read -rsp "App password (not shown as you type): " password || true
    echo
    read -rp "Mail server [smtps://smtp.gmail.com:465]: " url || true
    url="${url:-smtps://smtp.gmail.com:465}"
    # Google shows app passwords in groups of four; the spaces are not part of them
    [[ "$url" != *gmail.com* ]] || password="${password// /}"
    if [ -z "$address" ] || [ -z "$password" ]; then
        echo "Address or password missing."
        return 1
    fi

    mkdir -p "$(dirname "$ALERT_FILE")"
    new=$(mktemp "$ALERT_FILE.XXXXXX")    # mktemp files are readable only by you
    printf 'SMTP_URL=%q\nSMTP_USER=%q\nSMTP_PASS=%q\nALERT_TO=%q\n' \
        "$url" "$address" "$password" "$address" > "$new"
    if ALERT_CONFIG="$new" ALERT_ATTEMPTS=1 "$DIR/scripts/backup/alert_on_failure.sh" --test; then
        mv "$new" "$ALERT_FILE"
    else
        rm -f "$new"
        return 1
    fi
}

# Sign rclone in to OneDrive if needed, then check that it can create the backup folder.
setup_onedrive() {
    sudo apt-get install -y rclone || return 1
    if ! rclone listremotes | grep -qx 'onedrive:'; then
        cat <<EOF

Signing in needs a web browser. On your computer, open a second terminal, run
this, and leave it open until you are finished:

    ssh -L 53682:localhost:53682 $RUN_USER@$(hostname).local

rclone will now ask some questions. Answer:
  - n for a new remote, and name it exactly: onedrive
  - Storage type: onedrive (Microsoft OneDrive)
  - Client id, client secret, region, advanced config: press Enter
  - Use web browser to authenticate: y, then open the link it prints on your computer
  - Then pick your personal OneDrive, confirm with y, and choose q to quit

EOF
        rclone config || return 1
    fi
    rclone mkdir "$ONEDRIVE_REMOTE"
}

# === CHECKS ===================================================================
[ "$(id -u)" -ne 0 ] || fail "run this as your normal user, without sudo"
command -v apt-get >/dev/null || fail "this installer needs Raspberry Pi OS or Debian"
[[ "$DIR" =~ ^[A-Za-z0-9/._-]+$ ]] || fail "move the app to a folder without spaces or symbols: $DIR"
if ! systemctl is-active --quiet pvs6-api && ss -ltnH 'sport = :8000' | grep -q .; then
    fail "another program is using port 8000. If that is an older copy of this app's API, stop and disable it first."
fi

step "Installing system packages"
sudo apt-get update
packages=(git curl python3-venv sqlite3 caddy)
# Node.js from NodeSource includes npm and conflicts with the separate npm package
command -v npm >/dev/null || packages+=(nodejs npm)
sudo apt-get install -y "${packages[@]}"

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || fail "Python 3.11 or newer is needed. Use the current Raspberry Pi OS."
node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)' \
    || fail "Node.js 20.19+ or 22.12+ is needed, found $(node -v). Use the current Raspberry Pi OS."

step "Installing Python packages"
[ -x "$DIR/venv/bin/python" ] || python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install -q -r "$DIR/backend_api/requirements.txt"

# === CONFIG ===================================================================
step "Setting up config.toml"
if [ -e "$DIR/config.toml" ]; then
    echo "Using your existing config.toml"
else
    read -rp "PVS6 IP address [172.27.153.1]: " host
    host="${host:-172.27.153.1}"
    rc=0
    "$DIR/venv/bin/python" "$DIR/scripts/make_config.py" --host "$host" || rc=$?
    if [ "$rc" -eq 3 ]; then
        read -rp "PVS6 serial number: " serial
        rc=0
        "$DIR/venv/bin/python" "$DIR/scripts/make_config.py" --host "$host" --serial "$serial" || rc=$?
    fi
    [ "$rc" -eq 0 ] || fail "could not read the PVS6 at $host. Check the address and serial, then run this again."
fi
"$DIR/venv/bin/python" "$DIR/pvs6.py" --help >/dev/null \
    || fail "config.toml has a mistake, see the message above"

# === OPTIONAL =================================================================
units=(pvs6-collector.service pvs6-api.service pvs6-backup.service pvs6-backup.timer)
timers=(pvs6-backup.timer)
skipped=()

step "Optional: email when a backup fails"
if [ -e "$ALERT_FILE" ]; then
    echo "Already set up in $ALERT_FILE"
elif ask "Set up failure emails?"; then
    setup_email || skipped+=("Failure emails: the test email did not go out.")
fi

step "Optional: upload backups to OneDrive"
onedrive=0
if [ -e /etc/systemd/system/pvs6-onedrive.timer ]; then
    echo "Already set up"
    onedrive=1
elif ask "Upload a copy of each backup to your OneDrive?"; then
    if setup_onedrive; then
        onedrive=1
    else
        skipped+=("OneDrive: could not sign in or create the backup folder.")
    fi
fi
if [ "$onedrive" -eq 1 ]; then
    units+=(pvs6-onedrive.service pvs6-onedrive.timer)
    timers+=(pvs6-onedrive.timer)
fi

# === DASHBOARD ================================================================
step "Building the dashboard (this can take several minutes)"
(cd "$DIR/solar-dashboard" && npm ci && npm run build)
sudo mkdir -p "$WEB_ROOT"
sudo cp -r "$DIR/solar-dashboard/dist/." "$WEB_ROOT/"

# === SERVICES =================================================================
step "Setting up services"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$DIR/logs"
for unit in "${units[@]}"; do
    sed -e "s|@DIR@|$DIR|g" -e "s|@USER@|$RUN_USER|g" "$DIR/deploy/$unit" > "$tmp/$unit"
    install_file "$tmp/$unit" "/etc/systemd/system/$unit"
done
install_file "$DIR/deploy/Caddyfile" /etc/caddy/Caddyfile

sudo systemctl daemon-reload
sudo systemctl enable pvs6-collector pvs6-api caddy "${timers[@]}"
sudo systemctl restart pvs6-collector pvs6-api caddy "${timers[@]}"

for note in ${skipped[@]+"${skipped[@]}"}; do
    printf '\nNOT SET UP - %s Run this installer again to retry.\n' "$note"
done

# === CHECK ====================================================================
step "Waiting for the first reading (up to 3 minutes)"
for _ in $(seq 36); do
    if curl -fsS http://localhost/api/health 2>/dev/null | grep -q '"collector":"ok"'; then
        # Lets update.sh see what has changed since this version
        git -C "$DIR" rev-parse HEAD > "$DIR/.git/pvs6-applied" 2>/dev/null || true
        echo
        echo "Done. Open http://$(hostname).local/ or http://$(hostname -I | awk '{print $1}')/"
        echo "To put panels in their real positions, edit $DIR/config.toml"
        exit 0
    fi
    sleep 5
done
fail "installed, but no readings yet. See: journalctl -u pvs6-collector -n 50"

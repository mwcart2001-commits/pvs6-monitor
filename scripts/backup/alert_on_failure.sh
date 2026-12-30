#!/bin/bash
#
# pvs6-monitor Failure Alert
# --------------------------
# Runs a command and sends an email if it fails. The command's output and exit
# code are passed through unchanged, so it can wrap a cron or systemd job.
#
# Usage: alert_on_failure.sh "<job name>" <command> [args...]
#        alert_on_failure.sh --test          (send a test email)
#
# Settings are read from ALERT_CONFIG (default ~/.config/pvs6/alert.env):
#   SMTP_URL='smtps://smtp.gmail.com:465'
#   SMTP_USER='you@example.com'
#   SMTP_PASS='app password'
#   ALERT_TO='you@example.com'
# Keep that file out of git and readable only by you (chmod 600).

set -uo pipefail

ALERT_CONFIG="${ALERT_CONFIG:-${HOME:-/home/pi}/.config/pvs6/alert.env}"
ALERT_ATTEMPTS="${ALERT_ATTEMPTS:-3}"
ALERT_RETRY_DELAY="${ALERT_RETRY_DELAY:-60}"   # seconds; the network may be what failed
LOG_LINES=30

TMP_DIR=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP_DIR"' EXIT

problem() {
    echo "ALERT: $1" >&2
    logger -t pvs6-backup "ALERT: $1" 2>/dev/null || true
}

# Quote a value for a curl config file.
curl_quote() {
    local v="${1//\\/\\\\}"
    printf '"%s"' "${v//\"/\\\"}"
}

# send_email <subject>   (body on stdin)
send_email() {
    local SMTP_URL="" SMTP_USER="" SMTP_PASS="" ALERT_TO="" attempt
    if [ ! -r "$ALERT_CONFIG" ]; then
        problem "cannot send email, no settings file at $ALERT_CONFIG"
        return 1
    fi
    # shellcheck source=/dev/null
    . "$ALERT_CONFIG"
    if [ -z "$SMTP_URL" ] || [ -z "$SMTP_USER" ] || [ -z "$SMTP_PASS" ] || [ -z "$ALERT_TO" ]; then
        problem "cannot send email, $ALERT_CONFIG is incomplete"
        return 1
    fi

    {
        printf 'From: %s\nTo: %s\nSubject: %s\nDate: %s\n' \
            "$SMTP_USER" "$ALERT_TO" "$1" "$(LC_ALL=C date -R)"
        printf 'MIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n\n'
        cat
    } | sed 's/\r*$/\r/' > "$TMP_DIR/mail"

    for ((attempt = 1; attempt <= ALERT_ATTEMPTS; attempt++)); do
        # Credentials go through stdin so they never show up in the process list.
        if printf 'user = %s\n' "$(curl_quote "$SMTP_USER:$SMTP_PASS")" |
            curl --config - --silent --show-error --max-time 60 --ssl-reqd \
                --url "$SMTP_URL" --mail-from "$SMTP_USER" --mail-rcpt "$ALERT_TO" \
                --upload-file "$TMP_DIR/mail"; then
            return 0
        fi
        [ "$attempt" -eq "$ALERT_ATTEMPTS" ] || sleep "$ALERT_RETRY_DELAY"
    done
    problem "email could not be sent after $ALERT_ATTEMPTS attempts"
    return 1
}

if [ "${1:-}" = "--test" ]; then
    echo "Test alert from $(hostname). Backup failure emails are working." |
        send_email "PVS6 test alert" || exit 1
    echo "Test email sent"
    exit 0
fi

if [ "$#" -lt 2 ]; then
    echo "Usage: $(basename "$0") \"<job name>\" <command> [args...] | --test" >&2
    exit 2
fi

job="$1"
shift

"$@" 2>&1 | tee "$TMP_DIR/output"
status=${PIPESTATUS[0]}

if [ "$status" -ne 0 ]; then
    {
        echo "$job failed on $(hostname) at $(date +"%Y-%m-%d %H:%M:%S") (exit code $status)."
        echo
        echo "Last $LOG_LINES lines of output:"
        echo
        tail -n "$LOG_LINES" "$TMP_DIR/output"
    } | send_email "PVS6 ALERT: $job failed"
fi

exit "$status"

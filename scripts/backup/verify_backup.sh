#!/bin/bash
#
# pvs6-monitor Backup Integrity Checker
# -------------------------------------
# Usage: verify_backup.sh [backup.sqlite.gz ...]
#   With no arguments, verifies the newest backup in BACKUP_DIR.
#
# Checks: gzip integrity, SHA-256 checksum (if a .sha256 file exists),
# and SQLite `PRAGMA integrity_check` on a temporary decompressed copy.
# Exit code 0 = all files OK, 1 = any failure.

set -uo pipefail

BACKUP_DIR="${BACKUP_DIR:-/home/pi/pvs6-monitor/backups}"

log() {
    local msg="[$(date +"%Y-%m-%d %H:%M:%S")] $1"
    if [ -n "${LOG_FILE:-}" ]; then echo "$msg" | tee -a "$LOG_FILE"; else echo "$msg"; fi
}

if [ "$#" -eq 0 ]; then
    newest=$(ls -1t "$BACKUP_DIR"/pvs6-*.sqlite.gz 2>/dev/null | head -n 1 || true)
    [ -n "$newest" ] || { log "ERROR: no backups found in $BACKUP_DIR"; exit 1; }
    set -- "$newest"
fi

# Decompress next to the backups, NOT in /tmp (a small RAM disk on Raspberry Pi OS).
TMP_DIR=$(mktemp -d -p "$BACKUP_DIR" .verify-XXXXXX)
export SQLITE_TMPDIR="$TMP_DIR"
trap 'rm -rf "$TMP_DIR"' EXIT

status=0
for file in "$@"; do
    name=$(basename "$file")

    if [ ! -f "$file" ]; then
        log "FAIL $name: file not found"; status=1; continue
    fi

    if ! gzip -t "$file" 2>/dev/null; then
        log "FAIL $name: gzip integrity check failed"; status=1; continue
    fi

    if [ -f "${file}.sha256" ]; then
        if ! ( cd "$(dirname "$file")" && sha256sum -c --quiet "${name}.sha256" ) >/dev/null 2>&1; then
            log "FAIL $name: checksum mismatch"; status=1; continue
        fi
    else
        log "WARN $name: no .sha256 file, skipping checksum"
    fi

    tmp_db="$TMP_DIR/${name%.gz}"
    if ! gunzip -c "$file" > "$tmp_db"; then
        log "FAIL $name: could not decompress"; status=1; continue
    fi

    result=$(sqlite3 "$tmp_db" "PRAGMA integrity_check;" 2>&1)
    rm -f "$tmp_db"
    if [ "$result" != "ok" ]; then
        log "FAIL $name: sqlite integrity_check: $result"; status=1; continue
    fi

    log "OK   $name"
done

exit $status

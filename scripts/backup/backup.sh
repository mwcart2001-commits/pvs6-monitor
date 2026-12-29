#!/bin/bash
#
# pvs6-monitor Nightly Backup Script
# ----------------------------------
#  1. Create a consistent SQLite snapshot with VACUUM INTO (collector keeps running; needs WAL mode)
#  2. Compress to .sqlite.gz and write a .sha256 checksum
#  3. Verify the backup (verify_backup.sh)
#  4. Apply retention (cleanup_backups.sh)
#
# Settings can be overridden through environment variables (e.g. in a systemd unit).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# === CONFIGURATION ============================================================
DB_PATH="${DB_PATH:-/home/pi/pvs6-monitor/pvs6_data.db}"
BACKUP_DIR="${BACKUP_DIR:-/home/pi/pvs6-monitor/backups}"
LOG_DIR="${LOG_DIR:-/home/pi/pvs6-monitor/logs/backup}"
BUSY_TIMEOUT_MS="${BUSY_TIMEOUT_MS:-30000}"
TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S")
BACKUP_FILE="${BACKUP_DIR}/pvs6-${TIMESTAMP}.sqlite"
COMPRESSED_FILE="${BACKUP_FILE}.gz"

mkdir -p "$BACKUP_DIR" "$LOG_DIR"

LOG_FILE="${LOG_DIR}/backup-${TIMESTAMP}.log"

log() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1" | tee -a "$LOG_FILE"
}

fail() {
    log "ERROR: $1"
    logger -t pvs6-backup "FAILED: $1" 2>/dev/null || true
    rm -f "$BACKUP_FILE" "$COMPRESSED_FILE" "${COMPRESSED_FILE}.sha256"
    exit 1
}

# === BACKUP PROCESS ===========================================================
log "Starting nightly backup job"

[ -f "$DB_PATH" ] || fail "Database not found at $DB_PATH"

log "Creating SQLite backup..."
# VACUUM INTO writes a consistent snapshot in ONE statement. Unlike `.backup` it is
# never restarted when the collector writes mid-copy (which, for a multi-GB database
# and a 20s write cadence, meant the backup could never finish). Requires the
# database to be in WAL mode so the collector keeps writing while this runs.
# Temp files go to the backup dir: /tmp is a small RAM disk on Raspberry Pi OS.
export SQLITE_TMPDIR="$BACKUP_DIR"
BACKUP_OK=0
for attempt in 1 2 3; do
    rm -f "$BACKUP_FILE"   # VACUUM INTO refuses to overwrite an existing file
    if sqlite3 -cmd ".timeout ${BUSY_TIMEOUT_MS}" "$DB_PATH" "VACUUM INTO '${BACKUP_FILE}';"; then
        BACKUP_OK=1
        break
    fi
    log "WARNING: backup attempt ${attempt}/3 failed (database busy?), retrying in 10s"
    sleep 10
done
[ "$BACKUP_OK" -eq 1 ] || fail "sqlite3 VACUUM INTO failed after 3 attempts"
log "Backup created: ${BACKUP_FILE}"

log "Compressing backup..."
gzip "$BACKUP_FILE" || fail "gzip failed"
log "Compressed to: ${COMPRESSED_FILE}"

# Checksum is stored by file name so `sha256sum -c` works from the backup dir.
( cd "$BACKUP_DIR" && sha256sum "$(basename "$COMPRESSED_FILE")" > "$(basename "$COMPRESSED_FILE").sha256" ) \
    || fail "checksum creation failed"
log "Checksum written: ${COMPRESSED_FILE}.sha256"

log "Verifying backup..."
if ! BACKUP_DIR="$BACKUP_DIR" LOG_FILE="$LOG_FILE" "$SCRIPT_DIR/verify_backup.sh" "$COMPRESSED_FILE"; then
    # Keep the file for inspection instead of deleting a possibly-good backup.
    mv -f "$COMPRESSED_FILE" "${COMPRESSED_FILE}.failed" 2>/dev/null || true
    mv -f "${COMPRESSED_FILE}.sha256" "${COMPRESSED_FILE}.sha256.failed" 2>/dev/null || true
    log "ERROR: verification failed; kept as ${COMPRESSED_FILE}.failed"
    logger -t pvs6-backup "FAILED: verification of $(basename "$COMPRESSED_FILE")" 2>/dev/null || true
    exit 1
fi

log "Applying retention policy..."
BACKUP_DIR="$BACKUP_DIR" LOG_DIR="$LOG_DIR" LOG_FILE="$LOG_FILE" "$SCRIPT_DIR/cleanup_backups.sh" \
    || log "WARNING: retention cleanup failed (backup itself is OK)"

log "Backup job completed successfully"
logger -t pvs6-backup "completed: $(basename "$COMPRESSED_FILE")" 2>/dev/null || true
exit 0

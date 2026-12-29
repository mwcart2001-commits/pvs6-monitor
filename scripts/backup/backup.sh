#!/bin/bash
#
# pvs6-monitor Nightly Backup Script
# ----------------------------------
#  1. Create a consistent SQLite backup using `.backup` (safe while the collector runs)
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
sqlite3 "$DB_PATH" ".backup '${BACKUP_FILE}'" || fail "sqlite3 .backup failed"
log "Backup created: ${BACKUP_FILE}"

log "Compressing backup..."
gzip "$BACKUP_FILE" || fail "gzip failed"
log "Compressed to: ${COMPRESSED_FILE}"

# Checksum is stored by file name so `sha256sum -c` works from the backup dir.
( cd "$BACKUP_DIR" && sha256sum "$(basename "$COMPRESSED_FILE")" > "$(basename "$COMPRESSED_FILE").sha256" ) \
    || fail "checksum creation failed"
log "Checksum written: ${COMPRESSED_FILE}.sha256"

log "Verifying backup..."
BACKUP_DIR="$BACKUP_DIR" LOG_FILE="$LOG_FILE" "$SCRIPT_DIR/verify_backup.sh" "$COMPRESSED_FILE" \
    || fail "verification failed for $COMPRESSED_FILE"

log "Applying retention policy..."
BACKUP_DIR="$BACKUP_DIR" LOG_DIR="$LOG_DIR" LOG_FILE="$LOG_FILE" "$SCRIPT_DIR/cleanup_backups.sh" \
    || log "WARNING: retention cleanup failed (backup itself is OK)"

log "Backup job completed successfully"
logger -t pvs6-backup "completed: $(basename "$COMPRESSED_FILE")" 2>/dev/null || true
exit 0

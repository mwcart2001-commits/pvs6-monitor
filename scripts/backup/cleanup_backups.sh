#!/bin/bash
#
# pvs6-monitor Backup Retention Cleanup
# -------------------------------------
# Deletes backups (and their .sha256 files) older than RETENTION_DAYS (default 14), but always
# keeps the newest MIN_KEEP backups so a long outage can never delete everything.
# Also prunes backup logs older than LOG_RETENTION_DAYS.
#
# Usage: cleanup_backups.sh [--dry-run]

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/home/pi/pvs6-monitor/backups}"
LOG_DIR="${LOG_DIR:-/home/pi/pvs6-monitor/logs/backup}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
MIN_KEEP="${MIN_KEEP:-7}"
LOG_RETENTION_DAYS="${LOG_RETENTION_DAYS:-30}"

DRY_RUN=0
[ "${1:-}" = "--dry-run" ] && DRY_RUN=1

# When run on its own (e.g. from cron) keep a retention-<timestamp>.log like before;
# when called from backup.sh, LOG_FILE is inherited and used instead.
if [ -z "${LOG_FILE:-}" ] && [ "$DRY_RUN" -eq 0 ]; then
    mkdir -p "$LOG_DIR"
    LOG_FILE="${LOG_DIR}/retention-$(date +"%Y-%m-%d_%H-%M-%S").log"
fi

log() {
    local msg="[$(date +"%Y-%m-%d %H:%M:%S")] $1"
    if [ -n "${LOG_FILE:-}" ]; then echo "$msg" | tee -a "$LOG_FILE"; else echo "$msg"; fi
}

[ -d "$BACKUP_DIR" ] || { log "Backup dir $BACKUP_DIR does not exist, nothing to do"; exit 0; }

removed=0
# Newest first; skip the first MIN_KEEP, then delete any older than RETENTION_DAYS.
index=0
while IFS= read -r file; do
    index=$((index + 1))
    [ "$index" -le "$MIN_KEEP" ] && continue
    if [ -n "$(find "$file" -mtime +"$RETENTION_DAYS" -print 2>/dev/null)" ]; then
        if [ "$DRY_RUN" -eq 1 ]; then
            log "Would delete: $(basename "$file")"
        else
            rm -f -- "$file" "${file}.sha256"
            log "Deleted: $(basename "$file")"
        fi
        removed=$((removed + 1))
    fi
done < <(ls -1t "$BACKUP_DIR"/pvs6-*.sqlite.gz 2>/dev/null || true)

# Backups that failed verification are kept as *.failed; drop them after the retention period.
if [ "$DRY_RUN" -eq 0 ]; then
    find "$BACKUP_DIR" -maxdepth 1 -name "pvs6-*.failed" -mtime +"$RETENTION_DAYS" -delete 2>/dev/null || true
fi

# Leftovers from failed backup runs: EMPTY (0-byte) .sqlite files more than a day old.
# Non-empty uncompressed .sqlite files are left alone (they may be the only good copy).
stale=$(find "$BACKUP_DIR" -maxdepth 1 -name 'pvs6-*.sqlite' -size 0 -mtime +1 2>/dev/null || true)
if [ -n "$stale" ]; then
    while IFS= read -r f; do
        if [ "$DRY_RUN" -eq 1 ]; then log "Would delete stale partial: $(basename "$f")"
        else rm -f -- "$f"; log "Deleted stale partial: $(basename "$f")"; fi
    done <<< "$stale"
fi

log "Retention complete: ${removed} backup(s) $([ "$DRY_RUN" -eq 1 ] && echo 'would be ')removed (keep >= ${MIN_KEEP}, max age ${RETENTION_DAYS}d)"

if [ -d "$LOG_DIR" ] && [ "$DRY_RUN" -eq 0 ]; then
    find "$LOG_DIR" -name 'backup-*.log' -mtime +"$LOG_RETENTION_DAYS" -delete
fi
exit 0

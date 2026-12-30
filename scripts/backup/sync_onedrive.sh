#!/bin/bash
#
# pvs6-monitor OneDrive Backup Sync
# ---------------------------------
#  1. Upload local backups and checksums with `rclone copy`
#  2. Prune old backups from OneDrive, only if the upload worked AND a recent backup is there
#
# A backup is pruned only when ALL of these are true:
#  - the date in its file name is more than RETENTION_DAYS ago (default 14)
#  - it is not one of the newest MIN_KEEP usable backups on OneDrive (default 7)
#  - it is no longer in BACKUP_DIR (otherwise the next upload would just put it back)
# Files not named pvs6-<timestamp>.sqlite.gz (plus .sha256) are never touched.
#
# Usage: sync_onedrive.sh [--dry-run]     (--dry-run uploads and deletes nothing)

set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/home/pi/pvs6-monitor/backups}"
REMOTE="${REMOTE:-onedrive:pvs6-monitor-backups}"
LOG_FILE="${LOG_FILE:-/home/pi/rclone-backup.log}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
MIN_KEEP="${MIN_KEEP:-7}"
MAX_AGE_DAYS="${MAX_AGE_DAYS:-2}"       # no pruning unless a usable backup is newer than this
MIN_SIZE="${MIN_SIZE:-10000}"           # bytes; smaller files are failed backups, not usable ones

DRY_RUN=0
case "${1:-}" in
    "") ;;
    --dry-run) DRY_RUN=1 ;;
    *) echo "Usage: $(basename "$0") [--dry-run]" >&2; exit 2 ;;
esac

log() {
    echo "[$(date +"%Y-%m-%d %H:%M:%S")] $1" | tee -a "$LOG_FILE"
}

fail() {
    log "ERROR: $1"
    logger -t pvs6-backup "FAILED: OneDrive sync: $1" 2>/dev/null || true
    exit 1
}

for n in "$RETENTION_DAYS" "$MIN_KEEP" "$MAX_AGE_DAYS" "$MIN_SIZE"; do
    [[ "$n" =~ ^[0-9]+$ ]] || fail "settings must be whole numbers, got '$n'"
done

# === UPLOAD ===================================================================
if [ "$DRY_RUN" -eq 1 ]; then
    log "Dry run: skipping upload"
else
    log "Uploading backups to ${REMOTE}"
    rclone copy "$BACKUP_DIR" "$REMOTE" \
        --include "*.sqlite.gz" --include "*.sqlite.gz.sha256" \
        --transfers 1 --onedrive-upload-cutoff 0 --onedrive-chunk-size 10M \
        --log-file "$LOG_FILE" -v \
        || fail "upload failed, nothing pruned"
fi

# === PRUNE ====================================================================
# Lines of "name;size". File names contain the timestamp, so they sort by age.
listing=$(rclone lsf "$REMOTE" --files-only --format "ps" --separator ";") \
    || fail "could not list ${REMOTE}, nothing pruned"

pattern='^pvs6-([0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2})\.sqlite\.gz;([0-9]+)$'
cutoff=$(date -d "${RETENTION_DAYS} days ago" +"%Y-%m-%d_%H-%M-%S")
fresh=$(date -d "${MAX_AGE_DAYS} days ago" +"%Y-%m-%d_%H-%M-%S")

usable=0
newest=""
candidates=()
while IFS= read -r line; do
    [[ "$line" =~ $pattern ]] || continue
    stamp="${BASH_REMATCH[1]}"
    size="${BASH_REMATCH[2]}"
    name="${line%;*}"
    if [ "$size" -ge "$MIN_SIZE" ]; then
        usable=$((usable + 1))
        [ -n "$newest" ] || newest="$stamp"
        [ "$usable" -gt "$MIN_KEEP" ] || continue
    fi
    [[ "$stamp" < "$cutoff" ]] || continue
    [ ! -e "$BACKUP_DIR/$name" ] || continue
    candidates+=("$name")
done < <(printf '%s\n' "$listing" | LC_ALL=C sort -r)

if [ -z "$newest" ] || [[ "$newest" < "$fresh" ]]; then
    fail "no usable backup on OneDrive from the last ${MAX_AGE_DAYS} days (newest: ${newest:-none}), nothing pruned"
fi

removed=0
errors=0
for name in ${candidates[@]+"${candidates[@]}"}; do
    if [ "$DRY_RUN" -eq 1 ]; then
        log "Would delete from OneDrive: $name"
    elif rclone deletefile "$REMOTE/$name" --log-file "$LOG_FILE"; then
        log "Deleted from OneDrive: $name"
        if grep -qF "${name}.sha256;" <<< "$listing"; then
            rclone deletefile "$REMOTE/${name}.sha256" --log-file "$LOG_FILE" || errors=$((errors + 1))
        fi
    else
        errors=$((errors + 1))
        continue
    fi
    removed=$((removed + 1))
done

[ "$errors" -eq 0 ] || fail "${errors} file(s) could not be deleted"
log "OneDrive sync complete: ${usable} usable backup(s) found, ${removed} $([ "$DRY_RUN" -eq 1 ] && echo 'would be ')pruned"
exit 0

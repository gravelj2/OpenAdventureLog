#!/usr/bin/env bash
# Scheduled backup: the database, uploaded files (with the signing key) and .env, written to
# backups/ and copied to BACKUP_COPY_DIR (the NAS). Old backups are pruned on both sides.
# Safe to run by hand at any time. Meant for cron, as your normal user (see deploy/README.md):
#
#   30 3 * * * /opt/openadventurelog/deploy/backup.sh >>/opt/openadventurelog/backups/backup.log 2>&1
#
# Settings, read from .env:
#   BACKUP_COPY_DIR     where the copy goes, e.g. /mnt/<share>/openadventurelog. It must already
#                       exist: it is never created, so an unmounted share cannot fill the local disk.
#   BACKUP_KEEP_LOCAL   backup folders kept in backups/ (default 7; deploy backups count too)
#   BACKUP_KEEP_COPY    backup folders kept in BACKUP_COPY_DIR (default 30)
#
# It exits non-zero on any problem, so cron (or whatever reads the log) can flag it.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

echo "──── $(date '+%Y-%m-%d %H:%M:%S') backup"
require_tools
require_setup
take_lock

COPY_DIR="$(env_value BACKUP_COPY_DIR)"
COPY_DIR="${COPY_DIR%/}"
KEEP_LOCAL="$(env_value BACKUP_KEEP_LOCAL)"
KEEP_LOCAL="${KEEP_LOCAL:-7}"
KEEP_COPY="$(env_value BACKUP_KEEP_COPY)"
KEEP_COPY="${KEEP_COPY:-30}"
[[ "$KEEP_LOCAL" =~ ^[1-9][0-9]*$ ]] || die "BACKUP_KEEP_LOCAL must be a number of 1 or more."
[[ "$KEEP_COPY" =~ ^[1-9][0-9]*$ ]] || die "BACKUP_KEEP_COPY must be a number of 1 or more."

# Check the destination before spending time on the backup.
if [[ -n "$COPY_DIR" ]]; then
	[[ -d "$COPY_DIR" ]] ||
		die "$COPY_DIR does not exist. Is the NAS mounted? (The folder is never created automatically.)"
	[[ -w "$COPY_DIR" ]] || die "$COPY_DIR is not writable by $(id -un)."
else
	warn "BACKUP_COPY_DIR is not set in .env, so this backup stays on this server only."
fi

db_running || die "The database container is not running, so there is nothing to back up."

take_backup "$(git rev-parse HEAD)"
NAME="$(basename "$BACKUP")"

if [[ -n "$COPY_DIR" ]]; then
	say "Copying to $COPY_DIR/$NAME"
	rm -rf "$COPY_DIR/$NAME.partial"
	cp -r "$BACKUP" "$COPY_DIR/$NAME.partial"
	for file in "$BACKUP"/*; do
		cmp -s "$file" "$COPY_DIR/$NAME.partial/$(basename "$file")" ||
			die "The copy of $(basename "$file") on $COPY_DIR does not match; the local backup is fine."
	done
	mv "$COPY_DIR/$NAME.partial" "$COPY_DIR/$NAME"
	echo "  copied and verified"
fi

say "Pruning (keeping $KEEP_LOCAL here${COPY_DIR:+, $KEEP_COPY on the NAS})"
prune_backups backups "$KEEP_LOCAL"
if [[ -n "$COPY_DIR" ]]; then
	prune_backups "$COPY_DIR" "$KEEP_COPY"
fi

record "BACKUP $NAME  copy=${COPY_DIR:-none}"
echo "Backup complete: $BACKUP${COPY_DIR:+ and $COPY_DIR/$NAME}"

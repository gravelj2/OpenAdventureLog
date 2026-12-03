#!/usr/bin/env bash
# Restore a backup taken by deploy.sh: the database, and the code version it belongs to.
# Use it to undo a release that changed the database. Everything written since the backup is lost.
#
#   deploy/restore.sh backups/<folder>                 database only (media is untouched)
#   deploy/restore.sh backups/<folder> --with-media    database and uploaded files
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -ge 1 && $# -le 2 ]] || die "Usage: deploy/restore.sh backups/<folder> [--with-media]"
DIR="${1%/}"
WITH_MEDIA=0
if [[ $# -eq 2 ]]; then
	[[ "$2" == "--with-media" ]] || die "Unknown option: $2"
	WITH_MEDIA=1
fi

require_tools
take_lock
require_setup
require_clean_main

[[ -s "$DIR/database.sql" ]] || die "$DIR/database.sql is missing or empty."
if [[ $WITH_MEDIA -eq 1 ]]; then
	[[ -f "$DIR/media.tar.gz" ]] || die "$DIR/media.tar.gz is missing."
fi

# Backup folders are named <date>-<time>-<commit>, the commit that was running when it was taken.
SHA_PART="${DIR##*-}"
TARGET="$(git rev-parse --verify --quiet "$SHA_PART^{commit}")" ||
	die "Cannot tell which commit $DIR belongs to (expected a folder name ending in a commit)."
CURRENT="$(git rev-parse HEAD)"

echo "This will:"
echo "  - set the code back to $(short "$TARGET") (now $(short "$CURRENT"))"
echo "  - replace the whole database with $DIR/database.sql"
if [[ $WITH_MEDIA -eq 1 ]]; then
	echo "  - replace all uploaded files with $DIR/media.tar.gz"
fi
echo "Anything added or changed since $(stat -c %y "$DIR/database.sql" 2>/dev/null | cut -d. -f1 || echo 'the backup') is lost."
ask "Restore?" || die "Cancelled. Nothing changed."

git reset --hard --quiet "$TARGET"
if docker image inspect "$IMAGE:$(short "$TARGET")" >/dev/null 2>&1; then
	docker tag "$IMAGE:$(short "$TARGET")" "$IMAGE:current"
else
	say "No image kept for $(short "$TARGET"); building it"
	docker compose build app
	docker tag "$IMAGE:current" "$IMAGE:$(short "$TARGET")"
fi

say "Stopping the app"
docker compose stop app
docker compose up -d --wait db

say "Replacing the database"
docker compose exec -T db dropdb -U adventure --force database </dev/null
docker compose exec -T db createdb -U adventure -T template0 database </dev/null
docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U adventure -d database <"$DIR/database.sql" >/dev/null

if [[ $WITH_MEDIA -eq 1 ]]; then
	say "Replacing uploaded files"
	docker run --rm -v "$MEDIA_VOLUME:/data" -v "$ROOT/$DIR:/backup:ro" alpine:3.21 \
		sh -c 'find /data -mindepth 1 -delete && tar xzf /backup/media.tar.gz -C /data'
fi

if ! wait_healthy; then
	record "RESTORE FAILED $DIR"
	die "The app did not come up healthy after the restore."
fi
record "RESTORE $DIR  code $(short "$CURRENT") -> $(short "$TARGET")"
say "Restored $DIR"

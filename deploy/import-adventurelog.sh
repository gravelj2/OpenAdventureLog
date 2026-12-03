#!/usr/bin/env bash
# One-time move of all data from an existing (upstream) AdventureLog on the same host into
# OpenAdventureLog: the database, uploaded files, and the signing key stored with them.
#
#   deploy/import-adventurelog.sh [old-app-container] [old-db-container]
#   defaults:                      adventurelog         adventurelog-db
#
# The old stack is stopped (its app only) but never changed or deleted. The new instance is
# backed up first, and everything in it is replaced by the old data.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

OLD_APP="${1:-adventurelog}"
OLD_DB="${2:-adventurelog-db}"
[[ $# -le 2 ]] || die "Usage: deploy/import-adventurelog.sh [old-app-container] [old-db-container]"

require_tools
take_lock
require_setup
require_clean_main

# ── 1. Find both stacks ─────────────────────────────────────────────────────────────────────
[[ "$OLD_APP" != "openadventurelog" && "$OLD_DB" != "openadventurelog-db" ]] ||
	die "Those are this instance's own containers. Pass the old stack's container names."
docker container inspect "$OLD_APP" >/dev/null 2>&1 || die "No container named $OLD_APP."
docker container inspect "$OLD_DB" >/dev/null 2>&1 || die "No container named $OLD_DB."
[[ "$(docker inspect -f '{{.State.Running}}' "$OLD_DB")" == "true" ]] ||
	die "$OLD_DB is not running. Start it (only the db) in the old stack's folder: docker compose start db"
app_running || die "OpenAdventureLog is not running. Run deploy/deploy.sh first."

OLD_MEDIA="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/code/media"}}{{.Name}}{{end}}{{end}}' "$OLD_APP")"
[[ -n "$OLD_MEDIA" ]] || die "Could not find the media volume mounted in $OLD_APP at /code/media."
[[ "$OLD_MEDIA" != "$MEDIA_VOLUME" ]] || die "$OLD_APP uses this instance's own media volume."

OLD_PGUSER="$(docker exec "$OLD_DB" printenv POSTGRES_USER || echo adventure)"
OLD_PGDB="$(docker exec "$OLD_DB" printenv POSTGRES_DB || echo database)"
# Queries get no stdin (</dev/null) so they cannot swallow your answer to a prompt.
# new_psql_load is the one call that reads a dump from stdin.
old_psql() { docker exec "$OLD_DB" psql -U "$OLD_PGUSER" -d "$OLD_PGDB" -tA -v ON_ERROR_STOP=1 "$@" </dev/null; }
new_psql() { docker compose exec -T db psql -U adventure -d database -tA -v ON_ERROR_STOP=1 "$@" </dev/null; }
new_psql_load() { docker compose exec -T db psql -U adventure -d database -q -v ON_ERROR_STOP=1; }

echo "Old stack:  app $OLD_APP, database $OLD_DB ($OLD_PGUSER/$OLD_PGDB), media volume $OLD_MEDIA"
echo "New stack:  app openadventurelog, database openadventurelog-db, media volume $MEDIA_VOLUME"

# ── 2. Compatibility checks ─────────────────────────────────────────────────────────────────
say "Checking the old data can run on this code"

old_major="$(old_psql -c 'SHOW server_version_num' | cut -c1-2)"
new_major="$(new_psql -c 'SHOW server_version_num' | cut -c1-2)"
[[ "$old_major" -le "$new_major" ]] ||
	die "The old database is PostgreSQL $old_major, newer than this instance's $new_major."
echo "  PostgreSQL $old_major -> $new_major: ok"

# Every migration the old database has applied must exist in this code. If the old image was
# newer than the fork, its schema has changes this code does not know, and the import stops.
# Squashed migrations count too: the database records the names they replaced.
known="$(docker compose exec -T app python manage.py shell -c '
from django.db.migrations.loader import MigrationLoader
for (app, name), migration in MigrationLoader(None, ignore_no_migrations=True).disk_migrations.items():
    print(app, name)
    for replaced_app, replaced_name in migration.replaces:
        print(replaced_app, replaced_name)
' 2>/dev/null </dev/null | grep -E '^[A-Za-z0-9_]+ [A-Za-z0-9_]+$' | sort -u || true)"
[[ -n "$known" ]] || die "Could not list this code's migrations."
applied="$(old_psql -c "SELECT app || ' ' || name FROM django_migrations ORDER BY 1")"
unknown="$(comm -23 <(sort <<<"$applied") <(sort <<<"$known"))"
# Unknown migrations of apps this code no longer has are leftovers and harmless. Unknown
# migrations of apps it does have mean the old schema is ahead of this code.
ahead="$(awk 'NR==FNR {apps[$1]=1; next} ($1 in apps)' <(echo "$known") <(echo "$unknown"))"
if [[ -n "$ahead" ]]; then
	echo "$ahead" | sed 's/^/  /'
	die "The old database has migrations this code does not have (the old image is newer than
the fork). Merge upstream into the fork first (scripts/fork-sync.sh), deploy, then import."
fi
if [[ -n "$unknown" ]]; then
	echo "  Ignoring $(wc -l <<<"$unknown" | tr -d ' ') recorded migrations of apps this code no longer has."
fi
pending="$(comm -13 <(sort <<<"$applied") <(sort <<<"$known") | wc -l | tr -d ' ')"
echo "  Migrations: all $(wc -l <<<"$applied" | tr -d ' ') applied ones are known; $pending will run after the import"

# The signing key normally lives in the media volume (copied below). An explicit SECRET_KEY in
# the old app's environment would not be, and API keys hashed with it would stop working.
if docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$OLD_APP" | grep -q '^SECRET_KEY=.'; then
	warn "$OLD_APP sets SECRET_KEY in its environment. Copy that line into this folder's .env
  before importing, or users' API keys and sessions will stop working."
	ask "Continue anyway?" || die "Cancelled. Nothing changed."
fi

# ── 3. Confirm ──────────────────────────────────────────────────────────────────────────────
headline() {
	local fn="$1" t
	for t in users_customuser adventures_location adventures_collection adventures_contentimage; do
		printf '    %-26s %s\n' "$t" "$("$fn" -c "SELECT CASE WHEN to_regclass('$t') IS NULL THEN '-' ELSE (SELECT count(*)::text FROM $t) END")"
	done
}
echo
echo "  Old data:"
headline old_psql
echo
echo "This will:"
echo "  - stop $OLD_APP (its database keeps running; nothing in the old stack is changed)"
echo "  - back up this instance, then replace ALL of its data and uploads with the old ones"
echo "  - log in afterwards with your old accounts (the admin created on first install goes away)"
ask "Import?" || die "Cancelled. Nothing changed."

# ── 4. Stop the old app and back up the new instance ────────────────────────────────────────
OLD_WAS_RUNNING="$(docker inspect -f '{{.State.Running}}' "$OLD_APP")"
if [[ "$OLD_WAS_RUNNING" == "true" ]]; then
	say "Stopping $OLD_APP so nothing changes during the copy"
	docker stop "$OLD_APP" >/dev/null
fi

take_backup "$(git rev-parse HEAD)"
IMPORT_DIR="$BACKUP-import"
mkdir "$IMPORT_DIR"

# ── 5. Copy the database ────────────────────────────────────────────────────────────────────
say "Dumping the old database"
docker exec "$OLD_DB" pg_dump -U "$OLD_PGUSER" --no-owner "$OLD_PGDB" >"$IMPORT_DIR/old-database.sql"
[[ -s "$IMPORT_DIR/old-database.sql" ]] || die "The old database dump is empty; nothing was changed."
du -h "$IMPORT_DIR/old-database.sql" | sed 's/^/  size: /'

say "Loading it into OpenAdventureLog"
docker compose stop app
docker compose exec -T db dropdb -U adventure --force database </dev/null
docker compose exec -T db createdb -U adventure -T template0 database </dev/null
new_psql_load <"$IMPORT_DIR/old-database.sql" >/dev/null

# ── 6. Copy uploads (and the signing key stored with them) ──────────────────────────────────
say "Copying uploaded files"
docker run --rm -v "$OLD_MEDIA:/from:ro" -v "$MEDIA_VOLUME:/to" alpine:3.21 \
	sh -c 'find /to -mindepth 1 -delete && cp -a /from/. /to/ && du -sh /to'

# ── 7. Start (migrations run now) and compare ───────────────────────────────────────────────
if ! wait_healthy; then
	record "IMPORT FAILED from $OLD_APP  backup=$BACKUP"
	echo
	echo "To undo:  deploy/restore.sh $BACKUP --with-media"
	echo "Old app:  docker start $OLD_APP"
	die "OpenAdventureLog did not come up healthy after the import."
fi

echo
echo "  Old -> new:"
paste <(headline old_psql) <(headline new_psql | awk '{print $2}') | awk '{printf "    %-26s %8s -> %s\n", $1, $2, $3}'
record "IMPORT from $OLD_APP ($OLD_DB, $OLD_MEDIA)  backup=$BACKUP"

say "Import complete"
echo "  Log in at $(grep -E '^SITE_URL=' .env | cut -d= -f2-) with your old account."
echo "  Undo:     deploy/restore.sh $BACKUP --with-media"
echo "  Old app is stopped. To bring it back: docker start $OLD_APP"
echo "  The old stack is untouched; remove it yourself once you are happy."

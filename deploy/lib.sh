#!/usr/bin/env bash
# Shared helpers for deploy.sh, rollback.sh and restore.sh. Not meant to be run directly.

REPO_SLUG="gravelj2/OpenAdventureLog"
BRANCH="main"
IMAGE="openadventurelog"
MEDIA_VOLUME="openadventurelog_adventurelog_media"
HISTORY="backups/deploy-history.log"
# deploy.sh keeps this many openadventurelog:<commit> images for rollback.
KEEP_IMAGES=5

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mWARNING:\033[0m %s\n' "$*" >&2; }
die() {
	printf '\033[31mERROR:\033[0m %s\n' "$*" >&2
	exit 1
}
ask() {
	local reply
	read -r -p "$1 [y/N] " reply
	[[ "$reply" =~ ^[Yy]$ ]]
}

# Image tags and backup folders use the first 12 characters of a commit.
short() { printf '%s' "${1:0:12}"; }

require_tools() {
	local tool
	for tool in docker git curl jq openssl; do
		command -v "$tool" >/dev/null || die "$tool is not installed (sudo pacman -S $tool)."
	done
	docker compose version >/dev/null 2>&1 || die "docker compose is missing (sudo pacman -S docker-compose)."
	docker info >/dev/null 2>&1 || die "Cannot talk to Docker. Is the daemon running, and is $(id -un) in the docker group?"
}

require_setup() {
	[[ -f .env ]] || die ".env is missing. Run deploy/deploy.sh once to create it."
	[[ -f docker-compose.override.yml ]] || die "docker-compose.override.yml is missing. Run deploy/deploy.sh once to create it."
}

# The server checkout must hold exactly what is on GitHub. Untracked files (.env, the override,
# backups/) are ignored by this check.
require_clean_main() {
	[[ "$(git rev-parse --abbrev-ref HEAD)" == "$BRANCH" ]] ||
		die "The checkout is not on $BRANCH. Run: git switch $BRANCH"
	[[ -z "$(git status --porcelain --untracked-files=no)" ]] ||
		die "The checkout has local edits. Look with 'git status'; discard them with 'git reset --hard'."
}

app_running() { [[ -n "$(docker compose ps --status running -q app 2>/dev/null)" ]]; }
db_running() { [[ -n "$(docker compose ps --status running -q db 2>/dev/null)" ]]; }

# Lists migration files that differ between two commits. Empty output means a schema-safe rollback.
migrations_between() {
	git diff --name-only "$1" "$2" | grep -E '/migrations/[^/]+\.py$' || true
}

record() {
	mkdir -p backups
	printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$HISTORY"
}

# Backs up .env, the database and the media volume to backups/<date>-<time>-<commit>/ and sets
# BACKUP to that folder. The commit in the name is what restore.sh sets the code back to.
take_backup() {
	BACKUP="backups/$(date +%Y%m%d-%H%M%S)-$(short "$1")"
	say "Backing up to $BACKUP"
	mkdir -p backups
	chmod 700 backups
	mkdir "$BACKUP"
	cp .env "$BACKUP/"
	docker compose exec -T db pg_dump -U adventure database >"$BACKUP/database.sql" </dev/null
	[[ -s "$BACKUP/database.sql" ]] || die "The database dump is empty; stopping before any change."
	if docker volume inspect "$MEDIA_VOLUME" >/dev/null 2>&1; then
		docker run --rm -v "$MEDIA_VOLUME:/data:ro" -v "$ROOT/$BACKUP:/backup" alpine:3.21 \
			sh -c "tar czf /backup/media.tar.gz -C /data . && chown $(id -u):$(id -g) /backup/media.tar.gz"
	fi
	du -sh "$BACKUP" | sed 's/^/  size: /'
}

wait_healthy() {
	say "Starting containers and waiting for the health check (up to 5 minutes)"
	if ! docker compose up -d --wait --wait-timeout 300; then
		warn "The app did not become healthy. Last log lines:"
		docker compose logs --tail 60 app || true
		return 1
	fi
	docker compose ps
}

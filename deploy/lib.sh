#!/usr/bin/env bash
# Shared helpers for the deploy/ scripts. Not meant to be run directly.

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

# One deploy, backup, rollback, restore or import at a time. The lock is released when the
# script exits. (flock comes with util-linux on Arch; without it, no lock is taken.)
take_lock() {
	command -v flock >/dev/null || return 0
	mkdir -p backups
	exec 9>"backups/.lock"
	flock -n 9 || die "Another deploy, backup, rollback, restore or import is running. Try again when it finishes."
}

# Reads one KEY=value from .env without running the file as a script.
env_value() {
	local value
	value="$(grep -E "^$1=" .env | tail -n 1 | cut -d= -f2-)" || true
	value="${value%\"}"
	value="${value#\"}"
	printf '%s' "$value"
}

record() {
	mkdir -p backups
	printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$HISTORY"
}

# Backs up .env, the database and the media volume to backups/<date>-<time>-<commit>/ and sets
# BACKUP to that folder. The commit in the name is what restore.sh sets the code back to.
# It is written to <folder>.partial and renamed only when complete, so an interrupted backup
# never looks like a usable one.
take_backup() {
	BACKUP="backups/$(date +%Y%m%d-%H%M%S)-$(short "$1")"
	local tmp="$BACKUP.partial"
	say "Backing up to $BACKUP"
	# Backups hold password hashes and .env secrets: readable by this user only.
	umask 077
	mkdir -p backups
	chmod 700 backups
	mkdir "$tmp"
	cp .env "$tmp/"
	docker compose exec -T db pg_dump -U adventure database >"$tmp/database.sql" </dev/null
	[[ -s "$tmp/database.sql" ]] || die "The database dump is empty; stopping before any change."
	if docker volume inspect "$MEDIA_VOLUME" >/dev/null 2>&1; then
		docker run --rm -v "$MEDIA_VOLUME:/data:ro" -v "$ROOT/$tmp:/backup" alpine:3.21 \
			sh -c "tar czf /backup/media.tar.gz -C /data . && chown $(id -u):$(id -g) /backup/media.tar.gz && chmod 600 /backup/media.tar.gz"
	fi
	mv "$tmp" "$BACKUP"
	du -sh "$BACKUP" | sed 's/^/  size: /'
}

# Deletes all but the newest $2 backup folders in directory $1. Folder names start with the date,
# so name order is age order. Only names shaped like backup folders are ever touched.
prune_backups() {
	local dir="$1" keep="$2" old
	find "$dir" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9]-*.partial' \
		-exec rm -rf {} +
	find "$dir" -mindepth 1 -maxdepth 1 -type d -name '20[0-9][0-9][0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9]-*' |
		sort -r | tail -n +$((keep + 1)) | while read -r old; do
		rm -rf "$old"
		echo "  pruned $old"
	done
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

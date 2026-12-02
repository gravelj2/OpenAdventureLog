#!/usr/bin/env bash
# Deploy OpenAdventureLog on the server. Run it as your normal user (a member of the docker group).
#
#   First time:  git clone https://github.com/gravelj2/OpenAdventureLog.git /opt/openadventurelog
#                /opt/openadventurelog/deploy/deploy.sh
#   Every time:  /opt/openadventurelog/deploy/deploy.sh
#
# Options:
#   --rebuild   rebuild and restart even when there are no new commits
#   --skip-ci   deploy even if GitHub CI is not green (emergencies only)
#
# deploy/README.md explains every step and how to roll back.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

REBUILD=0
SKIP_CI=0
for arg in "$@"; do
	case "$arg" in
		--rebuild) REBUILD=1 ;;
		--skip-ci) SKIP_CI=1 ;;
		-h | --help)
			sed -n '2,12p' "$0"
			exit 0
			;;
		*) die "Unknown option: $arg (try --help)" ;;
	esac
done

require_tools

# ── 1. First-run setup: the two server-only files ───────────────────────────────────────────
if [[ ! -f docker-compose.override.yml ]]; then
	say "Creating docker-compose.override.yml from deploy/docker-compose.override.example.yml"
	cp deploy/docker-compose.override.example.yml docker-compose.override.yml
fi

if [[ ! -f .env ]]; then
	say "Creating .env (first run)"
	read -r -p "Site URL, e.g. https://openadventurelog.<your-tailnet>.ts.net : " site_url
	site_url="${site_url%/}"
	[[ "$site_url" == https://* ]] || die "The site URL must start with https://"
	read -r -p "Host port for the app [8016]: " host_port
	host_port="${host_port:-8016}"
	[[ "$host_port" =~ ^[0-9]+$ ]] || die "The port must be a number."
	read -r -p "Admin email [admin@example.com]: " admin_email
	admin_email="${admin_email:-admin@example.com}"
	(
		umask 077
		cat >.env <<EOF
# Created by deploy/deploy.sh on $(date '+%Y-%m-%d'). Server only: never commit this file.
POSTGRES_PASSWORD=$(openssl rand -hex 24)

# Public URL and host port. SECRET_KEY, CSRF, and backend URLs are derived at startup.
SITE_URL=$site_url
HOST_PORT=$host_port

# First boot creates this admin. An empty password is generated and printed once in the logs.
DJANGO_ADMIN_USERNAME=admin
DJANGO_ADMIN_PASSWORD=
DJANGO_ADMIN_EMAIL=$admin_email

# Invite-only: create accounts from the admin page.
DISABLE_REGISTRATION=True
EOF
	)
	echo "Wrote .env (readable only by $(id -un))."
fi
chmod 600 .env

require_clean_main

# ── 2. What would change ────────────────────────────────────────────────────────────────────
say "Fetching $BRANCH from GitHub"
git fetch --quiet origin "$BRANCH"
OLD="$(git rev-parse HEAD)"
NEW="$(git rev-parse "origin/$BRANCH")"
git merge-base --is-ancestor "$OLD" "$NEW" ||
	die "This checkout has commits that are not on GitHub's $BRANCH, so it cannot fast-forward."

# First run = the app container has never been created (also true after a failed first attempt).
FIRST_RUN=0
if [[ -z "$(docker compose ps -a -q app 2>/dev/null)" ]]; then
	FIRST_RUN=1
fi

if [[ "$OLD" == "$NEW" && $FIRST_RUN -eq 0 && $REBUILD -eq 0 ]] && app_running; then
	echo "Already up to date at $(short "$NEW") and running. Nothing to do."
	echo "(Use --rebuild to rebuild and restart anyway.)"
	exit 0
fi

if [[ "$OLD" != "$NEW" ]]; then
	echo "New commits:"
	git log --oneline --no-decorate "$OLD..$NEW" | sed 's/^/  /'
	MIGRATIONS="$(migrations_between "$OLD" "$NEW")"
	if [[ -n "$MIGRATIONS" ]]; then
		warn "This release changes the database schema:"
		printf '  %s\n' $MIGRATIONS
		echo "  Undoing it later means restoring the backup taken below (deploy/restore.sh)."
	fi
else
	echo "Deploying $(short "$NEW") (no new commits)."
fi

# ── 3. CI must be green on the commit we deploy ─────────────────────────────────────────────
if [[ $SKIP_CI -eq 1 ]]; then
	warn "Skipping the CI check (--skip-ci)."
else
	say "Checking GitHub CI for $(short "$NEW")"
	ci_json="$(curl -fsSL -H 'Accept: application/vnd.github+json' \
		"https://api.github.com/repos/$REPO_SLUG/commits/$NEW/check-runs?per_page=100")" ||
		die "Could not reach the GitHub API. Try again, or use --skip-ci if you are sure."
	total="$(jq '.total_count' <<<"$ci_json")"
	pending="$(jq -r '[.check_runs[] | select(.status != "completed") | .name] | join(", ")' <<<"$ci_json")"
	failed="$(jq -r '[.check_runs[] | select(.status == "completed")
		| select(.conclusion | IN("success", "skipped", "neutral") | not) | .name] | join(", ")' <<<"$ci_json")"
	[[ "$total" -gt 0 ]] ||
		die "GitHub has no CI results for this commit (CI may skip docs-only changes). Check Actions, then re-run with --skip-ci if that is the reason."
	[[ -z "$pending" ]] || die "CI is still running: $pending. Try again when it finishes."
	[[ -z "$failed" ]] || die "CI failed: $failed. Fix it on GitHub before deploying."
	echo "CI green: $total checks passed."
fi

if [[ $FIRST_RUN -eq 1 ]]; then
	ask "Build and start OpenAdventureLog at $(short "$NEW")?" || die "Cancelled. Nothing changed."
else
	ask "Deploy $(short "$NEW") (currently $(short "$OLD"))?" || die "Cancelled. Nothing changed."
fi

# ── 4. Back up before anything changes ──────────────────────────────────────────────────────
BACKUP="none"
if db_running; then
	BACKUP="backups/$(date +%Y%m%d-%H%M%S)-$(short "$OLD")"
	say "Backing up to $BACKUP"
	mkdir -p backups
	chmod 700 backups
	mkdir "$BACKUP"
	cp .env "$BACKUP/"
	docker compose exec -T db pg_dump -U adventure database >"$BACKUP/database.sql"
	[[ -s "$BACKUP/database.sql" ]] || die "The database dump is empty; stopping before any change."
	if docker volume inspect "$MEDIA_VOLUME" >/dev/null 2>&1; then
		docker run --rm -v "$MEDIA_VOLUME:/data:ro" -v "$ROOT/$BACKUP:/backup" alpine:3.21 \
			sh -c "tar czf /backup/media.tar.gz -C /data . && chown $(id -u):$(id -g) /backup/media.tar.gz"
	fi
	du -sh "$BACKUP" | sed 's/^/  size: /'
else
	echo "No database is running yet, so there is nothing to back up."
fi

# ── 5. Update the code and build ────────────────────────────────────────────────────────────
say "Updating the checkout to $(short "$NEW")"
git merge --ff-only --quiet "origin/$BRANCH"

say "Building the image (several minutes)"
if ! docker compose build app; then
	git reset --hard --quiet "$OLD"
	record "BUILD FAILED $(short "$NEW"), checkout reset to $(short "$OLD"), app untouched"
	die "The build failed. The checkout is back at $(short "$OLD") and the running app was not touched."
fi
docker tag "$IMAGE:current" "$IMAGE:$(short "$NEW")"

# ── 6. Restart and wait for the health check ────────────────────────────────────────────────
if ! wait_healthy; then
	record "FAILED $(short "$OLD") -> $(short "$NEW")  backup=$BACKUP"
	echo
	echo "To go back to the previous version:"
	if [[ -n "${MIGRATIONS:-}" ]]; then
		echo "  deploy/restore.sh $BACKUP     (this release changed the database)"
	elif [[ $FIRST_RUN -eq 0 ]]; then
		echo "  deploy/rollback.sh $(short "$OLD")"
	fi
	die "Deploy of $(short "$NEW") did not come up healthy."
fi
record "OK     $(short "$OLD") -> $(short "$NEW")  backup=$BACKUP"

# ── 7. Keep only the newest few images ──────────────────────────────────────────────────────
docker image ls "$IMAGE" --format '{{.Tag}}' | grep -v '^current$' | tail -n +$((KEEP_IMAGES + 1)) |
	while read -r old_tag; do docker image rm "$IMAGE:$old_tag" >/dev/null || true; done

# ── 8. Summary ──────────────────────────────────────────────────────────────────────────────
say "Deployed $(short "$NEW")"
echo "  Site:     $(grep -E '^SITE_URL=' .env | cut -d= -f2-)"
echo "  Backup:   $BACKUP"
echo "  History:  $HISTORY"
if [[ $FIRST_RUN -eq 0 && "$OLD" != "$NEW" ]]; then
	if [[ -n "${MIGRATIONS:-}" ]]; then
		echo "  Undo:     deploy/restore.sh $BACKUP"
	else
		echo "  Undo:     deploy/rollback.sh $(short "$OLD")"
	fi
fi
if [[ $FIRST_RUN -eq 1 ]]; then
	echo
	echo "First start: the admin login is printed once in the logs:"
	docker compose logs app 2>/dev/null | grep -A3 "Admin username" || echo "  (not found; run: docker compose logs app | grep -A3 'Admin username')"
fi

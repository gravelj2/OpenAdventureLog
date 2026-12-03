#!/usr/bin/env bash
# Go back to an earlier deployed version when no database migration happened in between.
# It reuses the image deploy.sh kept for that commit, so it takes seconds and needs no rebuild.
#
#   deploy/rollback.sh <commit>     e.g. deploy/rollback.sh 8f654859c1a2
#
# If migrations changed in between, it refuses and points you to deploy/restore.sh.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -eq 1 ]] || die "Usage: deploy/rollback.sh <commit>   (see backups/deploy-history.log)"

require_tools
take_lock
require_setup
require_clean_main

TARGET="$(git rev-parse --verify --quiet "$1^{commit}")" || die "Unknown commit: $1"
CURRENT="$(git rev-parse HEAD)"
[[ "$TARGET" != "$CURRENT" ]] || die "$(short "$TARGET") is already checked out."

if ! docker image inspect "$IMAGE:$(short "$TARGET")" >/dev/null 2>&1; then
	echo "Kept images:"
	docker image ls "$IMAGE" --format '  {{.Tag}}  {{.CreatedSince}}'
	die "No image is kept for $(short "$TARGET")."
fi

MIGRATIONS="$(migrations_between "$TARGET" "$CURRENT")"
if [[ -n "$MIGRATIONS" ]]; then
	printf '  %s\n' $MIGRATIONS
	die "Database migrations changed between these versions, so the old code cannot run on the
current database. Restore the backup taken before the upgrade instead:
  ls backups/      then      deploy/restore.sh backups/<folder>"
fi

echo "Rolling back from $(short "$CURRENT") to $(short "$TARGET"). These commits will be undone:"
git log --oneline --no-decorate "$TARGET..$CURRENT" | sed 's/^/  /'
ask "Roll back?" || die "Cancelled. Nothing changed."

git reset --hard --quiet "$TARGET"
docker tag "$IMAGE:$(short "$TARGET")" "$IMAGE:current"
if ! wait_healthy; then
	record "ROLLBACK FAILED $(short "$CURRENT") -> $(short "$TARGET")"
	die "The rollback did not come up healthy."
fi
record "ROLLBACK $(short "$CURRENT") -> $(short "$TARGET")"

say "Rolled back to $(short "$TARGET")"
echo "The next deploy.sh run will offer the undone commits again, so fix or revert them on GitHub first."

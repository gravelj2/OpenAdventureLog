#!/bin/bash
# Merge an upstream AdventureLog release into this fork on a sync branch.
#
# Usage: scripts/fork-sync.sh <upstream-tag> [--regen]
#
# What it does:
#   1. Fetches upstream, creates sync/<tag> from main and merges the tag.
#   2. Resolves the predictable conflicts:
#        - files the fork deleted and upstream changed: keep them deleted;
#        - generated files (OpenAPI schema, frontend API types): take upstream's copy,
#          to be regenerated from the merged code.
#      git rerere (enable with `git config rerere.enabled true`) replays any
#      resolution recorded on an earlier merge.
#   3. Lists the conflicts left for a person to resolve, or prints the checklist.
#   --regen also regenerates the schema and API types and checks migrations, which
#   needs the backend environment (PostGIS reachable, requirements-dev installed) and pnpm.
set -euo pipefail

usage() {
	echo "Usage: $0 <upstream-tag> [--regen]" >&2
	exit 1
}

[[ $# -ge 1 ]] || usage
TAG="$1"
REGEN="false"
[[ "${2:-}" == "--regen" ]] && REGEN="true"

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

SCHEMA="backend/server/openapi/schema.yaml"
API_TYPES="frontend/src/lib/api/schema.d.ts"
GENERATED=("$SCHEMA" "$API_TYPES")

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
	echo "ERROR: commit or stash your changes first." >&2
	exit 1
fi

if ! git remote get-url upstream >/dev/null 2>&1; then
	echo "ERROR: no 'upstream' remote. Add it with:" >&2
	echo "  git remote add upstream https://github.com/seanmorley15/AdventureLog.git" >&2
	exit 1
fi

echo "Fetching upstream..."
git fetch upstream --tags
git fetch upstream main
git branch -f upstream-main upstream/main >/dev/null 2>&1 || true

if ! git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
	echo "ERROR: upstream tag '$TAG' not found." >&2
	exit 1
fi

BRANCH="sync/$TAG"
if git rev-parse -q --verify "refs/heads/$BRANCH" >/dev/null; then
	echo "ERROR: branch $BRANCH already exists. Delete it or finish that sync first." >&2
	exit 1
fi

git switch -c "$BRANCH" main

echo "Merging $TAG..."
if git merge --no-ff --no-edit -m "fork: merge upstream $TAG" "refs/tags/$TAG"; then
	echo "Merged without conflicts."
else
	echo "Resolving predictable conflicts..."
	while IFS= read -r line; do
		status="${line:0:2}"
		path="${line:3}"
		case "$status" in
			DU)
				# Deleted by the fork, modified upstream: keep it deleted.
				git rm -q -- "$path"
				echo "  kept deleted: $path"
				;;
			*)
				for generated in "${GENERATED[@]}"; do
					if [[ "$path" == "$generated" ]]; then
						git checkout --theirs -- "$path"
						git add -- "$path"
						echo "  took upstream, regenerate later: $path"
					fi
				done
				;;
		esac
	done < <(git status --porcelain | grep -E '^(DD|AU|UD|UA|DU|AA|UU) ' || true)

	REMAINING="$(git diff --name-only --diff-filter=U)"
	if [[ -n "$REMAINING" ]]; then
		echo
		echo "Conflicts left to resolve by hand:"
		echo "$REMAINING" | sed 's/^/  /'
		echo
		echo "Resolve them, 'git add' each file, then run 'git commit --no-edit'."
		echo "Afterwards regenerate the generated files and run the checks below."
		exit 2
	fi
	git commit --no-edit
fi

if [[ "$REGEN" == "true" ]]; then
	echo "Regenerating generated files and checking migrations..."
	(
		cd backend/server
		python manage.py makemigrations --check --dry-run \
			|| echo "Migration check failed: if upstream added a migration, run 'python manage.py makemigrations --merge'."
		python manage.py spectacular --file openapi/schema.yaml --validate --fail-on-warn
	)
	(cd frontend && pnpm run api:types)
	if [[ -n "$(git status --porcelain -- "${GENERATED[@]}")" ]]; then
		git add -- "${GENERATED[@]}"
		git commit -m "fork: regenerate API schema and types after $TAG"
	fi
fi

cat <<EOF

Next steps on $BRANCH:
  - Regenerate (if not done with --regen): in backend/server
      python manage.py spectacular --file openapi/schema.yaml --validate --fail-on-warn
    and in frontend
      pnpm run api:types
  - Migrations: python manage.py makemigrations --check --dry-run
      (two leaf migrations after a merge: python manage.py makemigrations --merge)
  - Push $BRANCH and let CI run the backend and frontend tests.
  - When green, merge $BRANCH into main, then update the server (backup first).
EOF

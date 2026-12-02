# OpenAdventureLog

A personal fork of [AdventureLog](https://github.com/seanmorley15/AdventureLog) by Sean Morley, licensed under the GNU GPL v3 like the original (see `LICENSE`). It is run privately for a handful of users and is not distributed. Please report bugs in upstream code upstream, not here.

Forked from upstream `v0.14.0` (tag `fork-base`).

## What is different

The fork's direction:

- **Open-source integrations only.** Google (maps, places, geocoding, photos), Strava and the Garmin attribution helper are removed. Immich, Wanderer and Endurain stay.
- **OpenStreetMap first.** OSM is the only place and geocoding source, used within the Nominatim and Overpass usage policies (explicit search, identifying User-Agent, rate limited). Planned: improve OSM directly from the app (notes, tag edits, new places) through the user's own OSM account.
- **Map links open the user's own map app** (`geo:` links and the system share sheet) instead of Google or Apple Maps.
- **Visits and trip costs.** Visits get a title so one place can hold many events; a trip placement carries a title and one cost; trip totals come from placements, lodging and transportation.

`git log upstream/main..main` lists every change; fork commits start with `fork:`.

## What no longer applies

Upstream's documentation site (`documentation/`), installer (`install_adventurelog.sh`, `scripts/install/`), Kubernetes manifests (`k8s/`), extra compose files and translations other than English are left exactly as upstream ships them, so they keep merging cleanly. Where they mention Google, Strava or Garmin, those parts do not apply to this fork.

## Tracking upstream

- `upstream-main` mirrors `upstream/main` and is never committed to.
- Upstream releases (tags) are merged into `main` with `scripts/fork-sync.sh <tag>`. It handles the predictable conflicts and lists the rest.
- `git rerere` is enabled locally so a conflict resolved once is replayed on later merges.
- Fork changes follow merge-friendly rules: delete or add whole files rather than reshape shared ones, keep edits to frequently changed frontend files small, never reformat untouched code, and only additive migrations on top of upstream's.
- Generated files (`backend/server/openapi/schema.yaml`, `frontend/src/lib/api/schema.d.ts`) are never hand-merged: take upstream's, then regenerate.
- Dependency and security bumps come through Dependabot (`.github/dependabot.yml`, inherited from upstream).

## CI on this fork

Keep: `backend-test.yml`, `frontend-test.yml`, `compose-smoke-test.yml`, `trivy_security_scans.yml`, and optionally `frontend-e2e.yml`.
Disabled in the GitHub Actions UI (not deleted, so the files keep merging): the image builds (`images-*.yml`, `_build-image*.yml`, which need upstream's Docker Hub secrets), `adventurelog-bot.yml`, `sync-project-status.yml` and `installer-smoke-test.yml`.

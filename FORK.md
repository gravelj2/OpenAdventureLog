# OpenAdventureLog

A personal fork of [AdventureLog](https://github.com/seanmorley15/AdventureLog) by Sean Morley, licensed under the GNU GPL v3 like the original (see `LICENSE`). It is run privately for a handful of users and is not distributed. Please report bugs in upstream code upstream, not here.

Forked from upstream `v0.14.0` (tag `fork-base`).

## What is different

The fork's direction:

- **Open-source integrations only.** Google (maps, places, geocoding, photos), Strava and the Garmin attribution helper are removed. Immich, Wanderer and Endurain stay.
- **No billing.** Upstream's Stripe subscriptions for hosted servers (the `billing` and `cloud` apps, the `/subscribe` page, `CLOUD_MODE` and the `STRIPE_*` settings) are removed. Migration `users/0020` drops the leftover billing tables. Every account has full access.
- **OpenStreetMap first.** OSM is the only place and geocoding source, used within the Nominatim and Overpass usage policies (explicit search, identifying User-Agent, rate limited). Users can also improve OSM from a place's page through their own OSM account: report a problem (an OSM note), fix a place's details (name, hours, website, phone and a few more, with a before/after review and a comment they write), and add a missing place after a check of what is already mapped nearby. See *OpenStreetMap contributions* below.
- **Map links open the user's own map app** (`geo:` links and the system share sheet) instead of Google or Apple Maps.
- **Visits and trip costs.** Visits get a title so one place can hold many events; a trip placement carries a title and one cost; trip totals come from placements, lodging and transportation.

`git log upstream/main..main` lists every change; fork commits start with `fork:`.

## OpenStreetMap contributions

Off until the server has an OSM app:

1. On openstreetmap.org, under *My Settings > OAuth 2 applications*, register an application. Redirect URI: `<your address>/settings/integrations/osm/callback` (the settings page shows the exact value). Permissions: *Read user preferences*, *Modify the map* and *Modify notes* (`read_prefs`, `write_api`, `write_notes`). It can be a public (non-confidential) app: the server uses PKCE.
2. Set `OSM_OAUTH_CLIENT_ID` (and `OSM_OAUTH_CLIENT_SECRET` only for a confidential app) in the server's `.env` and restart.
3. Each user connects their own account under *Settings > Integrations*.

To try it without touching the real map, register a separate app on `https://master.apis.dev.openstreetmap.org` (a separate account there too) and also set `OSM_URL=https://master.apis.dev.openstreetmap.org`. The UI then shows a *Sandbox* badge. Switching between the sandbox and the real site asks users to reconnect.

Kept deliberately manual: one element per save, a comment the user types, a review of every change, a fixed set of editable tags, a fresh read of the element right before saving (a newer version is refused, never overwritten), and nothing from the user's own notes, ratings or photos is ever sent. Tokens are stored encrypted with a key from the environment (`OSM_TOKEN_KEY`, else derived from `SECRET_KEY`; changing it means users reconnect).

## What no longer applies

Upstream's documentation site (`documentation/`), installer (`install_adventurelog.sh`, `scripts/install/`), Kubernetes manifests (`k8s/`), extra compose files and translations other than English are left exactly as upstream ships them, so they keep merging cleanly. Where they mention Google, Strava, Garmin, Stripe or cloud mode, those parts do not apply to this fork.

## Tracking upstream

- `upstream-main` mirrors `upstream/main` and is never committed to.
- Upstream releases (tags) are merged into `main` with `scripts/fork-sync.sh <tag>`. It handles the predictable conflicts and lists the rest.
- `git rerere` is enabled locally so a conflict resolved once is replayed on later merges.
- Fork changes follow merge-friendly rules: delete or add whole files rather than reshape shared ones, keep edits to frequently changed frontend files small, never reformat untouched code, and only additive migrations on top of upstream's.
- Generated files (`backend/server/openapi/schema.yaml`, `frontend/src/lib/api/schema.d.ts`) are never hand-merged: take upstream's, then regenerate.
- Applied ahead of upstream: seanmorley15/AdventureLog#1417 (the trip page on phones), as its author's three `fix(collections)` commits. If upstream merges it, take upstream's version in the conflict.
- Dependency and security bumps come through Dependabot (`.github/dependabot.yml`, inherited from upstream).

## CI on this fork

Keep: `backend-test.yml`, `frontend-test.yml`, `compose-smoke-test.yml`, `trivy_security_scans.yml`, and optionally `frontend-e2e.yml`.
Disabled in the GitHub Actions UI (not deleted, so the files keep merging): the image builds (`images-*.yml`, `_build-image*.yml`, which need upstream's Docker Hub secrets), `adventurelog-bot.yml`, `sync-project-status.yml` and `installer-smoke-test.yml`.

# Deploying OpenAdventureLog

This is the runbook for the fork's own server. Everything happens on the server, as your normal
user, in the checkout folder (`/opt/openadventurelog` below). Nothing deploys automatically: you
run `deploy/deploy.sh` when you want a new version live.

| Script | When |
| --- | --- |
| `deploy/deploy.sh` | First install, and every update after it |
| `deploy/rollback.sh <commit>` | Undo a release that did **not** change the database (seconds) |
| `deploy/restore.sh backups/<folder>` | Undo a release that **did** change the database |
| `deploy/import-adventurelog.sh` | Once: move data from an existing AdventureLog on the same host |
| `deploy/backup.sh` | Nightly (systemd timer or cron): back up and copy to the NAS |

Only one of these runs at a time; a second one started meanwhile refuses with a message.

## How it fits together

```
/opt/openadventurelog/                  a clone of this repo, always matching GitHub's main
├── docker-compose.yml                  from the repo (upstream's file, unchanged)
├── docker-compose.override.yml         server only, gitignored: build from source, names, tsdproxy labels
├── .env                                server only, gitignored, chmod 600: passwords and SITE_URL
├── backups/                            server only, gitignored: one folder per deploy + deploy-history.log
└── deploy/                             these scripts
```

- **Why an override file.** `docker compose` loads `docker-compose.override.yml` on top of
  `docker-compose.yml` by itself whenever no `-f` flag is given. That lets the repo keep upstream's
  compose file untouched (easy merges) while the server builds the fork instead of pulling
  upstream's published image. It also renames the containers to `openadventurelog` and
  `openadventurelog-db`, so they cannot clash with another AdventureLog on the same host.
- **Do not use `scripts/deploy.sh` or `scripts/restore.sh`.** Those upstream scripts pass `-f`,
  which skips the override and would start upstream's image. Plain `docker compose ...` commands
  in this folder are fine.
- **Images.** Each build is tagged `openadventurelog:<commit>` (first 12 characters) as well as
  `openadventurelog:current`, which is what the app container runs. The newest five are kept, which
  is what makes `rollback.sh` instant.
- **Migrations** run automatically when the app container starts.

## First install

1. Install the tools (once):

   ```bash
   sudo pacman -S --needed git curl jq openssl docker docker-compose docker-buildx
   ```

   (`docker-buildx` is optional; without it the build falls back to Docker's slower classic
   builder, which works but prints much more output.)

   Your user must be in the `docker` group (`groups` lists it). If it is not:
   `sudo usermod -aG docker $USER`, then log out and back in.

2. Clone into the empty folder:

   ```bash
   git clone https://github.com/gravelj2/OpenAdventureLog.git /opt/openadventurelog
   ```

3. Run the deploy script:

   ```bash
   /opt/openadventurelog/deploy/deploy.sh
   ```

   On the first run it asks three questions and writes `.env`:
   - **Site URL:** `https://openadventurelog.<your-tailnet>.ts.net`. It must match the address
     you open in the browser exactly, because login cookies and CSRF checks are tied to it.
   - **Host port:** defaults to `8016`, so it does not collide with another app already on `8015`.
   - **Admin email.**

   The database password is generated. Registration is turned off (invite-only); create accounts
   from the admin page. The first build takes a while. At the end the script prints the admin login,
   which is shown only once; save it in your password manager.

4. Open the site URL and log in. tsdproxy picks the container up from its labels; the first
   request can take a few seconds while it gets a certificate.

## Moving data from an existing AdventureLog (once)

If an upstream AdventureLog already runs on this host (containers `adventurelog` and
`adventurelog-db`), move its data in after the first install:

```bash
/opt/openadventurelog/deploy/import-adventurelog.sh
```

Pass the old container names if they differ: `import-adventurelog.sh <app> <db>`. The script:

1. Checks the old database can run on this code. It stops if the old image was newer than the fork
   (its schema has migrations the fork lacks); merge upstream into the fork and deploy first.
2. Shows the old data's main counts and asks to confirm.
3. Stops the old app container so nothing changes mid-copy. The old database keeps running, and
   nothing in the old stack is modified or deleted.
4. Backs up this instance, then replaces its database and uploads with the old ones. The uploads
   include the app's signing key (`.secret_key`), so existing sessions and API keys keep working.
5. Starts the app, which applies the fork's own migrations, and prints old and new counts side by
   side.

Afterwards, log in with your old accounts; the admin made on first install is gone. To undo, run
the `deploy/restore.sh ... --with-media` line it prints, and `docker start adventurelog` brings
the old app back. Once you are happy, remove the old stack yourself (`docker compose down` in its
folder; add `-v` only when you are sure, because that deletes its data).

## Every deploy

```bash
/opt/openadventurelog/deploy/deploy.sh
```

What it does, in order, stopping at the first problem:

1. Refuses if the checkout is not on `main` or has local edits.
2. Fetches `main` and lists the new commits. If any database migrations are included it says so,
   because those can only be undone with a backup restore.
3. Checks GitHub CI for the new commit through GitHub's public API (no token). It refuses if any
   check failed or is still running. Docs-only commits can have no CI results; then check the
   Actions tab yourself and re-run with `--skip-ci`.
4. Asks you to confirm.
5. Backs up to `backups/<date>-<time>-<commit running before>/`: `.env`, `database.sql` and
   `media.tar.gz`.
6. Fast-forwards the checkout and builds the image. If the build fails, the checkout goes back
   and the running app is never touched.
7. Restarts and waits up to 5 minutes for the health check. On failure it prints the app logs and
   the command that undoes the deploy.
8. Appends a line to `backups/deploy-history.log` and prints how to undo this deploy.

Options: `--rebuild` rebuilds and restarts with no new commits (for example after changing `.env`
or the override). `--skip-ci` skips step 3.

## Scheduled backups to the NAS

`deploy/backup.sh` takes the same backup a deploy takes (database, uploads with the signing key,
and `.env`), copies it to a folder on the NAS, checks the copy matches, and prunes old backups on
both sides.

**Set it up once:**

1. Create the destination folder on the mounted share (use your share's path):

   ```bash
   mkdir /mnt/<share>/openadventurelog
   ```

   The script never creates this folder. If the share is not mounted, the folder is missing and the
   backup fails, so it cannot quietly fill the local disk with "NAS" copies.

2. Add the settings to `.env`:

   ```bash
   BACKUP_COPY_DIR=/mnt/<share>/openadventurelog
   BACKUP_KEEP_LOCAL=7     # folders kept in backups/ on the server (deploy backups count too)
   BACKUP_KEEP_COPY=30     # folders kept on the NAS
   ```

3. Run it once by hand and check that a folder appears on the NAS:

   ```bash
   /opt/openadventurelog/deploy/backup.sh
   ```

4. Schedule it nightly. Use whichever your server already uses for other jobs
   (`systemctl list-timers` shows systemd timers, `crontab -l` shows cron jobs).

   **systemd timer** (native on Arch, no extra package). The part after `@` is the user the backup
   runs as:

   ```bash
   sudo cp /opt/openadventurelog/deploy/systemd/openadventurelog-backup@.* /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now openadventurelog-backup@$USER.timer
   ```

   Check it: `systemctl list-timers openadventurelog-backup@*` shows the next run;
   `sudo systemctl start openadventurelog-backup@$USER.service` runs one now; and
   `journalctl -u openadventurelog-backup@$USER -n 40` shows the output. A failed run shows up in
   `systemctl --failed`. If you change the unit files, copy them again and run `daemon-reload`.

   **cron** (needs the `cronie` package). Run `crontab -e` as your normal user, not root, and add:

   ```
   30 3 * * * /opt/openadventurelog/deploy/backup.sh >>/opt/openadventurelog/backups/backup.log 2>&1
   ```

Each run adds a `BACKUP` line to `backups/deploy-history.log`; its output goes to the journal
(systemd) or `backups/backup.log` (cron). It exits non-zero on any failure (share not mounted,
database down, copy mismatch), and the output says why. The NAS copy includes `.env`, which holds the database password, so keep that share
private.

**Restoring from the NAS** (for example after losing the server's disk):

1. Clone the repo into `/opt/openadventurelog` (see First install).
2. Copy the backup's `.env` into place, so the new install keeps your settings:
   `cp /mnt/<share>/openadventurelog/<folder>/.env /opt/openadventurelog/`
3. Run `deploy/deploy.sh`. It sees the existing `.env` and starts an empty instance.
4. Copy the backup folder in, then restore it:

   ```bash
   cp -r /mnt/<share>/openadventurelog/<folder> /opt/openadventurelog/backups/
   /opt/openadventurelog/deploy/restore.sh backups/<folder> --with-media
   ```

   This sets the code back to the commit the backup was taken on. Run `deploy/deploy.sh` afterwards
   to move forward to the current version again.

## Undoing a deploy

The summary at the end of each deploy prints the right command. Older entries are in
`backups/deploy-history.log`.

**No migration in between:** `deploy/rollback.sh <previous commit>`. It switches the container
back to the image kept for that commit. It refuses if migrations changed in between.

**The release changed the database:** `deploy/restore.sh backups/<folder>`. It sets the code back to
the commit the backup was taken on, recreates the database from the dump and starts the app. Add
`--with-media` to also replace uploaded files (rarely needed; deploys do not change them). Anything
written to the site after the backup is lost.

After either one, the next `deploy.sh` offers the same commits again, so fix or revert them on GitHub
first.

## Everyday commands

Run these in `/opt/openadventurelog`:

```bash
docker compose ps                     # status and health
docker compose logs -f app            # follow the app logs
docker compose restart app            # restart without rebuilding
tail backups/deploy-history.log       # what was deployed when
docker image ls openadventurelog      # kept images
docker builder prune                  # reclaim build cache if the disk fills up
```

`backups/` grows by one folder per deploy. Delete old folders when you no longer need them; they
are not a replacement for the off-server backups (restic to the NAS).

## Troubleshooting

- **Login fails or "CSRF verification failed".** `SITE_URL` in `.env` must match the browser
  address exactly (scheme and host, no trailing slash). Fix it, then run `deploy/deploy.sh --rebuild`.
- **tsdproxy does not serve the site.** `openadventurelog` is a new device on the tailnet, so
  tsdproxy must log it in with its Tailscale auth key. An expired or single-use key fails quietly,
  while proxies that are already logged in keep working. Check the key in the Tailscale admin
  console first. Then check the labels with
  `docker inspect openadventurelog --format '{{json .Config.Labels}}'`. Label edits only take
  effect after `docker compose up -d`; `restart` keeps the old labels.
- **"Cannot talk to Docker".** Start it with `sudo systemctl enable --now docker`, or add your user
  to the `docker` group.

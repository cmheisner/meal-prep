# Architecture

## Why this shape

- **Data stays on the home PC.** SQLite file plus a photos folder, nightly copies in Google Drive.
- **The site is static on GitHub Pages**, so it costs nothing and needs no server of its own. The
  repo is public (free Pages), so it must never contain data, the API key, or `.env`
  (see `.gitignore`).
- **Same remote-access pattern as SmartCamper:** FastAPI + `X-API-Key` + cloudflared quick tunnel
  + tunnel URL published to a Gist. Tailscale was considered, but a page on github.io (HTTPS)
  can't call a plain `http://100.x` Tailscale address (browsers block mixed content), and every
  phone would need the Tailscale app.
- **Phone app = installable web app (PWA)** rather than a Kotlin APK. One codebase for phone and
  PC, updates on `git push`. A native Android app could reuse the same API later.

## Server (`server/app.py`)

FastAPI, stdlib `sqlite3`, WAL mode. Every write bumps `meta.version`; clients poll
`GET /api/version` every 5 s and re-render when it changes (skipped while an editor or dialog is
open). CORS allows `ALLOWED_ORIGINS` only.

Tables: `profiles`, `weight_log`, `recipes`, `ingredients` (qty text, unit, item, prep, section,
`is_alt` for "OR" substitutes), `steps`, `photos`, `grocery`, `diary`, `plan`, `foods` (calorie
reference table), `notes`.

Health stats (`compute_stats`): Mifflin-St Jeor BMR × activity factor = maintenance; ± 500 kcal
per lb/week of goal pace; floor 1200 (female) / 1500 (male). Protein 0.8 g per lb of goal weight,
fat 30 %, carbs the rest. Per-meal split 25/30/35/10 %. Suggested portion = meal budget ÷ recipe
kcal per serving, rounded down to ¼ so it stays within the budget.

## Backup (`server/backup.py`)

Nightly task. SQLite online backup to `BACKUP_DIR\db` (local, newest `KEEP_BACKUPS` kept), then
rclone uploads it to `RCLONE_REMOTE` (`gdrive-mealprep:` = `gdrive:Meal Prep Backups`) and copies
new photos. Same method as the emusync repo: rclone with the user's own OAuth client, an alias
remote for one folder, config in `%APPDATA%\rclone\rclone.conf` (never in the repo). Drive for
desktop is not used. Log in `data\backup.log`; non-zero exit when an upload fails.

## Web (`web/`)

Single `app.js`, hash routes (`#/today`, `#/recipes`, `#/recipe/12`, `#/recipe/12/edit`,
`#/grocery`, `#/plan`, `#/diary`, `#/health`, `#/photos`, `#/notes`, `#/settings`).
Settings in `localStorage` (`mp.*`). Invite links (`#setup=<base64url {gist,key,base}>`, made in
Settings → Invite someone) store the connection and open `#/join`, where the person creates or
picks a profile; any connected device with no `mp.profileId` is sent there once. GET responses are cached in `localStorage` so the last copy
shows when the PC is off. On a network failure the app re-reads the Gist (GitHub API, not the CDN
raw URL, which caches for minutes) and retries once. Photos are fetched with the key and shown as
blob URLs. Ingredient quantities scale by parsing numbers/fractions in the qty text.

Bottom tab bar under 900 px, sidebar above. Dark mode follows the system.

## Tests

No test suite yet. What was run: every endpoint with `curl`, the sheet import twice (second run
adds nothing), `backup.py` restore check, and a jsdom run of every route plus scale → grocery,
log-a-recipe and week → grocery flows with zero console errors.

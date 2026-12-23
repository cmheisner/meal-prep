# PC setup: prompt for a Claude agent

Copy everything below the line into Claude Code (or another coding agent) running on the
Windows PC that will host the Meal Prep server. It is written so the agent can do the whole
setup and only stop for the few things that need you.

---

You are setting up the server side of my Meal Prep website on this Windows PC. Do all of it
yourself, and stop only for the items marked **ASK ME**. Work in PowerShell.

## What this is

- The website is a static app on GitHub Pages: https://cmheisner.github.io/meal-prep/
  (repo `cmheisner/meal-prep`). It holds no data.
- This PC holds the data: a FastAPI + SQLite server (`server/app.py`) on port **8770**.
  Every request needs the `X-API-Key` header.
- The PC is reached from anywhere through a **cloudflared quick tunnel**. The tunnel's random
  `https://*.trycloudflare.com` URL changes on every restart. `scripts/windows/tunnel.ps1` writes
  the current URL into a file named `mealprep-url.txt` in a secret GitHub Gist. The website
  reads that Gist to find the server.
- `server/backup.py` backs up the database and photos every night and uploads them to Google Drive
  with rclone (same method as my emusync repo). Google Drive for desktop is **not** used.
- This PC also runs my **SmartCamper** server: port 5000, cloudflared metrics on 20242, ngrok, and
  scheduled task `SmartCamperAPI`. **Do not touch any of that.** Meal Prep uses 8770 and metrics
  port 20243 so the two don't collide.

Read `README.md`, `docs/architecture.md` and `docs/setup.md` in the repo before starting.

## Rules

- Never commit or print in full: `.env`, the API key, the GitHub token, or anything in `data\`.
  The repo is **public**. When you show me the key, show it once in your final report only.
- Don't change code unless something is actually broken. If you must, keep the fix small, add an
  entry to `docs/changelog.md`, commit, and push to `main`.
- If a step fails, read the logs (`data\server.log`, `data\tunnel.log`, `data\cloudflared.log`)
  and fix the cause. Don't just retry.

## Steps

### 1. Prerequisites
- Check for `git`, `python` (3.10 or newer, on PATH; `python --version`), `winget`, and `gh`.
  Install missing ones with winget: `Git.Git`, `Python.Python.3.12`, `GitHub.cli`.
- `gh auth status`. If logged out, **ASK ME** to run `gh auth login`.

### 2. Get the code
- Clone next to SmartCamper: `git clone https://github.com/cmheisner/meal-prep "$HOME\Documents\MyGitHubRepo\meal-prep"`
  (if it already exists: `git pull`). Work from that folder from now on.

### 3. Gist for the tunnel URL
- Create a secret gist: write a temp file `mealprep-url.txt` containing `pending`, then run
  `gh gist create mealprep-url.txt --desc "Meal Prep server URL"` (secret is the default).
  Keep the gist URL; its id is the last part of the URL.
- The tunnel script needs a GitHub token that can edit gists. **ASK ME** to create one:
  GitHub → Settings → Developer settings → Personal access tokens (classic) → scope **gist only**,
  and paste it to you. (If I say so, you may use `gh auth token` instead, if `gh auth status`
  shows the `gist` scope. It works, but that token can do much more than edit gists.)

### 4. Google Drive backup (rclone)
- Backups are uploaded with rclone, using my own Google OAuth client (the one my emusync repo uses).
  **ASK ME** for the client id and secret, or to put them in `.env` myself as `GDRIVE_CLIENT_ID` /
  `GDRIVE_CLIENT_SECRET`. Do this step after step 6 (the installer installs rclone).
- Then run `powershell -ExecutionPolicy Bypass -File scripts\windows\setup_drive.ps1`. A browser opens;
  **ASK ME** to sign in. It creates the remotes and sets `RCLONE_REMOTE` in `.env`.

### 5. Write `.env` (before running the installer, so it doesn't open Notepad)
Copy `.env.example` to `.env` and set:
- `API_KEY` = 64 random hex chars: `[guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')`
- `DEFAULT_PROFILES` — **ASK ME** for the people and their sex, as `Name:female,Name:male`
- `BACKUP_DIR` = a local folder for backup copies (optional; default `data\backups`)
- `ANTHROPIC_API_KEY` — **ASK ME** for it (Claude Console → API keys). It's for photo scanning;
  leave it empty if I don't have one yet.
- `ADMIN_PIN` — **ASK ME** for a PIN. Photo scanning only works on devices I turn on with it.
- `GIST_ID` = the id from step 3; `GIST_FILENAME=mealprep-url.txt`; `GITHUB_TOKEN` = token from step 3
- Leave `PORT=8770`, `CLOUDFLARED_METRICS_PORT=20243`, and
  `ALLOWED_ORIGINS=https://cmheisner.github.io,http://localhost:8770`

### 6. Install
- Run `powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1` from the repo folder.
  It creates a `venv`, installs packages and cloudflared, and registers and starts three
  scheduled tasks: `MealPrepAPI`, `MealPrepTunnel`, `MealPrepBackup`.
- If registering the tasks or the winget install fails with access denied, **ASK ME** to run
  that same command in an Administrator PowerShell.

### 7. Check it works
- `Invoke-RestMethod http://localhost:8770/health` returns `ok: true`.
- Within about 60 s, `data\tunnel.log` shows `published https://....trycloudflare.com to gist`,
  and `gh gist view <id> --raw` shows the same URL.
- From the public URL: `Invoke-RestMethod <tunnel-url>/api/version -Headers @{ 'X-API-Key' = '<key>' }`
  returns a version. Without the header it must return 401.
- Check CORS for the website: send an OPTIONS request to `<tunnel-url>/api/recipes` with headers
  `Origin: https://cmheisner.github.io`, `Access-Control-Request-Method: GET`, and
  `Access-Control-Request-Headers: x-api-key`. The response must include
  `access-control-allow-origin: https://cmheisner.github.io`.

### 8. Import my recipes
- Source: my Google Sheet **"Meal Prep, Juicin'! Blendin' + Food Recipes"**. If you have a Google
  Drive tool, export it as .xlsx yourself. Otherwise **ASK ME** to download it (File → Download →
  Microsoft Excel) into my Downloads folder.
- Preview first: `venv\Scripts\python importer\import_sheet.py "<xlsx>" --out data\seed.json`.
  Expect "parsed 15 recipes, 66 foods, 2 notes".
- Import: `venv\Scripts\python importer\import_sheet.py "<xlsx>" --api http://localhost:8770`
  (it reads `API_KEY` from `.env`).
  It's safe to run again; existing recipes are skipped.
- Confirm `GET /api/recipes` returns 15 recipes.

### 9. Backup
- Run `Start-ScheduledTask MealPrepBackup` (or `venv\Scripts\python server\backup.py`) and confirm
  `data\backup.log` shows `uploaded mealprep_*.db` and `rclone ls gdrive-mealprep:db` lists it.

### 10. Survive a reboot
- The tasks start at boot. If I'm OK with a reboot, **ASK ME** first, then reboot,
  and repeat step 7. Otherwise stop and start both tasks
  (`Stop-ScheduledTask`/`Start-ScheduledTask` on `MealPrepAPI` and `MealPrepTunnel`) and repeat step 7.

### 11. Final report to me
Include:
- Pass/fail for each step, and anything you had to change.
- The gist URL.
- A **one-tap setup link** for the phones. Base64-encode
  `{"gist":"<gist url>","key":"<API_KEY>"}`, replace `+` with `-` and `/` with `_`, and append it:
  `https://cmheisner.github.io/meal-prep/#setup=<encoded>`.
  Tell me it contains the key and should only be sent privately (it's how my partner's phone gets connected).
- Where the logs are, and how to restart: `Stop-ScheduledTask MealPrepAPI; Start-ScheduledTask MealPrepAPI`.

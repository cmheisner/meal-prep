# Changelog

## 2026-12-09: invite links, rclone backup

- Invite links: Settings → **Invite someone** shares a link (phone share sheet, or copy) holding
  the gist, the key and the current server address. Opening it connects in the background and
  shows a "Welcome" screen where the person only creates a profile (name, sex) or picks an
  existing one. Devices that are connected but never picked a person get that screen once.
  The welcome screen takes a pasted invite link (for links that opened inside a chat app);
  the manual fields moved under "Set up by hand". Old `#setup=` links still work.
- Backup: `backup.py` uploads to Google Drive with rclone (same method as emusync: own OAuth
  client, `gdrive` + `gdrive-mealprep` alias remotes) instead of relying on Google Drive for
  desktop. New `scripts/windows/setup_drive.ps1` creates the remotes; `install.ps1` installs
  rclone. Logs to `data\backup.log`, exits non-zero when an upload fails.

## 2026-12-09: hidden task windows

- `install.ps1`: the three scheduled tasks start through `conhost.exe --headless`. On Windows 11,
  Windows Terminal ignored `-WindowStyle Hidden`, so the API and tunnel each left an empty window
  open (closing one stopped that task).

## 2026-12-09: PC setup prompt

- `docs/pc-setup-agent-prompt.md`: a copy-paste prompt for a Claude agent on the Windows PC to do
  the whole server, tunnel, backup and recipe-import setup.

## 2026-12-09: first version

- FastAPI + SQLite server: recipes, ingredients, steps, grocery list (aisle guessing, merges
  duplicates), meal plan, food diary, profiles with calorie/macro/portion targets, weight log,
  photos, notes, food calorie reference, change counter for live sync, JSON export.
- Web app for phone and PC (PWA): Today, Recipes (editor, scaling, portions), Grocery, Plan,
  Diary (30-day chart), Health, Photos, Ideas & notes, Settings (Gist + key, one-tap setup link).
- Importer for the "Meal Prep, Juicin'! Blendin' + Food Recipes" sheet: 15 recipes, 66 reference
  foods, smoothie guide, juice colour guide, quick meal ideas.
- Windows: install.ps1 (scheduled tasks), tunnel.ps1 (cloudflared quick tunnel → Gist),
  backup.py (nightly to Google Drive, keeps 30).
- API runs from a venv with output in data\server.log (SmartCamper's wrapper pattern); API key is
  64 random hex chars; Gist lookups back off up to 10 min and fall back to the raw URL when the
  GitHub API rate-limits.
- GitHub Actions workflow publishes web/ to GitHub Pages.

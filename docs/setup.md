# Setup

Prefer to hand this off? Paste [pc-setup-agent-prompt.md](pc-setup-agent-prompt.md) into Claude Code
on the PC and it does sections 1 and 2 for you.

## 1. The PC (once)

1. Install Python 3.10+ (python.org, tick "Add to PATH") and Git.
2. Clone the repo, e.g. `git clone https://github.com/cmheisner/meal-prep C:\Users\<you>\Documents\MyGitHubRepo\meal-prep`.
3. Make the Gist the site reads the server address from:
   - Go to https://gist.github.com, create a **secret** gist with one file named `mealprep-url.txt`
     containing `pending`. Copy the gist id from its URL (the long hex part).
   - Make a token: GitHub → Settings → Developer settings → Personal access tokens (classic) →
     scope **gist** only. (SmartCamper's existing token works too if it has the gist scope.)
4. In an **admin** PowerShell in the repo folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
   ```
   It creates a `venv`, installs the Python packages and cloudflared, creates `.env` with a random `API_KEY`, and opens
   it in Notepad. Fill in `GIST_ID`, `GITHUB_TOKEN` and `DEFAULT_PROFILES` (e.g. `Alex:female,Jordan:male`).
   Then it installs cloudflared and rclone, and registers and starts the `MealPrepAPI`,
   `MealPrepTunnel` and `MealPrepBackup` tasks.
5. Google Drive backup (rclone, the same method as the emusync repo; no Drive for desktop needed):
   put your Google OAuth client (Google Cloud → Credentials → Desktop client, app published
   "In production") in `.env` as `GDRIVE_CLIENT_ID` / `GDRIVE_CLIENT_SECRET`, then run
   `powershell -ExecutionPolicy Bypass -File scripts\windows\setup_drive.ps1` and sign in when the
   browser opens. It creates the rclone remotes `gdrive` and `gdrive-mealprep` (→ `My Drive\Meal Prep Backups`)
   in `%APPDATA%\rclone\rclone.conf` and sets `RCLONE_REMOTE` in `.env`.
   The server and tunnel start when the PC boots, with no sign-in needed. To have the PC turn
   itself back on after a power cut, set the BIOS option **Restore on AC power loss** to **Power On**.
6. Check: http://localhost:8770/app/ opens the site straight from the PC, and `data\tunnel.log`
   shows `published https://....trycloudflare.com to gist` within about 30 seconds.

## 2. Import the recipe sheet (once)

In Google Sheets open "Meal Prep, Juicin'! Blendin' + Food Recipes" → File → Download →
Microsoft Excel. Then on the PC:

```powershell
venv\Scripts\python importer\import_sheet.py "$HOME\Downloads\Meal Prep, Juicin'! Blendin' + Food Recipes.xlsx" --out data\seed.json
venv\Scripts\python importer\import_sheet.py "$HOME\Downloads\Meal Prep, Juicin'! Blendin' + Food Recipes.xlsx" --api http://localhost:8770 --key <API_KEY from .env>
```

The first command only previews into `data\seed.json`. Running the import again skips recipes
that already exist. The "my dimensions" tab is skipped.

## 2b. Photo scanning (optional)

Fridge → **Snap** and **Snap a meal** (Today, Diary) send the photo to Claude to see what's in it.
Get an API key at https://platform.claude.com → API keys (set a monthly spend limit there if you
like; it's about a tenth of a cent per photo with Claude Haiku 5.5). Then on the PC:

```powershell
git pull
venv\Scripts\pip install -r server\requirements.txt
notepad .env   # add ANTHROPIC_API_KEY=sk-ant-...  and  ADMIN_PIN=<a PIN only you know>
Stop-ScheduledTask MealPrepAPI; Start-ScheduledTask MealPrepAPI
```

Scanning is **off on every device** until you turn it on, so nobody else spends your Claude credit:
- Your own phone: Settings → Photo scanning → **Turn on for this device**, type the PIN.
- Someone else: tick **Let them use photo scanning** before sharing their invite link (asks for the PIN),
  or take their phone and use Turn on for this device.
- Settings → Photo scanning → **Manage devices** (PIN) lists each device with its photo count and
  last use; **Turn off** stops it straight away.

The Snap buttons only show on devices that are turned on.

## 3. Phones and other computers

1. On a device that's already connected: Settings → **Invite someone** → **Share invite link**
   (or Copy). Send it privately; it contains the API key. For someone outside your household (say a tester), tick
   **For someone outside your household** first: that link holds a one-time code instead of the key. They make an account
   with it and pick **Start my own**. From an account (email sign-in) every invite link is a code link.
2. The new person opens the link. It connects in the background and asks only for a name and
   sex to make their profile (or lets them pick an existing one).
3. Chrome menu → **Add to Home screen** makes it open like an app. If the link opened inside a chat
   app's own browser, open the site in Chrome and paste the link into **Got an invite link?**.
4. By hand instead: open https://cmheisner.github.io/meal-prep/ → **Set up by hand**, paste the gist
   link (`https://gist.github.com/cmheisner/<id>`) and the API key.

## Day to day

| Task | How |
|---|---|
| Server log | `Get-Content data\server.log -Tail 30` |
| Restart the server | `Stop-ScheduledTask MealPrepAPI; Start-ScheduledTask MealPrepAPI` |
| See the current public URL | `Get-Content data\tunnel.log -Tail 3` or http://localhost:8770/tunnel-url (on the PC or the home network only) |
| Update after a code change | `git pull`, then restart MealPrepAPI (the website itself updates on push) |
| Backup log | `Get-Content data\backup.log -Tail 20` (Drive copies: `rclone ls gdrive-mealprep:db`) |
| Restore a backup | Stop MealPrepAPI, `rclone copyto gdrive-mealprep:db/mealprep_<date>.db data\mealprep.db` (or copy one from `BACKUP_DIR\db`), start it |
| API docs | Off by default: put `API_DOCS=1` in `.env`, restart MealPrepAPI, open http://localhost:8770/docs |
| Let anyone sign up without an invite | `SIGNUP=open` in `.env`, restart MealPrepAPI (default: an invite code is needed) |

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
   it in Notepad. Fill in `GIST_ID`, `GITHUB_TOKEN`, `BACKUP_DIR` (a folder inside Google Drive,
   e.g. `G:\My Drive\Meal Prep Backups`) and `DEFAULT_PROFILES` (e.g. `Alex:female,Jordan:male`).
   Then it registers and starts the `MealPrepAPI`, `MealPrepTunnel` and `MealPrepBackup` tasks.
5. Check: http://localhost:8770/app/ opens the site straight from the PC, and `data\tunnel.log`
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

## 3. Phones and other computers

1. Open https://cmheisner.github.io/meal-prep/
2. Paste the gist link (`https://gist.github.com/cmheisner/<id>`) and the API key, tap
   **Save and connect**.
3. Chrome menu → **Add to Home screen** makes it open like an app.
4. For a second phone: Settings → **Copy setup link**, send it privately, open it there.

## Day to day

| Task | How |
|---|---|
| Server log | `Get-Content data\server.log -Tail 30` |
| Restart the server | `Stop-ScheduledTask MealPrepAPI; Start-ScheduledTask MealPrepAPI` |
| See the current public URL | `Get-Content data\tunnel.log -Tail 3` or http://localhost:8770/tunnel-url |
| Update after a code change | `git pull`, then restart MealPrepAPI (the website itself updates on push) |
| Restore a backup | Stop MealPrepAPI, copy a `mealprep_*.db` from the Drive folder to `data\mealprep.db`, start it |
| API docs | http://localhost:8770/docs |

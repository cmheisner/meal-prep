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
venv\Scripts\python importer\import_sheet.py "$HOME\Downloads\Meal Prep, Juicin'! Blendin' + Food Recipes.xlsx" --api http://localhost:8770
```

The first command only previews into `data\seed.json`. The second signs in with `API_KEY` from `.env`; once the old key is
turned off, run `venv\Scripts\python.exe tools\sign_in.py` once before it. Running the import again skips recipes
that already exist. The "my dimensions" tab is skipped.

## 2b. Photo scanning (optional)

**+** → **Snap** → **Identify it** or **Groceries** sends the photo to Claude to see what's in it.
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

Those two choices only show on devices that are turned on.

## 2c. Email (password resets and confirming an address)

Until this is set up nothing is sent: a code only lands in `data\mail.log` on the PC (kept 7 days), and you'd pass it on by hand.
An ordinary Gmail account is enough. People see its address as the sender, so you may want to make one just for this.

1. Turn on 2-Step Verification for that Google account: https://myaccount.google.com/security.
2. Make an app password at https://myaccount.google.com/apppasswords: name it "Meal Prep" and copy the 16 letters (the
   spaces don't matter). It isn't your Google password, and you can delete it there at any time.
3. In `.env` on the PC:
   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_TLS=starttls
   SMTP_USER=<the Gmail address>
   SMTP_PASSWORD=<the 16 letters>
   ```
4. Send yourself a test. It says SENT, or in plain words what is wrong; it never shows the password:
   ```powershell
   venv\Scripts\python.exe server\mailer.py you@example.com
   ```
   Look in the spam folder too, and mark it as not spam.
5. Restart MealPrepAPI.

If a message can't be sent later, the reason is in `data\mail.log`, without the code or the whole address. Gmail allows about 500
messages a day, plenty here.

## 2d. Finding stores on Google Maps (optional)

Without this, a store can still be tied to its place by pasting a link: in Google Maps, open the store, tap Share, copy the link.
With a key the app can also search for it by name.

1. At https://console.cloud.google.com make a project and turn on billing for it. Google asks for a card, but the first 10,000
   searches a month are free, and the app stops at 300 a day for everyone together, so it stays under that.
2. APIs & Services → Library → **Places API (New)** → Enable.
3. APIs & Services → Credentials → Create credentials → API key. Open the key and, under API restrictions, choose Restrict key and
   tick only **Places API (New)**, so it is no use for anything else.
4. In `.env` on the PC: `GOOGLE_MAPS_KEY=<the key>`, then restart MealPrepAPI.

The key stays on the PC: the app never sees it. To be sure of the cost, also set a budget alert under Billing → Budgets & alerts.
To turn the search off again, empty the line and restart.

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

## 4. Turning off the old key (once everyone has an email sign-in)

At first people sign in with a name and the household's key from the invite link (`API_KEY`). Anyone who has that key can get
in, so it goes off once everyone in your household has moved over. Nobody loses anything: same diary, weights, kitchen, plan and recipes.

1. In `.env`: `OPERATOR_EMAILS=<the email you will sign in with>`, and email as in 2c. Restart MealPrepAPI.
2. Each person, on their own phone: Settings → You → **Use an email sign-in**. You use the email from step 1. On their other
   devices they then sign in with that email.
3. You: Settings → You → **Confirm my email**. From then on your account is the owner's: shared foods, the starter library, households.
4. On the PC, sign its tools in (nutrition audit, importer) with your account:
   `venv\Scripts\python.exe tools\sign_in.py`
5. Ask whether it is safe. This only reads, and says YES or what is still missing:
   `venv\Scripts\python.exe tools\legacy_check.py`
   (someone in your household who never uses the app: add `--without-app 1`).
6. It says YES: put `LEGACY_AUTH=0` in `.env` and restart MealPrepAPI.

A device that still had the old sign-in now opens on the sign-in page and asks for the email. Old invite links stop working: send
new ones from Settings → Invite someone. If somebody turns out to be locked out, set `LEGACY_AUTH=1`, restart, let them do step 2, and
turn it off again.

To rehearse it on a copy of your data first (a minute or two; the copy is deleted afterwards):
`venv\Scripts\python.exe tools\legacy_off_check.py <an empty folder> --copy-of data\mealprep.db`

## Day to day

| Task | How |
|---|---|
| Server log | `Get-Content data\server.log -Tail 30` |
| Restart the server | `Stop-ScheduledTask MealPrepAPI; Start-ScheduledTask MealPrepAPI` |
| See the current public URL | `Get-Content data\tunnel.log -Tail 3` or http://localhost:8770/tunnel-url (on the PC or the home network only) |
| Update after a code change | `git pull`, then restart MealPrepAPI (the website itself updates on push) |
| Backup log | `Get-Content data\backup.log -Tail 20` (Drive copies: `rclone ls gdrive-mealprep:db`) |
| Restore a backup | Stop MealPrepAPI, `rclone copyto gdrive-mealprep:db/mealprep_<date>.db data\mealprep.db` (or copy one from `BACKUP_DIR\db`), do the row "After restoring an older database", and only then start it |
| Check the backups | `venv\Scripts\python.exe server\backup.py --check` counts what is here and on Drive and what would go; it changes nothing |
| "they stay" or "no old copy is removed" in the backup log | What is here doesn't match the copy on Drive, so nothing was removed there. Run the `--check` above. If what is here is right, run `venv\Scripts\python.exe server\backup.py --remove-anyway` once; if photos are lost, get them back (next row) |
| Get lost photos back | `rclone copy gdrive-mealprep:photos data\photos --ignore-existing`. One that was deleted in the last 30 days: `rclone lsf -R gdrive-mealprep:photos-removed` to find it, then `rclone copy gdrive-mealprep:photos-removed/<date>/<file> data\photos` (the app shows it only if the database still lists it, so a photo deleted in the app also needs the database from before) |
| After restoring an older database | Accounts deleted since then are back. Before you start MealPrepAPI again (after that a new account can get the same number): `Select-String "account \d+ deleted" data\server.log` lists them; for each one newer than the backup: `venv\Scripts\python.exe -c "from server.app import _delete_account; _delete_account(<number>)"` |
| Copies you made by hand | `data\mealprep.pre-*.db` and `data\backups\pre-*` are never deleted by themselves. Delete the ones over 30 days old: they still hold what people deleted |
| API docs | Off by default: put `API_DOCS=1` in `.env`, restart MealPrepAPI, open http://localhost:8770/docs |
| Let anyone sign up without an invite | `SIGNUP=open` in `.env`, restart MealPrepAPI (default: an invite code is needed) |

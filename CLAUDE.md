# Meal Prep: notes for Claude

- Read `docs/architecture.md` before changing anything. Add an entry to `docs/changelog.md` with each change.
- This repo is **public** (GitHub Pages on a free plan). Never commit data, `.env`, API keys, the
  recipe .xlsx/.json, or people's names/health details. Names only live in the PC's `.env`/DB.
- `web/` is served from GitHub Pages at https://cmheisner.github.io/meal-prep/ and also by the
  server at `/app/`. Use relative paths only. No build step.
- The server runs on the user's Windows PC (scheduled tasks `MealPrepAPI`, `MealPrepTunnel`,
  `MealPrepBackup`). After a server change, tell the user to `git pull` and restart `MealPrepAPI`.
- Local test: `venv\Scripts\python.exe tools\scratch_server.py <scratch folder> [port, default 8771]` starts a throwaway
  server with a made-up owner and prints the address, email and password to sign in with.
  Never test on 8770: the live API and the tunnel use it. Stop only the test server's own process.

## UI style rules

- One bar at the bottom of every sheet, in the same exact spot on all of them: **Back** left, the main action
  in the middle, **Cancel** right ("Close" when there's nothing to save). `sheet()` builds it from the sheet's
  last button row: `data-close` goes right, the last `.btn.primary` in the middle, anything else in a row above.
  Never place Back or Cancel by hand, and no ✕ in corners. Only "working..." spinners have no bar.
- A sheet opened from another one as the next step passes it on: `sheet(html, { from: s })`. Back returns to it
  exactly as it was left; Cancel, or finishing, closes them all. The phone's Back does the same as Back.
  Leave `from` out for a question on top (Remove? PIN? Rename): its Cancel only means no.
- Whatever can be tapped looks like a button: filled, with a visible edge (`.btn`, `.chip`, `.linkbtn`). A row
  that opens something ends in a round button (`GO`, `DOTS`, `PLUS`). Plain underlined text is only for links.
- A picture is changed by tapping it (small camera badge in its corner). Never a "Change photo" button.
- Taking a picture always offers both: the camera and a photo already on the phone (`pickPhoto(false)` asks; or two
  buttons side by side, as Snap has).
- The star is for recipes someone starred; the heart is a vote for a picture. New things to add go in the + menu.
- Few, plain words on screen.

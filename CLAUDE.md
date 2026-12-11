# Meal Prep: notes for Claude

- Read `docs/architecture.md` before changing anything. Add an entry to `docs/changelog.md` with each change.
- This repo is **public** (GitHub Pages on a free plan). Never commit data, `.env`, API keys, the
  recipe .xlsx/.json, or people's names/health details. Names only live in the PC's `.env`/DB.
- `web/` is served from GitHub Pages at https://cmheisner.github.io/meal-prep/ and also by the
  server at `/app/`. Use relative paths only. No build step.
- The server runs on the user's Windows PC (scheduled tasks `MealPrepAPI`, `MealPrepTunnel`,
  `MealPrepBackup`). After a server change, tell the user to `git pull` and restart `MealPrepAPI`.
- Local test: `MEALPREP_DATA_DIR=<scratch> API_KEY=x python3 -m uvicorn server.app:app --port 8771`,
  then open http://localhost:8771/app/#setup=<base64 of {"key":"x","base":"http://localhost:8771"}>.
  Never test on 8770: the live API and the tunnel use it. Stop only the test server's own process.

## UI style rules

- Every sheet/modal has a **Cancel** button (`<button class="btn" data-close>Cancel</button>`, or
  "Close" when there's nothing to save) in its bottom-right button row, left of the primary action,
  like the Edit item sheet. No ✕ icons in corners. Only sticky "working..." spinners skip it.

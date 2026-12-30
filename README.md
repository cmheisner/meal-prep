# Meal Prep

A personal meal-prep site for phone and PC: recipes, a shared grocery list, a weekly
meal plan, a food diary per person, calorie and portion targets, and photos.

- **Website:** https://cmheisner.github.io/meal-prep/ — GitHub Pages serves `web/` (static HTML/JS,
  no build step, deployed by `.github/workflows/pages.yml`). It holds no data.
- **Data:** a SQLite database and photo folder on the home Windows PC, served by a small
  FastAPI app (`server/`). It is backed up to Google Drive every night with rclone.
- **Live sync:** every open page checks for changes every 5 seconds, so a grocery item
  checked off on one phone disappears on the other.
- **Reaching the PC from anywhere:** same setup as SmartCamper. A cloudflared quick tunnel
  gives the PC a public HTTPS address, the PC writes that address into a GitHub Gist, and the
  site reads the Gist whenever the address stops working. People sign in with an email and a password.

```
Phone / PC browser  ──HTTPS──>  https://<random>.trycloudflare.com  ──>  PC: FastAPI :8770 ──> SQLite + photos
   (GitHub Pages)                       ▲                                         │
        └── reads current URL from ── GitHub Gist <── tunnel.ps1 writes it        └── backup.py ──> Google Drive
```

## Features

| Area | What it does |
|---|---|
| Recipes | Categories (breakfast, lunch, dinner, snacks, desserts, juices...), search by name or ingredient, favorites, servings scaler, step check-off, notes, source links, photos. Full editor, including pasting an ingredient list. |
| Grocery list | Add by hand or from a recipe or the whole week's plan (scaled to servings). Grouped by store aisle, duplicates merged, check off while shopping, copy as text. |
| Meal plan | Week view, add recipes to any day and meal, "fill empty dinners" from recipes not eaten lately. |
| Food diary | Per person, per day: log a recipe (with suggested portion), a food from the calorie table, or a custom entry. 30-day calorie chart. |
| Health | Age, sex, height, weight, goal and pace give daily calories (Mifflin-St Jeor), protein/carb/fat targets, a per-meal budget, BMI, and a weight trend chart. |
| Photos | Personal and professional photos, linked to recipes, captions, recipe cover. Resized on the phone before upload. |
| Ideas & notes | Meal-prep ideas and guides (the smoothie builder from the old sheet lives here) plus "haven't had in a while" suggestions. |

## Setup

PC setup is in [docs/setup.md](docs/setup.md). To have an agent do it all, paste
[docs/pc-setup-agent-prompt.md](docs/pc-setup-agent-prompt.md) into Claude Code on the PC. Short version: clone on the PC, run
`scripts\windows\install.ps1` as admin, fill in `.env`, make your account, import the recipe sheet, then open the
site on your phone, paste the Gist link under **Set up by hand** and sign in.

## Repo layout

```
server/app.py        FastAPI + SQLite API (all endpoints)
server/backup.py     nightly backup, uploaded to Google Drive with rclone
importer/            Google Sheet (.xlsx) → recipes, foods, notes
web/                 the site (index.html, app.js, app.css, PWA manifest + service worker)
scripts/windows/     install.ps1 (scheduled tasks), tunnel.ps1 (cloudflared + Gist)
docs/                setup, architecture, changelog, recipe style guide
```

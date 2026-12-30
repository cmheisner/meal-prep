# Backlog

Saved ideas, and what is left of the ones that are built. Read `architecture.md` and plan with the user before building any of them.

## 1. Cooking for more than yourself (family and guests)

**Done 2026-12-29** (`architecture.md`, Households and Made it): people without the app, invites that hand their diary over, Who ate it,
guests, leftovers. Left:

- Two people can't be merged: someone who joins as a new person instead of using their own invite doesn't get the diary kept for them.

## 2. Real user accounts

**Done**: email sign-in, the old sign-in is out of the code (2026-12-29), and a removed household's recipes and photos are
deleted, except recipes other households planned or copied. Left:

- Sharing a kitchen, grocery list or recipes works only with household 1. Before launch: make it a link between any two
  households that both accept, or drop it.

## 3. A description on every item

**Done 2026-12-29**: recipes and foods have one, imports fill it, and every recipe in the library has one. Foods are left empty
unless someone writes one. Left:

- In the kitchen and grocery sheets the note field is also called "Description": rename one of them.

## 4. Pre-release: paid setup (do in the pre-release phase)

> For now, put the "cost items" in the backlog such as server hosting, dev account, own domain. We'll do those
> when we're in the pre-release phase.

Decided (2026-12-17): the app goes on the Play Store as a free app with no ads, plus paid features. It stays a PWA,
wrapped for the store as a Trusted Web Activity (Bubblewrap or PWABuilder). Data moves from the home PC to a hosted
server (not kept only on each phone), because households share data and photo scanning needs a server-held API key.

| Item | Cost (rough) | Notes |
|---|---|---|
| LLC | State filing fee, ~$50–500, plus yearly fee | Do this first: the Play account, domain, policies and billing go in its name. Keeps the owner's home address off the store page. |
| Google Play developer account | $25 once | Organization account (needs a free D-U-N-S number for the LLC). New accounts need a closed test with 12+ testers for 14 days before going public, so start finding testers early. |
| Own domain | ~$12/year | Needed for the store wrapper (`/.well-known/assetlinks.json` must be at the domain root, which `cmheisner.github.io/meal-prep` can't do). Point it at GitHub Pages or the server. Also gives a business email for the policies. |
| Hosting | ~$5–10/month | Small VPS (Hetzner or similar) running the same FastAPI + SQLite. Litestream for continuous backup to object storage. |
| Photo storage | ~$0–2/month at first | Cloudflare R2 (no download fees). |
| TheMealDB supporter key | Not needed | Their pictures are gone; foods have icons (item 5). |
| Anthropic API | ~$0.001 per scan | Set a monthly spend cap in the Anthropic console before launch. |
| Error reporting | $0 (Sentry free tier) | |
| Policy review | $0–few hundred | Lawyer or policy-generator check of `docs/legal/`. |

Order: real accounts (item 2) first, then LLC → domain → hosting → Play account → closed test → billing (item 6).

## 5. Release: legal cleanup of the starter library and app

> Start recipe library should be mine (we'll need to clean it up so we avoid legal issues). Take care of the legal
> issues.

Decided (2026-12-17): the public starter library is the owner's library, cleaned up. Users' own recipes stay private
unless shared with their household, so there's no public user content to moderate at launch.
Drafts of the privacy policy, terms and credits are in `docs/legal/` (see its README).

What was checked (2026-12-17), and what's left:

- **Recipe text**: done 2026-12-29. The 28 recipes that came from other people or had no source are rewritten in our own words, with
  plain titles, and the copied pictures are gone. Left to do:
  - The owner puts them back in the starter library one by one ("In the starter library" on the recipe page).
  - Titles that still name a brand: rename them before the library is public.
  - The starter library ships with "source" set to the app, not to the original sites.
- **Photos**: 550 Wikimedia Commons covers all have licences that allow commercial use, credited under the
  picture. Done in code: the photo finder now skips non-commercial / no-derivative / unknown licences. Left to do:
  nothing. **Done 2026-12-23:** the owner chose Fluent Emoji icons (Microsoft, MIT) over AI pictures, which too often looked
  wrong. Every food and every recipe without a photo has an icon (`web/foodicons.js`); all TheMealDB and AI pictures are out
  of the app, and nothing is looked up on TheMealDB. The AI picture tools are in the git history (last in 85db794).
- **In the app**: Settings → About with Privacy policy, Terms and Credits; a "not medical advice" line at sign-up
  and on Health → Daily targets; "estimate, check it" on scan results; account deletion in the app and on the web
  (Play requirement).
  Built 2026-12-21: Settings → About (the line and the three links, to the drafts on GitHub until the app has its
  own domain) and the line at sign-up with Privacy and Terms. Already there: "A guide, not medical advice" on Daily
  targets and "Amounts are estimates from the photo" on scan results. Built 2026-12-22: account deletion in the app
  (Settings → You → Delete my account). Built 2026-12-29: `delete-account.html`, the same on the
  web, and the policy's words for it. At release, fill in its two empty meta tags (`docs/legal/README.md`, "To fill in at release").
- **Play Console**: Data Safety form (health and fitness data, photos, purchase history, no ads, no selling), the
  Health apps declaration, content rating, and the privacy policy URL.
- **Food data**: checked 2026-12-29. Foods found on Open Food Facts are saved in a household's own list, marked with where they
  came from and credited. For a lawyer: whether that part has to be offered under its licence (ODbL).
- **Also for a lawyer**: a minimum age, a diary kept for a child, and the place stored inside photos.

## 6. Paid features: photo scanning

> I would like the app to be free without ads but also want premium options (such as taking pictures and it auto
> filling out recipes/what it is, etc. since that has an actual cost to run).

- **Free**: everything that runs on the phone or costs nothing: receipts, nutrition labels, barcode scanning
  (built 2026-12-29: read on the phone, looked up at Open Food Facts), recipes, diary, lists.
- **Paid**: AI photo scanning (meal and grocery photos), later recipe-from-photo / recipe-from-link import.
- Every user gets a few free scans a month (5–10) so they find out the feature exists. Counts and limits live on
  the server, per account, never on the phone.
- Billing must be Google Play Billing (Digital Goods API inside the store wrapper). The server checks purchases
  with Google's Play Developer API before allowing scans.
- **Decided (2026-12-17): subscription only.** Packs maybe later if people ask. Background: a subscription (~$1.99/month, renews until cancelled, includes e.g. 150
  scans/month) is one yes/no check on the server and gives steady income. Packs (e.g. 50 scans for $0.99, used up
  when spent) need a scan balance per account plus handling for refunds and chargebacks, but suit people who scan
  rarely.
- AI photo estimates are shown as estimates, and the person checks them before saving (already the case).

## 7. Growth plan: when users pass what we expected

> We should also have a plan for when our amount of users expands past expected (be prepared for upgrading our
> db server, whatever else we need).

Expected at launch: ~20 users in the first days, growth unknown. Build so that each upgrade is a setting or a
resize, not a rewrite:

**At launch (cheap now, saves pain later)**
- Photos in object storage (R2), not on the server's disk, so the server can be resized or replaced freely.
- Litestream continuous backup of SQLite; practise a restore once before launch.
- A health dashboard: server CPU / memory / disk, request time, error rate, scans per day, AI spend. Alerts by email.
- Anthropic monthly spend cap plus per-account scan limits (the one cost that can run away overnight).
- Rate limits on sign-up, sign-in and scanning.
- Keep the 5-second `/api/version` polling cheap (it's the busiest endpoint); be ready to slow it to 15–30 s.

**Triggers and what to do**

| Sign | Rough point | Action |
|---|---|---|
| Server CPU over 70% most of the day, or pages slow | ~1,000+ active users | Resize the VPS (minutes, one click) |
| Database writes waiting ("database is locked"), or more than one server needed | ~5,000–10,000 active users | Move SQLite → managed Postgres (Neon, Supabase or similar). Keep SQL plain now so this is a port, not a rewrite. |
| `/api/version` polling dominates traffic | ~2,000+ users online at once | Slow polling down, or switch to server-sent events |
| Photo storage or bandwidth bill grows | 50+ GB | Already on R2; add thumbnails and image compression |
| AI spend near the cap | Any time | Check for abuse, lower free scans, adjust price |
| Support email more than you can answer | — | FAQ page, in-app feedback form |

Each step up roughly doubles monthly cost (from ~$10 toward ~$50–100/month at several thousand active users).
Paid subscribers should cover it well before then; review costs against income each month after launch.

## 8. Privacy by default: everything personal is opt-in

> When it comes to users, I want to be completely transparent with them. Anything in the app that touches or uses
> PHI and any personal info should default to off, and the user has the choice to enable, and should easily be
> able to turn things back off. For example if they decide to share their info (name, weight, age, height) give
> them the option to choose a generic person option instead of providing exact numbers. If they share personal
> pictures and recipes with the public they can always remove it after. Always make it easy for them to change
> their minds.

Decided (2026-12-17): this is a rule for every feature, not a one-off. Build it with item 2 (real accounts).

- **Off by default, one place to change it**: Settings → Privacy lists every switch in plain words, each with
  what it shares and with whom. Turning one off takes effect at once and needs no confirmation hoops.
- **No personal numbers needed**: sign-up asks for nothing beyond the sign-in itself. For targets, the person picks:
  - **Standard day**: 2,000 kcal, the FDA Daily Values used on food labels. No information at all.
  - **General profile**: sex (or "prefer not to say", which averages the two) and an age band (18–34, 35–54,
    55+) with the typical US height and weight for that group (CDC averages) and moderate activity.
  - **My own numbers**: exact sex, birth date, height, weight and goals, as today.
  - They can move between the three any time. The weight log is optional and works on its own.
  - Built 2026-12-20 (accounts step 4, first part): the three choices on Health → Daily targets. Not yet: the
    privacy switches below.
- **Household sharing becomes opt-in**: today any household member can view another's diary. Change it to off
  by default, with separate switches for diary, weight and profile. Built 2026-12-20 (accounts step 4): Settings → Privacy.
- **Public sharing**: recipes and photos are private by default. Sharing with the household or with everyone
  is a choice for each item, and **Unshare** / **Delete** always works and removes it from others' view. To
  decide: what happens to copies other people already made with "Copy" (suggest: their copies stay, without the
  original photos or the sharer's name).
- **Photo scanning**: off until turned on, with a one-screen explanation of where the photo goes before the first
  scan. Built 2026-12-21: the notice before a device's first scan, and Settings → Photo scanning → What a
  scan sends. (Scanning was already off until the owner turns it on for a device.)
- **Error reports and analytics**: off by default, or collect nothing personal.
- **Anything new** that uses personal or health data follows the same pattern. Note it in the privacy policy
  (`docs/legal/privacy-policy.md`).
- Legal background: HIPAA doesn't cover a consumer app like this, but the FTC Health Breach Notification Rule
  does (breach notices), and laws like Washington's My Health My Data Act require opt-in consent for health
  data. Opt-in by default meets both.

## 9. Short, simple cooking instructions

**Done 2026-12-29**: at most 25 words a step, also on import and paste; the editor marks a longer one. The long recipes
were rewritten. Left:

- Some desserts and drinks have a chill or cooling step without a time, and a few recipes and beers have no saved times.


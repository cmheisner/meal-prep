# Legal: status and launch checklist

These pages are **drafts** for the public Play Store release. They are not legal advice. Have them checked
(a lawyer, or at least a reputable policy generator to compare against) once the LLC exists. Fill every
`[BRACKETED]` placeholder before publishing. Never put the owner's personal name, address or email here.
Use the LLC's details and a business contact address.

| File | What it is | Where it goes at launch |
|---|---|---|
| `privacy-policy.md` | What we collect, why, who it goes to, deletion | Public URL on the app's domain; Play Console → App content → Privacy policy; linked in Settings |
| `terms-of-use.md` | Rules, paid features, health disclaimer, user content | Public URL; shown at sign-up; linked in Settings |
| `credits.md` | Photo and data sources the licences require us to credit | Settings → About → Credits |

## Already true in the code (2026-12-17)

- Recipe cover photos found online show their credit and licence under the picture, linked to the source.
- The photo finder only keeps Wikimedia Commons pictures whose licence allows commercial use (CC0, public
  domain, CC BY, CC BY-SA). All 550 stored Commons covers already had one of those licences.
- No TheMealDB or AI-generated pictures are left, and nothing is looked up on TheMealDB. Foods, and recipes without a
  photo, show icons (Fluent Emoji, MIT; its notice is in `web/foodicons.js`).
- Receipts and nutrition labels are read on the phone; those pictures never leave it.

Since 2026-12-29:

- An account can be deleted in the app and at https://cmheisner.github.io/meal-prep/delete-account.html (`web/delete-account.html`).
- The server's log is one file a day in `data/logs`, deleted after 30 days, and holds no searches. Hand-made database copies in
  `data` go after 30 days too. **Not** `data/backups/pre-*`: delete those by hand.
- Foods found on Open Food Facts are marked as such where they are stored and shown, with the licence.
- The privacy policy was checked line by line against the code. A change to what is stored or sent needs a change there.

## To fill in at release

- `web/delete-account.html`: `mealprep-server` (the server's fixed address; until then someone on a device without the app has
  to paste their invite link, which Google Play won't accept as working for everyone) and `mealprep-contact` (the business
  email). The page has to name the app or developer exactly as the store listing does; take out `noindex` then if you like.
- The page's address goes in Play Console → App content → Data safety → Delete account URL, and in the policy and terms (they have
  today's address).
- `UA` in `server/online_foods.py`: Open Food Facts asks for a contact address in it, and for its usage form to be filled in. It allows 10
  searches a minute for the whole server.
- What the policy says and only a person can keep: answering within 30 days, deleting an account on request (docs/setup.md, "Day to day"),
  deleting again after a restore, telling people about a breach.

## Still to do before release

See backlog item "Release: legal cleanup of the starter library and app" (`docs/backlog.md`) for the list
with recipe ids. In short: rewrite or drop the recipes that came
from other people's sources (out of the starter library until then) and rename those that carry a person's name; and the
Play Console Data Safety and health declarations.

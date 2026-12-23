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
- TheMealDB pictures are being replaced with AI-generated ones (backlog item 5); no TheMealDB lookups remain.
  The stored pictures not replaced yet must be gone before release.
- Receipts and nutrition labels are read on the phone; those pictures never leave it.

## Still to do before release

See backlog item "Release: legal cleanup of the starter library and app" (`docs/backlog.md`) for the list
with recipe ids. In short: finish replacing the TheMealDB pictures; rewrite or drop the recipes that came
from other people's sources (out of the starter library until then) and rename those that carry a person's name;
a web page for asking to delete an account; an expiry for the server log, which has none yet; and the
Play Console Data Safety and health declarations.

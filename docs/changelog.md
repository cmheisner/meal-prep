# Changelog

## 2026-12-30: Sharing between households goes before launch

- `backlog.md`, item 2: decided to drop sharing a kitchen, grocery list or recipes between households before launch, instead of letting any two link. Only the decision, no change to the app: today's sharing with household 1 still works.

## 2026-12-30: What happens to copies of an unshared recipe

- `backlog.md`, item 8: decided that when a shared recipe is unshared or deleted, copies other people already made stay, without the original photos or the sharer's name. Only the decision, no change to the app.

## 2026-12-29: Note, and the missing times

- The note field of kitchen and grocery items, cooked meals and leftovers is called **Note** (it said Description, as a food's own description does).
- Recipes (data only): 35 recipes got the times they were missing, and 19 of them now say how long to chill, cool or set.
- Cache v180.

## 2026-12-29: Backlog brought up to date

- `backlog.md`: what is built is cut down to what is left of it.

## 2026-12-29: A security and data check of the whole server

- **My kitchen and Plan open again** when a meal in the kitchen has no amount.
- A slow or odd website can't keep the server busy any more: every request to another site ends in time, and a recipe link only ever goes to the public address that was checked. Pages and recipe texts are read in a time that only grows with their length.
- Numbers and days that aren't any, and texts that are far too long, are refused with a message. One bad value no longer keeps a page from opening.
- A picture from someone's food diary can't be made a recipe's cover by somebody else. The download of your data no longer shows what others in your household always use.
- Wrong passwords and PINs are counted strictly, also when many come in at once.
- A new invite link for an added household replaces the one before it.
- A meal that repeats every day starts within a year from today. Undo in the kitchen only gives a row a number it can have had.
- Amounts like "1/0 cup" no longer stop the grocery list.
- Tools: `limits_check.py` is new. `plus_check.py`, `sign_in_check.py`, `swap_check.py`, `isolation_check.py` and `recipeparse_check.js` check the above.
- Cache v179. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Scan a barcode

- **Scan barcode** in the + menu: hold a product in front of the camera, use a photo you have, or type the number under the bars. A picture from **Snap** has **Barcode** under "What is it?" too.
- The barcode is read on your phone. The picture stays there; only the number goes to the Meal Prep server, which asks Open Food Facts when your household doesn't have the product yet.
- You get its name, brand, serving and numbers to check first. What is missing or can't be right is left empty and said, never filled in as 0.
- Then you choose: **Log it**, **Kitchen** or **Groceries**. The product stays in your food list with its number, so the next scan has it at once, with your corrections.
- Not found? Fill it in once, and the next scan in your household finds it. Other households don't see it.
- The camera goes off when you close the sheet, go back, or leave the app. No camera, or not allowed: it says so, and the photo and the number still work.
- In the food list, a food without calories says "no calories yet".
- Tools: `barcode_check.py` is new. New: `web/vendor/zxing-wasm-3.1.9` (MIT and Apache 2.0), only loaded when a browser can't read barcodes itself.
- Cache v178. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Deleting an account without the app, and logs that expire

- New page **delete-account.html**: sign in with email and password, see what will be deleted and what stays, confirm. For someone who no longer has the app, and for the store page. Also in Settings → About.
- It signs in only for that: signed out again on Cancel, on leaving the page and after deleting. It doesn't touch the app on the same device, unless that is the account you deleted; then the app shows its sign-in page.
- Forgot the password? Reset it right there. On a device that never had the app, paste your invite link (until the server has a fixed address).
- The server's log is now one file a day in `data\logs`, with the time on every line, and is deleted after 30 days. What people search for is no longer written in it. The old `server.log` is moved there at the first start and goes 30 days later.
- Database copies made by hand before a change (`data\mealprep.pre-*.db`) are deleted by the nightly backup once they are over 30 days old. `backup.py --check` names the next ones.
- Foods from **Open Food Facts** say so, with its licence, in the results, in your food list and when you log them. New ones are saved with where they were found.
- Settings → Devices no longer lists sign-ins that have ended.
- Privacy policy, terms and credits checked line by line against what the app does, and corrected (still drafts).
- Tools: `log_check.py` is new. `backup_check.py`, `delete_check.py` and `describe_check.py` check the above.
- Cache v177. Server change: pull and restart `MealPrepAPI`. The restart has to be of the scheduled task, since its script changed too.

## 2026-12-29: People without the app, and who ate it

- Settings → **People**: add someone who doesn't use the app, with just a name. Everyone in the household can open their diary and log for them. Height, weight and goal are optional and can be cleared.
- Food you add on their page goes in their diary, and every sheet says whose it is ("Sam's diary").
- **Invite** next to their name makes a link for that person. They make an account and get the diary kept for them. From then on it is theirs alone: nobody else can see or change it unless they share it, also not on a page that was still open.
- An invite can be cancelled there. If someone joins with an ordinary invite and has the same name, the app asks whether that's them.
- Removing a person says what is deleted: diary, pictures, weights, details.
- **Made it** now asks who ate it: servings for each person, guests, and the leftovers, worked out as you go. Yours goes in your diary, and so does that of people without the app, with everyone's own usual changes.
- People with the app get the meal on top of **Food**: "Ann made chili today", one tap to log. It is gone once it's logged, dismissed, or the next morning.
- Alone and one serving made: no question, it goes straight in your diary. Drinks, leftovers and every-day meals stay one tap.
- **Undo** takes back all of it: diary, kitchen, leftovers, plan and list. What somebody changed since stays, and it says so.
- Leftovers can be half servings now. What you put away with **Keep some** just before is counted ("3 kept already"), so it isn't in the kitchen twice. A Made it that is sent twice counts once.
- Fixed: when a recipe left the starter library, a household that had it as an every-day meal couldn't open its plan or kitchen. What is on your plan stays readable for you.
- Meal photos are as private as the diary they are in, also for someone who has the picture's address.
- Tools: `people_check.py` is new; `isolation_check.py` also checks what people in one household can see of each other.
- Cache v176. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Only the email sign-in, and removing a household

- The old sign-in (a household key in the invite link, then a name and password) is gone from the app and the server. Everyone signs in with an email and password.
- A device that still had it opens on the sign-in page, which says that signing in with just a name has ended and that nothing is lost. An old invite link says that it is an old one. On a device that is signed in, an old link does nothing.
- Settings → **Invite someone**: one kind of link, with a code that works once for 7 days. No key is in it.
- Manage households: **New invite link** is only there until someone in that household can sign in; they then invite the rest themselves.
- A new server: the first account is the owner's (the email in `OPERATOR_EMAILS`), confirmed with a code. No key, no list of people in `.env`.
- Locked out and no mail? On the PC, `tools\set_password.py you@example.com` sets a new password. See docs/setup.md, 4.
- At the first start the server clears what the old sign-in had stored: password hashes of names, key hashes and sign-in tokens. Accounts, sign-ins, diaries and everything else stay as they are.
- `API_KEY`, `LEGACY_AUTH` and `DEFAULT_PROFILES` in `.env` do nothing any more and can go.
- **Remove** a household now deletes its recipes and photos too. Before, they became yours. Recipes that another household has planned or copied stay for those who use them, without the removed household's photos; only the owner can change them.
- Before removing, the app says what goes and what stays. The people keep their email sign-in and can join or start another household.
- Fixed: Settings opened straight from a bookmark didn't show your account until you went to another page. "Forgot your password?" no longer shows while making a new account.
- Tools: `scratch_server.py` runs a test server to try by hand; the new `sign_in_check.py` takes over from `legacy_check.py` and `legacy_off_check.py`; `delete_check.py` also removes households.
- Cache v175. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Coffee drinks (data only)

- 31 coffee drinks added to the starter library, hot and iced, with exact amounts: espresso, latte, cappuccino, cold brew and more.
- Four older drinks (iced coffee, vanilla iced latte, iced matcha latte, chai latte) take their calories from their ingredients.
- The old household-key sign-in is turned off on the live server.

## 2026-12-29: Swaps in one tap

- Ingredients with ready choices have a **Swap** button (a milk row says **Choose milk**): oat for whole milk, ground turkey for beef, a banana for the eggs. It is on the recipe page, in cook mode, in Log food and in Edit meal.
- Sixteen groups: milk, butter, sugar, rice, bread and buns, pasta, cream, chicken, sour cream, mayonnaise, tortillas, cheddar, mozzarella, ground beef, bacon, and eggs in baking.
- Each choice shows how many calories it adds or saves, and the recipe's calories change at once. The grocery list, Made it and the diary follow it, as other swaps do.
- Amounts change where they have to: 3/4 as much honey as sugar, 1/4 cup of mashed banana for an egg.
- A choice can bring a short note, shown with the ingredient and in cook mode on the step it changes: "Cook ground turkey to 165°F." Your saved steps stay as they are.
- Swaps are offered only where they work. Custards, yeast doughs, candy and dishes about the ingredient itself don't get them. Searching for another ingredient still works everywhere.
- **Always use this**: your own choice for a group, used in every recipe that offers it. A recipe's usual, or another choice this time, goes first. The recipe shows it's in use, with one tap back to its own. See and remove them in Settings, **What I always use**.
- What you always use is private to you, off until you choose it, and never changes what's already logged.
- Planning a recipe now starts with your changes for it (your usual, and what you always use). Before, a plan was always as written.
- A photo of a meal that the scan takes for one of your recipes is counted with your changes too, and says so.
- The kitchen: if you pick 2% milk, whole milk isn't used for it and 2% goes on the list. A kitchen row that only says "Milk" counts for any plain dairy milk, and "Almond milk" for the unsweetened one. Bananas in the kitchen count for the ones to mash.
- Fourteen everyday foods added that the USDA list lacks: more carton milks, sourdough, chickpea pasta, low-carb tortillas, plant-based meat and cheese, zero-calorie sweetener.
- Fixed: ingredients weighed as the wrong food. Romaine was taro leaves, sandwich bread a gluten-free brand, pepper was banana peppers, French fries were tortillas, half-and-half was pork leg, and 85% lean ground beef counted as 80%. Every recipe is worked out again once, at the first start.
- Fixed: a swap could take a recipe's calories below zero.
- New checks `tools/swap_check.py`, `tools/swap_rules_check.py` and `tools/swaps_check.js`. Cache v174. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Receipts: misread prices

- A 5 that looks like a 6 or 8 is now told apart. Digits that something else on the receipt proves right (a barcode that checks out, "5.99 less 1.00 is 4.99", weight × price) show what a 5 looks like in that receipt's print, and the other digits are compared with them.
- A price the reader got in pieces ("1.9" for 7.99) is found where the other prices are printed and read digit by digit.
- Still careful: a digit only changes when it clearly looks like another one. A price can still be misread or stay empty; the review sheet then says the prices don't add up.
- Barcodes and package sizes are read better too, by the same comparison.
- Fixed: when a "20% OFF" amount was smudged, the price before the discount could win.
- On the four real receipts all 71 prices and all 71 amounts came out right. On 32 copies (smaller, darker, tilted): 557 of 568 prices, up from 518.
- Not solved: a round-up amount on creased paper can stay unread. The receipt then says the prices don't add up, though they are right.
- `tools/receipt_check.js` now also draws made-up print to check this. Cache v173, no server change.

## 2026-12-29: Receipts: pounds, packs and every other size

- Package sizes were only read in ounces. Now also pounds, packs, counts, dozens, gallons, quarts, pints, fluid ounces, grams, ml and litres.
- A 3 lb bag of apples goes in as 1 × 3 lb, a 6-pack of buns as 6, two 6-packs as 12, a half gallon as 0.5 gallon, a 12-pack of 12 oz cans as 12 × 12 oz.
- Works for names run together ("ApplesGala3lb") and for shorthand in capitals ("SPONGE 6C", "EVOO16.9Z", "EGGS LG DZ").
- Fixed: on receipts that write ounces as Z, "40Z" came out as 4 oz.
- Fixed: the same food in two sizes was put together as one item.
- `tools/receipt_check.js` now tries 40 kinds of names, with and without a size. Cache v172, no server change.

## 2026-12-29: Receipts: package sizes

- Sizes read right much more often: an 8 oz yogurt no longer comes out as 88 oz, a 24 oz loaf as 4 oz.
- A digit that looks like a letter ("Sauceboz") is cut out of the picture and read again on its own, digits only.
- On the three receipts that print sizes, all 23 came out right, up from 19. Cache v171, no server change.

## 2026-12-29: Receipts read much better

- A receipt can be photographed any way up, upside down too. Before, an upside-down one read as gibberish items.
- The reader finds the paper, enlarges it and flattens its curl, so a price stays with its own line on a crumpled receipt.
- It reads the receipt three or four times and keeps what most readings agree on. Weight × price, "price you pay" and barcodes help settle it.
- The review sheet says whether the prices match the receipt's total. If not, a price or an item may be misread. A price that can't be read stays empty.
- On four real receipts (71 lines), 68 prices came out right, up from 28. A 5 that looks like a 6 or 8 can still be misread.
- More shorthand is spelled out (EVOO, SPGSCE, SMKHS CHRY BACN, SAN GR SPG...). "0G" and "CG" read as organic.
- A receipt now takes longer to read: about 10 to 16 seconds on the PC, longer on a phone. It still runs in the background.
- Pet food and cat litter count as Household, so they stay out of the kitchen.
- New check `tools/receipt_check.js`. Cache v170. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: A short description on recipes and foods

- Recipes and foods can have a **Description**: what it is and why you'd pick it, up to 200 characters. Existing ones start empty.
- It shows under the recipe's title, in two lines on recipe cards, in one in Log food's results, and on food, kitchen, grocery and plan sheets.
- Change it in the recipe editor or in **Edit food**. When there is none, nothing shows.
- A recipe from a link puts the page's description there, no longer in Notes. Pasted text does too when it clearly has one.
- Prep and cook times over an hour read as hours, on the recipe page and in the editor: "25 h 15 min prep", not "1515 prep".
- Fixed: a step from a link that starts with an amount keeps it ("1.5 cups" became "5 cups").
- New check `tools/describe_check.py`. Cache v169. Server change: pull and restart `MealPrepAPI`.

## 2026-12-29: Saved recipes tidied up (data only)

- 32 recipes rewritten in short steps and our own words. No saved step is over 25 words any more.
- 152 prep and cook times now include the waiting the steps need (marinating, rising, chilling).
- 25 recipes with missing steps, missing ingredients or contradictions fixed. Parts filled in with a standard version say so in the notes.
- Every recipe has a description.

## 2026-12-29: Short steps in imported recipes

- A recipe from a link or pasted text: steps over 25 words are split at the ends of sentences. No words are dropped.
- A step's picture and video stay with its first part.
- The editor says **This step is long.** and offers **Split it** when there is a safe place to split. Saved recipes don't change.
- Ingredients: "see notes", footnote marks and empty brackets are left out. "(not thick cut, SEE NOTES)" becomes the prep "not thick cut".
- Fixed: pasted steps starting with an amount or time lost their first number ("10-12 minutes" became "12 minutes").
- New check `tools/recipeparse_check.js`; two fixes in `tools/delete_check.py`. Cache v168, no server change.

## 2026-12-27: Backlog

- Backlog: added item 9, short and simple cooking instructions for every recipe. No app changes.

## 2026-12-25: Log it and the thaw reminder on Plan

- Tap a planned meal (today or earlier) to **Log it**; a logged one says so.
- Plan says when tomorrow's meal is still in the freezer, with **Move it** and **How**.

## 2026-12-25: A shorter Food diary

- **Use soon** and **On the menu** are off the Food diary. See My kitchen and Plan.
- With them went **Log it** on a planned meal and the "in the freezer, move it tonight" reminder.
- **Last 30 days** moved to **Health**.

## 2026-12-25: More seafood in the starter library

- Added 20 crab, lobster, shellfish and fish recipes through `POST /api/recipes` (data only, no code change).

## 2026-12-25: The same Filters button everywhere

- **Kitchen** and **Photos**: the row of choices is now a **Filters** button, as on Recipes.
- **Grocery**: **By store** and "When I tick an item" are behind **Filters** too.
- The food search's filter icon is the same button.

## 2026-12-24: Every picture has to be of something

- **Upload** in Photos asks what the picture is of (a meal, recipe or food).
- The server refuses a picture that isn't for a recipe, food, diary entry or recipe step.
- A picture can be moved to another recipe, not to **None**.
- Pictures nothing uses any more are deleted after a day (not in the owner's household).

## 2026-12-24: Photos shows every picture you added

- Pictures from your diary, of single foods and of recipe steps are now in **Photos** (under All and Personal).
- Diary pictures are only listed for you, not the rest of your household.
- On those pictures you can change the caption or delete them.

## 2026-12-24: Snap, Receipt and Ready meals are only in the + menu

- My kitchen no longer has those three buttons at the top. **+** has all of them; **Receipt** is new on its first screen.
- **+** → Kitchen no longer repeats Receipt and Ready-made meal. Its picture button is now the camera in the search box, as in
  Groceries.

## 2026-12-24: One Filters button on Recipes

- The category pills, the line under them (count, sort, chosen filters) and **Clear all** are gone.
- **Filters** now holds everything, including **Category** and Starred. Its number shows how many filters are on, and
  **Reset** clears them.
- In that sheet, Sort by, Category and Good for are drop-downs.

## 2026-12-24: Ready-made meals are easy to find again

- **Ready-made meal** (Factor, CookUnity, food from family) is now in the **+** menu, and under **What is it?** after you Snap a
  picture. The picture becomes the meal's picture.
- The meal's name comes first, and **Read the label** fills in its numbers.

## 2026-12-24: Nutrition on a grocery item

- Edit details on a grocery item has **Nutrition**: type in the numbers from the package, or tap **Read the label** and use a
  photo you took or have saved. Check them, then Save.
- They stay with that item's name, so they're there next time you buy it, and when you log it from your kitchen.
- Label photos are read on your phone, without AI.
- A serving like "1/5 pizza" keeps its word (it was saved as "1/5").

## 2026-12-24: No add box on the grocery list

- Removed the "Add an item" row. Use **+** → Groceries.
- The **Add** button is now **Add a list**. **Copy** moved to the bottom, as **Copy list**.

## 2026-12-24: Meal plan opens on this week

- Opening the app shows this week in Plan, not the week you last looked at. Another week stays up until the app is closed.

## 2026-12-24: No Log food or Add recipe button at the top

- Removed it from the top of the diary. Add food with a meal's **Add** button, or the **+** button.
- Recipes: removed **Add recipe** from the top. Use **+** → Recipe. A search that finds nothing still offers to add it.

## 2026-12-24: Tap a message to go to its page

- After saving something, tap the message at the bottom to open where it went: the grocery list, My kitchen, that day in the
  diary, that week's plan, or the recipe. An arrow shows when it can be tapped; Undo works as before.
- It replaces the View button on "Planned for ...".

## 2026-12-24: Snap the nutrition label too

- What Identify it finds has a **Nutrition label** button: take a picture of the back of the package and its numbers replace the
  estimate. Check them, say how many servings you had, tap Use these, then Log it (or anything else there) as before.
- The front stays the meal's picture. The label is read on the phone, without AI, and the food is kept on the food list.
- **Details** has the same button, and fills in its boxes from the label.
- A label photographed sideways is now turned upright and read (it used to read nothing). Checking the numbers shows the whole label.
- Buttons that opened the camera straight away now ask: take a photo, or choose one from your phone. Snap and Food keep their two buttons.
- No more **Change photo** button on a diary entry: tap the picture. The recipe form's picture shows a camera sign in place of "Change".

## 2026-12-24: More to do with a picture of something you made

- What Identify it finds has three more buttons. **New recipe** opens the recipe form with the name and your picture filled in, and
  offers to add it to the kitchen once it's saved. **Recipe photo** puts the picture on a recipe you have, as its main photo.
  **To kitchen** adds it to My kitchen as a meal, in servings.
- Recipe photo and To kitchen keep the sheet open, so one picture can do both, and be logged or planned too. Both can be undone.
- For a recipe in the starter library it asks first, because everyone sees that picture.
- Fixed: Cancel on a photo that was waiting (Later) left it waiting. Now it removes the photo, with Undo. Back keeps it.

## 2026-12-24: Several cooking timers at once

- Start a timer on one step, move on and start more. Each shows under the progress bar with what it is for,
  its step and the time left, with its own Stop.
- A step with more than one time ("bacon 8 minutes, eggs 3 minutes") has a Start button for each.
- A finished timer stays there saying "Time's up" until you tap OK, so two ending together are both seen.
  Outside cook mode you get a message naming them.
- "1 hour 30 minutes" is one 90 minute timer, and "stir every 5 minutes" no longer offers one.

## 2026-12-23: One + button to add things, and Back and Cancel always in the same place

- **The + button**: a big round + in the middle of the bar at the bottom of the phone (Add at the top of the menu on a
  computer). It opens Snap, Food, Water, Recipe, Plan a meal, Groceries and Kitchen. The bar is now Diary, Recipes, Plan, +, Grocery,
  Kitchen, More. What you could add from each page is still there too.
- **Food**: what you often have at this time of day is on top, one tap logs it like last time. Or type, take a picture, upload one, type
  the numbers in, or Make it now. Log food and the Add buttons in the diary open the same thing, for their day and meal.
- **Water** (off until you turn it on, only you see it): tap 8, 12, 16 or 24 oz, or type an amount. The goal is 64 oz, by your weight or your
  own number. The diary then has a water card with a +8 oz button. Turn it off in the same place, or in Settings.
- **Add recipe**: from a link, from a picture (it finds the recipe that looks like it, or you type the name) or written. After saving
  a new one you can plan it right away.
- **Plan a meal**: pick the recipe, tap the day, and see first what is saved for it from your kitchen and what goes on the grocery
  list. Untick what you don't want. It says why something has to be bought ("10 of your 12 are saved for Sat Egg fried rice").
  Servings, the meal and Every day are behind the button under the name. Leftovers and ready-made meals are under Ready to eat.
- **Groceries**: what is running out, expired or bought often, one tap puts it on the list. Or type, take a picture, or add a whole list.
- **Kitchen**: a receipt, a picture, or tap what is on your grocery list to put it away. Or type it, or add a ready-made meal.
- **What is still free in My kitchen**: a bar shows what is free (green), what is saved for a planned meal (striped) and what is used,
  with "2 free" and "10 for Sat Egg fried rice". The grocery list says which meal an item is for and on what day.
- A picture of groceries can now go on the grocery list too ("To buy"), not only in the kitchen.
- **Snap asks what it is**: tap Snap, take the picture (or pick one with the Photos button beside it), then say what it is: Identify it,
  Receipt, Food label, Groceries, Shopping list, My photo or Later. The camera buttons in Food, Recipe, Plan a meal, Groceries and
  Kitchen know already and skip the question; "Something else" there brings it up, with the same picture.
- **Identify it** shows what it found with three buttons: Log it (one tap), Get recipe and Plan it. Details has the amount, meal, date, recipe
  and leftovers, and the pencil fixes the name. It stays open after logging, so you can plan it too.
- **While a picture is being read** you see it with a spinner, and the result opens by itself. "Keep going" reads on in the background as before.
  Going back and tapping the same choice again never reads it, or pays for the scan, twice.
- **Food label** from Snap: log it, or only save the food. The Food camera no longer asks for the label first: tap "Its label" on a food you type
  in with a picture, or "Read its label" when you edit a food in the diary.
- **My photo**: use a picture for a recipe, a food or a meal in your diary. If everyone will see it, it says so first.
- **Later**: keep pictures on your phone until you have time. The + shows how many are waiting and they are on top of its menu. They never
  leave the phone by themselves, only you see them, and signing out deletes them.
- On a device without photo scanning, Snap has a big Log it instead: you type what it is and the picture goes with it.
- **Stores on the map**: a Stores button on the grocery list, and Add a store in Stores & picks. Search by name or street, or find it in Google
  Maps and paste its link; just a name still works. Each store shows its address and a Maps button.
- **Help others find it** (off until you turn it on): other households can then find that store. They never see who shared it.
- **Undo** after each of these puts everything back as it was, also the amount of an item that was on the list already. Two quick taps count once.
- **One row of buttons under everything that opens**: Back on the left, the main button in the middle, Cancel on the
  right, in the same exact spot every time. Other buttons (Remove, Take it again) are in a row above them.
- **Back goes one step back** and everything is as you left it: what you typed, ticked and picked. Cancel leaves it all. The phone's
  own Back does the same as Back. A question like "Remove this?" only answers no, and what is under it stays.
- **Buttons look like buttons**: filled, with an edge, in light and dark. Rows you can tap end in a round button with an arrow,
  dots or a plus. "Reset", "Another", "Undo" and the small ones too. The coral is a little darker in light mode, so the white words on it
  read well.
- **Stars instead of hearts** on recipes: tap the star, and "Favorites" is now "Starred". The ones you had are still marked.
  The heart is only for voting on pictures; the picture with the most votes has a crown.
- The food diary no longer says "here's your day".
- Turning a picture and changing your mind: Back shows it as it was, without closing the picture.
- "Edit food details" goes back to the ingredient after saving, so an amount you were changing isn't lost.
- Editing a recipe: Save and Cancel stay in one row at the bottom, and "Delete recipe" is just above them.
- **Fixed**: a change made on another device while something was open here didn't show until the next change. "Share this
  photo on the recipe" and two label buttons stopped with an error after they had worked.
- For the code: `sheet(html, { from })`, `openLayer`, `sheetBar`, `addMenu`, `logSheet`, `waterSheet`, `planSheet`, `pickRecipe`, `recipeMatches`,
  `quickSheet`, `newRecipe`, `newShot`, `readPhoto`, `whatSheet`, `mealResult`, `later`, `addStoreSheet` in `web/app.js` (architecture.md, Web).

## 2026-12-23: Icons for every food instead of AI pictures

- Every food in the grocery list, kitchen, diary, notes and recipes has a clean icon (Fluent Emoji by Microsoft, MIT), also new
  ones you type, and also offline. Spices, jars, bottles and peppers are coloured to match the food. Things that aren't food
  (paper towels) keep their letter.
- Recipes without a photo show a big dish icon (a noodle bowl for Pad Thai) instead of a letter. Real photos stay.
- A picture you upload for a food still replaces its icon. "Find a picture" is gone, there is nothing left to look up.
- Removed: the food pictures from TheMealDB and the AI ones (534), the 62 recipe covers from either, the food picture finder,
  table `item_tried`, and `tools/imagegen`. A backup of the pictures is in `data/backups/pre-icons-*` on the PC.
- `web/foodicons.js` (new, in the offline shell; `sw.js` v150), `tools/foodicons_check.js` (new). Tested with it,
  `tools/content_check.py`, `tools/isolation_check.py`, `tools/delete_check.py`, and on a copy of the real data.

## 2026-12-23: No more pictures from TheMealDB; the AI picture tools are ready to swap

- Recipe photos are looked up on Wikimedia Commons only, and a picture of a single food comes only from the pre-made AI
  library. A food the library doesn't have gets none (you can upload one). The pictures already saved stay until they are
  swapped for the kept AI ones. The `MEALDB_KEY` setting is gone.
- **Prompts** (`tools/imagegen/gen.py`): no more "a single blueberries": loose and plural foods are "a small heap of" or
  "a few", cuts, heads and bottles are named as such. The 41 covers marked redo describe the plated dish instead of listing
  spices.
- **Review page**: pictures the app uses come first among the undecided, with a count of how many are left.
- **Fixed**: remaking pictures while reviewing could undo Keep / Redo clicks made meanwhile.
- **Swap** (`swap.py`): replaces only rows that still have a TheMealDB picture (safe to run again), sets the file size,
  keeps a backup, and lets the server look again for foods it had no picture of. A picture you removed on purpose isn't
  brought back. Foods marked "no picture" before this update are left alone, since nothing says why.
- Tested with `tools/content_check.py` (new, made-up data), `tools/isolation_check.py` and `tools/delete_check.py`. The
  91 kept pictures were then swapped in, and the 28 recipes to be reviewed taken out of the starter library.
- A food's picture sheet says "Find a picture" instead of "Find one online" (`sw.js` v149).
- Server change: `git pull` and restart `MealPrepAPI` (before running `swap.py --apply`). Restart the review page too,
  before `gen.py --redo-marked`: one left running still saves the old way. App unchanged.

## 2026-12-22: Delete my account, backups that forget, email that sends, and getting ready to turn off the old key

- **Delete my account** (Settings → You, for email sign-ins): a sheet says what goes, what stays with the household and that
  it can't be undone, offers your data as a download first, and asks for your password. Then the account, the person,
  diary, weights, votes and meal photos are gone, and the device is cleared. Your other devices sign out by themselves.
  - While someone else in the household can still sign in, it keeps its kitchen, lists, plan, notes, recipes and the photos
    on them, without your name. Photos you shared with everyone stop being shared.
  - When nobody else can, the whole household goes, with its recipes and photos. Other households that planned, logged or
    copied one of its recipes keep their entries, with the recipe's name.
  - The account that runs the server can't be deleted in the app, and the server's own household can't be emptied.
- **Backups**: what is deleted now leaves the Google Drive copy too. A deleted photo moves to `photos-removed/<date>` there and
  is gone after `KEEP_BACKUPS` days (30); database copies expire by their date, also after missed nights. If photos are
  missing on the PC for no known reason, nothing is removed and the log says so. `server/backup.py --check` counts without
  changing anything.
- **Email** (`server/mailer.py`): checks who it is talking to, sends from a thread, tries once more after a passing problem, and
  never puts a code or a whole address in a log once SMTP is set up. `venv\Scripts\python.exe server\mailer.py you@example.com`
  sends a test and says in plain words what is wrong. Gmail steps in `docs/setup.md`, 2c. Codes in `data\mail.log` go after 7 days.
- **Changing your email** ends the codes sent to the old address: one of those could have confirmed the new one. The page that
  asks for the code has **Change my email**, for a typing mistake. With `REQUIRE_EMAIL_VERIFY=1`, moving over from the old
  sign-in now sends a code too.
- **Turning off the old key** (`LEGACY_AUTH=0`) is ready; it is still on. `tools/legacy_check.py` says whether it is safe yet; a
  device with the old sign-in then opens the email sign-in with an explanation instead of "Wrong API key"; adding a
  household gives a one-time invite instead of a key. `tools/sign_in.py` signs the PC's own tools in (nutrition audit, importer).
- Manage households works for the owner's email sign-in: it showed no names or numbers, and saving **Sharing** there would have turned
  all sharing off.
- The email fields look like the other fields.
- Tested, with new scripts in `tools/` that use made-up people on scratch servers: deleting accounts (every table and file
  compared before and after, also in the middle of other writes), backups with rclone on local folders (lost, empty and
  half-empty photo folders, missed nights), email against a made-up mail server (refused encryption, a wrong certificate,
  wrong password, no answer) and every flow with a code, and turning the old key off on a copy of the real data: all three
  people see the same in every place compared. `tools/isolation_check.py` still passes. Changed screens at phone width.
- App cache v148. Server change: `git pull` and restart `MealPrepAPI`. No new `.env` settings; the ones for email and
  `OPERATOR_EMAILS` are explained in `docs/setup.md`, 2c and 4. Run `server\backup.py --check` once after updating: photos replaced
  or deleted in the past are still on Drive and may need one `--remove-anyway`.

## 2026-12-22: Ready for people outside the family: private foods and pictures, invites to sign up, upload limits

- **Foods**: what a household types in, reads from a label or picks online is its own; no other household finds it.
  Changing a shared food (USDA, the restaurant dishes) makes the household's own version, which it sees instead; the
  owner still changes it for everyone. A recipe's calories come from the shared foods and its own household's, so nobody
  else's food can change them. Foods typed in or picked online so far became household 1's (once, at the first
  start); the rest stays shared, also the label foods from before (plain staples the starter library is weighed with).
- **Food pictures**: one you upload is your household's, and the one it sees first. The owner's uploads stay shared
  with everyone, as do all pictures from before. Only the owner finds, replaces or removes the shared ones and starts
  "Find photos now"; others don't see those buttons.
- **Recipe photos**: a private recipe's step pictures, cover and found photos are only seen by who sees the recipe.
- **Sign-up needs an invite** (`SIGNUP=open` turns that off). New account has an Invite code field, filled in by the
  invite link. One code makes one account; that person then joins the household or starts their own (now asked, not
  preselected). If something goes wrong half way, sign in and go on. On the old sign-in, Settings → Invite someone has
  **For someone outside your household**: a link with a one-time code instead of the household's key.
- **Limits**: a too-big upload is refused before it is saved, and each household but the owner's has an hourly or daily
  limit on uploads, scans, recipe links and online searches, and 2 GB of photos (`PHOTO_CAP_MB`).
- The API docs are off unless `API_DOCS=1`; `/tunnel-url` only answers on the PC and the home network.
- `importer/import_usda.py` follows the new food index; `import_sheet.py` adds its foods as shared.
- Buttons marked hidden in the app were still showing (Remove on a food picture you can't remove); fixed in `app.css`.
- Tested: the update run twice on a copy of the real data (same rows, no recipe's calories changed), 149 pages of the
  old and the new server compared for the owner's household (no difference), `tools/isolation_check.py` (extended;
  it finds the old behaviour and passes now), sign-up, limits and shared households with scripts, the changed screens at
  phone width in Chrome.
- App cache v147. Server change: `git pull` and restart `MealPrepAPI`. New optional `.env` settings: `SIGNUP`,
  `API_DOCS`, `PHOTO_CAP_MB`.

## 2026-12-21: AI picture review shows one picture at a time

- `tools/imagegen/review.py` now opens on one picture at a time, big, beside the one it replaces, with its food or
  dish name. Keep or Redo saves and goes on to the next; Back goes to the last one again; Skip goes on without
  deciding. Keys: K, R, left arrow or Backspace, right arrow. It starts on the undecided ones.
- The old grid of every picture is at `/grid`.

## 2026-12-21: AI pictures can be made on a shared GPU box (`gen.py --remote`)

- `tools/imagegen/gen.py --remote USER@HOST` (or `IMAGEGEN_HOST`) makes the pictures on a shared GPU box through its
  `imagegen-mcp` over ssh, instead of loading FLUX on the PC. Same prompts, sizes, seeds, resume, `--redo-marked`,
  review page and swap.
- It always asks for FLUX.1 schnell (Apache 2.0) and stops if the box made a picture with any other model, so
  nothing non-commercial gets into the app. Text-to-image only.
- Each full-size picture is fetched right away; a full queue or a dropped link waits and tries again.
- The manifest notes where each picture was made (`made_on`: pc or remote).
- Also adds the `tools/imagegen/` scripts (gen, review, swap, sheet, run-overnight) to the repo.
- Tested: 3 pictures (a cover and two foods) in 33 s into a scratch folder, right sizes. No server change.
## 2026-12-21: Settings → About, a health line at sign-up, and a notice before the first photo scan

- Settings has an **About** card: "Calories and nutrition here are estimates and a guide, not medical advice",
  with links to the Privacy policy, Terms of use and Credits (the drafts in `docs/legal`, on GitHub until the
  app has its own domain).
- Making a new account shows the same line with the Privacy policy and Terms of use links (backlog item 5).
- Before the first photo scan on a device, a sheet says where the photo goes (the server, then Anthropic's Claude
  with your recipe titles and today's plan), that it isn't kept unless saved with a diary entry, and that the result
  is an estimate to check. **Scan it** goes ahead and isn't asked again on that device; **Cancel** scans nothing (a
  meal photo then opens a typed entry with the photo, as when scanning's off). Settings → Photo scanning has
  **What a scan sends** to read it again (backlog item 8).
- A screenshot with no numbers to read only goes to the scan in the background once the notice has been seen;
  before that it asks first.
- Tested in jsdom (sign-up line, About links, the notice: Cancel, Scan it, asked once, the typed-entry fallback).
  Not tried on a phone yet.
- App cache v146. No server change: nothing to restart on the PC.

## 2026-12-21: Food diary pictures open full screen

- Tapping the picture on a food diary row opens it full screen. Pinch or double tap to zoom in, drag to look
  around; swipe down, the phone's Back or Close to leave. Tapping the name or calories still opens the entry,
  as before. A row with a letter in place of a picture opens the entry too.
- On your own entry, your photo can be replaced (take one or choose from photos), turned a quarter at a time, or
  removed. A recipe or food picture shown on the row can be swapped for a photo of your own (only that entry
  changes, not the recipe or the food's picture). A new or turned photo waits for Save; Cancel leaves it as it was.
- Someone else's diary (view only) shows the picture with View recipe and Close.
- Removing a diary photo now deletes the photo file too (before, only replacing one did).
- Tested on a scratch server at 8771 (replace and remove delete the old file) and the viewer in jsdom. Not tried
  on a phone yet, so pinch and swipe are untested.
- App cache v145. Server change: git pull and restart MealPrepAPI.

## 2026-12-21: Single-food pictures: the AI library first, TheMealDB as a fallback

- Pictures of single foods (grocery, fridge and ingredient rows) now come from the pre-made AI library in
  `data/itempics` (`index.json` maps a food name to its .jpg, made with `tools/imagegen`) when it has the food,
  captioned "AI-generated image". Otherwise TheMealDB is used, as before.
- Pictures already saved on rows are kept. TheMealDB goes away as the library grows and the old pictures are
  replaced one by one.
- Until `data/itempics` exists on the PC, nothing changes: every picture still comes from TheMealDB.
- `server/app.py` points `images.ITEM_DIR` at `data/itempics`.
- Server change: git pull and restart MealPrepAPI.

## 2026-12-21: Log what you eat from the kitchen, and it comes off the kitchen

- Log food's search now finds what's in My kitchen too ("In your kitchen"), so a snack added by photo or receipt
  shows up even when the food list has nothing by that name.
- Picking one asks how much you're eating, in the kitchen's unit or one that converts (oz, g, lb; cups and spoons
  when it's in those), or the food's own measures ("10 twists"), with ¼, ½ and All of it. That amount comes off the
  kitchen; all of it takes the item out. Deleting the diary entry (or Undo) puts it back.
- Calories come from the food list when it has the food (Change picks another, or Search online); otherwise type
  them once and they're saved, so the next time they're worked out from the amount.
- Taking a picture from the food diary that turns out to be groceries: after Add to kitchen it now asks "Eating some
  now?" and opens the same step.
- Chocolate-covered sweets and candy are no longer filed as milk or berries: Candy, pantry, about 9 months.
- Tested on a scratch copy: the server functions (amounts in oz, g, lb, each, bag, a 12 oz bag, no amount, more than
  is left, put back, another household's row) and the Log food steps in jsdom.
- App cache v144. Server change: git pull and restart MealPrepAPI.

## 2026-12-21: Accounts, step 3 of 7: recipes are private, plus a starter library

- A household's recipes are now its own (and those of households that share recipes with yours). Other households
  can't see, open, copy or plan them.
- The starter library is what every household sees: all of the owner's recipes as they are today. A recipe the
  owner adds from now on starts private; "In the starter library" on its page (the owner only) adds it.
- Ideas, categories, Log food, photo scanning and photos follow the same rule.
- `tools/isolation_check.py` now treats another household's recipe as a leak, and passes.
- Tested on a scratch server at 8771: a database from the current server, then this one (the owner's recipes
  became the library, another household's stayed private), the library switch, and planning; the switch in jsdom.
- App cache v143. Server change: git pull and restart MealPrepAPI.

## 2026-12-20: Accounts, step 4 of 7 (second part): privacy switches for your diary, weight and details

- New Settings → Privacy: **My food diary**, **My weight log** and **My details and targets**, each shared with the
  others in your household only when you turn it on. Turning one off hides it straight away.
- Everything starts off, including for people already using the app: until someone turns a switch on, the others
  in the household no longer see their diary, weights or details (the name picker only lists people who share
  something). Names and colours still show.
- The server checks it too: another person's diary, weights and usual recipe changes answer "keeps their ... private",
  `/api/profiles` leaves out their details and targets, and Download data includes only your own and what others share.
- Tested on a scratch server at 8771: the server checks with two people, and Settings → Privacy, the name picker
  and the Health page in jsdom.
- App cache v142. Server change: git pull and restart MealPrepAPI.

## 2026-12-20: Accounts, step 4 of 7 (first part): pick how daily targets are worked out

- Health → Daily targets has three choices: **Standard day** (the 2,000 kcal Daily Values on food labels; nothing
  about you needed), **General profile** (sex or "prefer not to say", and an age band, with the typical US height
  and weight from the CDC, moderate activity, keeping weight steady) and **My own numbers** (your details, as before).
- Nothing changes for anyone with a height and weight: they stay on My own numbers. Someone without them now sees
  Standard day targets instead of "Still needed".
- New people no longer get "female" by default; the details sheet has "Prefer not to say", which uses figures
  halfway between the men's and women's (calories, the calorie floor and the added-sugar limit).
- Tested on a scratch server at 8771: the three choices in the Health page (jsdom) and the numbers for each.
- App cache v141. Server change: git pull and restart MealPrepAPI.

## 2026-12-20: Accounts, step 3 of 7: isolation check, and the admin card follows the operator

- New `tools/isolation_check.py`: two new households, the second reads every GET route and tries to change the
  first's rows. Run on a scratch server: nothing household-private crossed over. Recipes and catalog foods are
  shared by design and listed as such.
- Settings → Other households now shows for the operator account (`OPERATOR_EMAILS`, email confirmed) in any
  household, and not for other accounts in household 1, matching what the server already allowed. The old
  household-key sign-in is unchanged.
- The rest of step 3 (what still makes household 1 special) needs decisions: four questions in backlog item 2.
- Server change: git pull and restart MealPrepAPI.

## 2026-12-20: Accounts, step 2 of 7: sign in with an email in the app

The app side of step 1's accounts. Nothing changes for anyone already signed in: the name + password sign-in keeps
working until step 6.

- The sign-in page now asks for an email and password (Sign in / New account), with "Forgot your password?" (a
  6-digit code by email; until SMTP is set up on the PC, the code is in `data/mail.log`). A new account then joins
  a household with an invite code or starts its own.
- "Sign in with my name" is still there on devices that have the household key. A PC server from before accounts
  shows only the name sign-in, as before.
- Settings → You, for someone on the old sign-in: **Use an email sign-in** moves them to an account on the same
  profile (diary, weights and details kept). Their name and old password stop working, on every device.
- Settings → You, on an account: the email (and Confirm my email), Change password, Change email, and Devices
  (each signed-in device, with Sign out, or Sign out the others), Sign out.
- Settings → Invite someone, on an account: the link carries a new single-use code (7 days) instead of the
  household's key. Opening it fills the code in on the household step.
- A device whose sign-in ended (signed out from another device, password reset) goes back to the sign-in page.
- Tested in jsdom against a small mock of the `/api/auth` routes: sign-up with an invite code, start my own,
  sign out and in, a wrong password, an ended sign-in, moving over from the name sign-in, the account invite
  link, and the old-server fallback. Not tried against the real server or on a phone.
- App cache v140. No server change (it uses step 1's routes), so no restart is needed.

## 2026-12-20: Grocery list: tick into your cart, then let the receipt add to the kitchen

- New choice at the top of the grocery list: "When I tick an item: Move it to my kitchen / Put it in my cart". It
  is kept on each phone, and Move it to my kitchen stays the default, so nothing changes unless you switch.
- Put it in my cart: ticking (or swiping right) only marks the item, and it moves to "In the cart" at the bottom.
  Tap its tick to put it back on the list. "Scan receipt" there reads the receipt as My kitchen → Receipt does.
- The receipt review now lists what's in your cart, with the items found on the receipt already ticked. Those come
  off the grocery list and only the receipt's line goes in the kitchen, with the receipt's date and amount, so an
  item is counted once. Items left unticked stay in the cart; "Move to kitchen" still adds them without a receipt.
  Undo on the receipt puts the cart items back.
- App cache v139. Server change: git pull and restart MealPrepAPI.

## 2026-12-19: Grocery list: buy whole packages, in the form the recipe calls for

- What a planned meal is missing goes on the grocery list as store packages, not the recipe's exact amount: a
  cup of rice is "1 × 2 lb bag", a pound of ground beef "1 × 1 lb package", 8 tortillas "1 package" (8 count).
  The size is the one you bought before when the app knows it, else the typical store size. A second meal that
  needs another cup of rice shares the same bag, and taking a meal off the plan works the packages out again.
  The row also says what the meals need ("meals need 2 cups").
- Things with no usual package (eggs, a head of lettuce, meat sold by weight) or that the app can't weigh still
  show the exact amount, as before. A row you changed by hand keeps your amount; meals only add to it.
- When a recipe says frozen, canned or fresh in its note ("broccoli florets, frozen"), the grocery item says so too
  ("frozen broccoli florets"), with that form's package sizes.
- App cache v138. Server change: git pull and restart MealPrepAPI.

## 2026-12-19: Clearer message when a store pick can't be saved

- Saving a grocery item's store on a PC server that hasn't been updated showed only "key". It now says the server
  on the PC needs a git pull and a MealPrepAPI restart, and stays up long enough to read. The server's own
  messages for a bad store pick are plain sentences too.
- App cache v137. Server change: git pull and restart MealPrepAPI.

## 2026-12-19: Grocery list: pick a store for any item

- Tap a grocery item → Set my store (or double tap → Edit item → My store for it) and pick a store, e.g. Eggs at
  Frederick's Meats. "New store…" adds one on the spot. The item then shows "Your store: ..." and goes under that
  store in By store.
- The pick is kept for the food, not the one row: eggs added next week still go to Frederick's. It wins over the
  aisle's pick and the Prices page's pick for that product; "Not set" goes back to those. Items that already had a
  store from their aisle (bacon, ground beef) are unchanged.
- App cache v136. Server change: git pull and restart MealPrepAPI.

## 2026-12-18: Receipts: amounts filled in, fixed names remembered

- The receipt review sheet now fills in each item's amount and unit: the package size from the name with the
  count ("2 × 59 oz each" for two 59 oz milks), the weight for weighed food ("0.41 lb"), else "1 each".
  Sizes the reader misreads ("S90z", "Boz", "latboz") are still read as 59, 8 and 5 oz.
- A name you fix in the review sheet, or rename on the Prices page, is remembered for that product (by its
  barcode, or the receipt's wording when the barcode is misread) and used on the next receipt, marked
  "your name for it".
- Squashed names with one misread letter are split ("A2Milkihole" → milk whole); four-letter misreads like
  "Ffat" → flat are fixed when the length matches, and "Back" (a brand word) is left alone.
- App cache v135. Server change: git pull and restart MealPrepAPI.

## 2026-12-18: Prices: save receipt prices, compare stores, where to buy

- Reading a receipt now saves what everything cost (every priced line, food or not) along with the store and
  day. The review sheet has a Store field, filled from the top of the receipt and matched to a store you've
  used before, and a "Save the prices" box. Reading the same receipt twice doesn't save its prices twice.
- New Prices page (More → Prices): each item's latest price at each store, per pound for weighed food, sale
  prices marked, the cheapest highlighted. Shared with everyone in the household (and with a household that
  shares its grocery list). Tap an item for its price history, to rename it, delete a wrong price, put two
  names together ("Same item as…", remembered for later receipts) or choose where to buy it.
- The same product at two stores is matched by its barcode when the receipt prints one (a misread barcode is
  caught by its check digit), else by name. Organic and regular produce codes stay apart.
- Stores & picks: add, rename or remove stores, and for each aisle choose Cheapest, Just show prices, or
  Always one store (e.g. your butcher for Meat & Seafood). Produce, meat and bread only show prices by
  default, because quality differs; anything with a barcode is compared.
- Grocery list: under each item, where to buy it and its prices ("Cheapest at Giant $3.99 · ... $4.49",
  "Your store: ..."), and a By store button that groups the list by store.
- The receipt reader also keeps each line's code, regular price and discounts (paid = line price less
  "20% OFF -2.21"), and Giant's weighed produce gets its price from the weight line.
- Cereal, granola, pancake mix, crackers and freeze-dried fruit now go to Pantry (were Produce or Dairy).
- App cache v134. Server change: git pull and restart MealPrepAPI.

## 2026-12-18: Receipt reader: sideways photos and co-op style receipts

- A receipt photographed sideways read as nothing. The reader now takes a wide photo of a receipt as sideways,
  looks at it small both ways round and reads the way that gives real words; any reader (labels, lists) that
  gets almost nothing back also tries the photo turned.
- Dark-mode screenshots are now told apart by the text itself (light strokes on dark), not by how dark the whole
  picture is, so a slightly dim photo of a receipt on a dark table no longer gets flipped into white-on-black.
- Receipts that print the code first with squashed names (a co-op's "A2MilkWhole59oz", wrapped onto a second line)
  now read as whole names: "kerrygold butter sticks salted", "cascadian mixed berry cereal", "organic dark
  chocolate espresso beans". "2 @ 4.99" after its item (even with the @ misread) sets the count; "Reg. Price /
  You Saved", "20% OFF", "2/$5" and "Non-Profit Round Up" lines are no longer read as food. Brand words in
  normal-case names stay as printed instead of being "corrected" (Valley no longer becomes value). New shorthand:
  OG, DK, MXD, BRY, BTTRMLK, SHPHRD, SLTD, FD, HIM, BULK. Giant receipts read as before.
- Each read item now carries its line price (not stored yet; groundwork for comparing store prices).
- App cache v133. No server change.

## 2026-12-18: Photo and label readers run in the background

- Reading a photo no longer holds the app: the nutrition label, receipt, grocery-list screenshot, food screenshot,
  the recipe editor's Scan a label and the AI photo scan now run in the background while you keep using the app.
  A chip above the tab bar shows "Reading the ... 40%"; when it's done a toast and the chip say "Check it", and
  tapping opens the review sheet as before. Nothing opens by itself. Reads go one at a time (several can be queued),
  and the chip stays until opened or dismissed, so another toast can't lose a result.
- Log food → Take a picture → label: after both pictures a small sheet asks only the food name and meal. The entry is
  in the diary at once with the front picture and "Reading the label…" instead of calories. Check it opens the label
  sheet (with Servings you had) and fills the entry in. Closing or reloading the app mid-read leaves "Label not read":
  tap it, then Edit food has Read the label again (or type the numbers).
- Receipts and AI grocery scans add nothing until you review them (no placeholder rows), so unchecked guesses never
  land in My kitchen. Switching a scan between meal and groceries inside its review sheet still waits for the answer.
- App cache v132. No server change.

## 2026-12-18: Label reader: reads hard bottle labels several ways

- A Nutrition Facts panel on a curved, shiny glass bottle (white print on black, tilted) read as nothing. The reader
  is chaotic there: a number can read at one photo width and vanish at 10% less. `Label.readLabel` now reads the
  photo once as before, and when fewer than 5 key numbers come out it reads again at ten widths (inverted, scattered-
  text mode, plus three line-by-line passes: `Receipt.readPasses`) and `mergeLabels` keeps what any pass found (most
  common value when they differ; junk serving text dropped). The Birch Beer bottle now gives calories, fat, carbs and
  sodium; sugars, protein and serving size still need typing. Slower on a phone (shows progress). A clear label still
  takes one reading. The check sheet says when only some of it was read. App cache v131. No server change.

## 2026-12-18: Log food: pick the meal with one tap

- After choosing an item in Log food, the Meal dropdown is now a row of buttons (Breakfast, Lunch, Dinner, Snack,
  Drinks) under "Put it under", above the date, so the meal is chosen before **Log it**. It still starts on the
  usual meal for that food and the suggested portion follows the pick. Web only.

## 2026-12-18: Log food: take the nutrition label with the picture; pictures tie to the item

- Log food → Take a picture now asks "Nutrition label too?". **Take the label** photographs the Nutrition Facts panel,
  which is read on the phone (no AI, nothing uploaded). A check sheet shows the front picture, the name (pick from
  ready-made meals in the kitchen and recipe titles, or type it), brand, serving and every number. **Next** saves it to
  the food list and opens Log food on that food, so How many servings sets the calories. **Skip** is the old flow.
- A picture taken for Log food now ties itself to what was logged. A recipe: it joins that recipe's own photos (only
  your household sees it). A food (from a label, the food list, ready-made meals, typed in): it becomes the food's
  picture by name, so the kitchen, grocery list and ingredients show it. Everyone sees food pictures, so the sheet has
  a ticked box to turn that off; unticked it stays a private diary photo as before. A tied picture is no longer
  deleted with the diary entry.
- The label photo itself is not kept, only the numbers. No server change (no restart); app cache v130.

## 2026-12-18: Log food search ignores spacing; Creamed Chipped Beef (SOS) recipe

- Log food: 'cheesesteak eggrolls' now finds 'Cheese steak egg rolls' (and the other way round). Foods
  (`/api/foods`) also match with spaces and punctuation taken out of both the typed words and the name, tried when
  the normal word match finds fewer than 5; recipes in the same search do the same in the browser (`titleHas`).
  Plain word matches still rank first. Needs a `MealPrepAPI` restart; app cache bumped to v129.
- New recipe (added on the PC, not in the repo): Creamed Chipped Beef (SOS), 4 servings, all ingredients matched
  for the calorie estimate.

## 2026-12-17: Accounts, step 1 of 7 (server only; nothing changes in the app yet)

First step of backlog items 2 and 8 (real accounts, privacy by default). Plan: step 1 server accounts, 2 app
sign-in, 3 household 1 made ordinary + isolation fixes, 4 privacy switches and target choices, 5 delete / export,
6 retire the household-key sign-in, 7 security review.

- New: sign up and sign in with email + password (`/api/auth/*`), sessions per device with a list and sign-out,
  password change (other devices signed out), forgotten password by a 6-digit emailed code, email change and
  confirmation. Wrong tries are limited per email and per address, and kept in the database.
- Email: `server/mailer.py` sends by SMTP when `SMTP_HOST` is set in `.env`; otherwise codes are written to
  `data/mail.log` for the operator to pass on. Nothing was set up.
- Households and invites: an account can start a household or join one with a single-use 7-day invite code. An
  invite can name a person who has no sign-in, so they claim their profile (and diary) when they join.
- Moving over: `/api/auth/link` gives a person who is signed in the old way an account on the same profile.
  Their old sign-in ends, and their name can no longer be used with the household key.
- The old household key + name sign-in still works for everyone not yet moved (`LEGACY_AUTH=1`). A wrong or missing
  key no longer means household 1 when `API_KEY` is empty.
- Operators: `OPERATOR_EMAILS` (email must be confirmed) plus `ADMIN_PIN`. They see household counts only, and can
  allow scanning for an account or make a reset code. New settings are in `.env.example`.
- Fixed while here: the PIN and the old sign-in's wrong-try counters moved from memory into the database.
- Tested on a scratch copy at port 8771: sign-up/in, rate limits, reset, sessions, invites, claiming, isolation
  between two new households, the old sign-in and a second start with no changes.

## 2026-12-17: Getting ready for a public release (planning and legal drafts)

- Backlog: added items 4 (paid setup for the pre-release phase: LLC, Play account, domain, hosting), 5 (legal
  cleanup of the starter recipe library and app), 6 (paid photo scanning: subscription vs packs), 7 (growth
  plan with upgrade triggers), and 8 (privacy by default: everything personal is opt-in, with a "general
  profile" option instead of exact numbers).
- New `docs/legal/`: drafts of the privacy policy, terms of use and credits page, with placeholders for the LLC.
- Photo finder: Wikimedia Commons pictures are only kept if their licence allows commercial use (CC0, public
  domain, CC BY, CC BY-SA). All stored pictures already qualify, so nothing changes in the app today.
- Decided: subscription only for paid scanning; TheMealDB pictures will be replaced by AI-generated pictures
  made on the PC (backlog items 5 and 6).
- Photo finder: the TheMealDB key is now a setting, `MEALDB_KEY` in `.env` (empty = the free key, as before).

## 2026-12-17: Recipes page redesign for phones

- The top button is now **Add recipe**. If you've typed a search, the new recipe starts with it as its name
  (first letter capitalized).
- Under the search there's one row of chips you can swipe: **Filters** (with a count of the filters that are on; it
  turns dark when any are), then the categories as before.
- Sort, Good for and the quick filters (Under 30 min, Meal prep, High protein, Under 500 kcal) moved into a
  **Filters & sort** sheet. Its button shows how many recipes match as you tap ("Show 4 recipes"). Cancel, tapping
  outside or Escape leaves everything as it was. Reset sets the sheet back to Newest with no filters.
- A line under the chips says how many recipes are shown and how they're sorted, with each filter as a chip you can
  tap to remove, and **Clear all**, which clears the filters and the category but keeps your search.
- **Surprise me** is now a floating **Pick for me** button above the tab bar. It opens a **Picked for you** sheet
  straight away: the recipe, how many it was picked from, and Close / Another / Open recipe. It's hidden when nothing
  is shown.
- A search that finds nothing says **No "lasagna" yet** with an **Add "Lasagna"** button.

## 2026-12-17: Backlog

- Backlog: added item 3, a description on every item. No app changes.

## 2026-12-17: Sugar: natural vs added, with a daily limit

- The Food diary's calorie card has an **Added sugar** bar against a daily limit: 25 g for women, 36 g for men
  (American Heart Association). It turns red past the limit. **Natural sugar** (fruit, milk) shows as a number, with
  no limit. Health → Daily targets lists the limit.
- Sugar and added sugar are worked out for recipes, catalog foods and meal changes, like calories. Log food's typed-in
  entry, Edit food, the recipe editor and the label reader (its "Includes Xg Added Sugars" line) have both fields.
- Most foods only list total sugar. The app works out the added part from what the food is: sweeteners (honey and
  syrups too), sweets, liqueurs and sodas count as added; fruit, vegetables, plain milk and 100% juice count as
  natural; fruit in syrup, flavored yogurt and restaurant dishes count as half. Diary entries from before today have
  no sugar.
- A typed-in sugar total with no added part is split the same way, and a photo-scanned meal of a recipe takes its
  sugar from the recipe.

## 2026-12-17: Diary header, typing straight into sheets

- On a computer, opening a sheet with a text box puts the cursor in it, so you can type right away (**Log food**'s search too).
- The Food diary's greeting is now the person picker: tap the name. The date picker sits in the line under it
  ("Thursday, date, here's your day"), and other days keep the same greeting.
- On a phone the calorie ring sits beside protein, carbs and fat, and **Log food** is centered.
- **Log food**'s nutrition table starts closed.

## 2026-12-14: Server comes back after a reboot on its own

- The server, tunnel and backup tasks now run without anyone signed in; the server and tunnel start when the PC boots.
- The server is restarted if it stops, and restarting either task first clears out leftover copies.
- To apply on the PC: run `scripts\windows\install.ps1` again (admin PowerShell).

## 2026-12-13: Amount in Edit food

- **Edit food** in the diary now has **Measure** and **How many**, as in Log food. Changing either works out the
  calories and macros again and updates the amount in the name.

## 2026-12-13: Plan page week picker

- The button between the Plan page's arrows now names the week shown (This week, Next week, Last week, or its Monday's
  date). Tapping it opens a calendar to choose any week, with a **This week** button to jump back.
- A chosen week is now remembered up to a year ahead (was 60 days).

## 2026-12-13: Backlog

- Added `docs/backlog.md`: cooking for family and guests, and real user accounts. No app changes.
- Backlog: added item 3, tracking sugar against a daily allowance (natural vs. added). No app changes.
- Backlog item 1 (2026-12-17): decisions recorded (no account needed for family) and a proposed design for "who
  ate it", people without the app, guests and leftovers. No app changes.
- Backlog: real user accounts (item 2) now comes before item 1, with what item 1 needs from it. No app changes.

## 2026-12-13: Ready-made meals

- Meals you don't cook (a Factor or CookUnity box, food from family) can be added in one go: **Ready meals** in My
  kitchen, **Add ready-made meals** on the Plan page, or the last row of Plan a meal's **Ready to eat** tab (was
  "Leftovers"). Each meal gets a name, how many, and optional calories and macros. The use-by date can be the one
  printed on the tray. Nothing goes on the grocery list.
- **Add & plan days** (and **Plan days** on the Plan page's new **Ready to eat** card) gives each meal a day:
  free dinners first, a lunch when it won't keep until then. Every day can be changed before saving.
- Calories typed in are saved to the food list under the company's name, so **Log it** on the diary's menu (now
  shown for meals without a recipe too) opens with that meal's numbers, and next week's box can find them.
- Picking a meal in Ready to eat no longer adds "(all that's left)" to the message just because fewer were left
  than people in the household. It still says so when a typed-in number was cut down.

## 2026-12-13: Made meals are green, not crossed out

- On the Plan page and the diary's menu, a meal that's been cooked or eaten now has a green card and name instead
  of a faded, struck-through one. The "made" / "eaten" label is unchanged.

## 2026-12-13: "Already made"

- In Log food, the **Eating it** option is now **Already made**, since it's for any food cooked earlier (leftovers
  or a batch), not only leftovers. **Cooking it** is unchanged.

## 2026-12-13: "Make it now"

- In Log food, **I'm cooking it now** is now **Make it now**, and the "Not eating yet?" line above it is gone.

## 2026-12-13: Foods you type in are remembered

- Something added by hand in Log food (with calories) is saved to the food list, so next time it's found by
  searching. Untick **Save to the food list** for a one-off. Adding the same name again updates its numbers.
  It doesn't change recipe calorie estimates.

## 2026-12-13: One search box in Log food

- The Recipe / Food list / Custom tabs are gone. One box searches recipes and foods, with **Search online**
  and **Add it yourself** in the same list.
- A filter button beside it narrows to recipes or foods and browses restaurant meals and snacks.
- Meal and date show after you pick something, already filled in.

## 2026-12-13: Find foods from "Enter manually", and look up brands online

- Log food's recipe search now also lists foods (type "bagel" and the bagels show under the recipes), and
  the Custom tab's name box suggests foods so the numbers don't have to be typed.
- **Search online** (under a Food list search) looks up brand-name foods: USDA FoodData Central's branded
  foods, else Open Food Facts. A food you log from there is saved to our food list for next time (it
  doesn't change recipe calorie estimates).
- A jumbled spelling still finds the food ("begal" shows bagels).
- Optional `FDC_API_KEY` in `.env` (free from api.data.gov): the shared demo key only allows about 10
  searches an hour, after which only Open Food Facts answers.

## 2026-12-13: Recipe calorie estimates find more ingredients

- Ketchup, mint, bean sprouts, red pepper flakes, red/green bell peppers, potatoes, strip steak, crawfish,
  snow crab and daikon now match the right food (they matched catsup only by that name, candy, Brussels sprouts,
  corn flakes, banana peppers, potato skins, a lean-only steak, or nothing).
- Heavy cream by the cup is weighed as liquid cream, not whipped cream (it read about half).
- Barbecue sauce no longer matches pulled pork in barbecue sauce.

## 2026-12-13: Edit item stays open when you pick where it's stored

- Tapping Fridge / Freezer / Pantry only selects it now; the sheet stays open and the move (with its
  new use-by date) happens on Save. Cancel leaves the item where it was.

## 2026-12-13: "Upload a picture" in Log food

- The Log food chooser's second button now reads **Upload a picture** (was **Upload a screenshot**). Nothing else changed.

## 2026-12-13: Suggested meals on the Plan page

- The Plan page lists **Suggested meals** above the week: ones you have everything for, then ones you have some
  of, then your usual ones. Tap one to plan it on the first day without a dinner.
- **Try something new** there switches to meals you've never had, and **Fill empty dinners** follows it.

## 2026-12-13: Meal ideas start with what's in the kitchen

- Ideas, the Plan a meal list and **Fill empty dinners** now suggest meals you have every ingredient for first,
  then meals you have at least half of (even if not enough), then your usual ones. Mains and meal prep come before sides, desserts
  and drinks, and among those, what was eaten or planned in the last week waits behind the rest.
- **Fill empty dinners** plans mains only.
- Recipes you've never had and have less than half of are left out until you tap **Try something new** (on the
  Ideas card and the Plan a meal sheet), which shows only recipes you've never had, fewest things to buy first.
- Ideas and the Plan a meal list say **have everything** or **need 3**. Water, ice, salt, pepper and optional
  ingredients aren't counted.

## 2026-12-13: Cheese and sour cream count right in calorie estimates

- Monterey Jack, Pepper Jack and Colby Jack are weighed as Monterey cheese, and Oaxaca as whole-milk mozzarella.
  They were weighed as queso fresco before.
- Plain sour cream, cheddar and other foods weigh as the regular kind. Light, reduced-fat, nonfat or fat-free
  versions, and cheese spreads, are only used when the ingredient asks for one.

## 2026-12-13: Recipe steps live in Start cooking

- The recipe page no longer lists the steps: **Start cooking** shows them one at a time. A recipe with no steps
  still says so, with the link to add them.

## 2026-12-13: Swipe meals on the Plan page

- Meals on the Plan page swipe like food rows: left removes it from the plan, right is **Made it** / **Ate it**.
- Tap a meal for Made it, Reheat, Open recipe, Open this day in the diary and Remove. The row's ✓, ✕ and flame
  buttons are gone.

## 2026-12-12: Add a meal: eating it or cooking it

- A meal card's **Add** has **I'm cooking it now** (today only). Picking a recipe there, or any recipe under
  Enter manually, shows **Eating it** (the default) or **Cooking it**.
- **Cooking it** asks how many servings you're making, puts the meal on today's menu (nothing added to the grocery
  list) and opens the step-by-step view. Nothing is logged until you tap **Log it**, which goes to the same meal. The week's grocery button skips
  it. Server change: restart `MealPrepAPI`.

## 2026-12-12: Leftovers: plan them, thaw and reheat them

- **Plan a meal** now asks **Cook it** (shop for it and cook that day, as before) or **Leftovers**. Leftovers
  lists the cooked meals in My kitchen (how many are left, already planned, fridge or freezer). Picking one puts it on
  that day with nothing added to the grocery list, and sets those servings aside on the kitchen row.
- On a leftovers day, **Ate it** takes the servings out of the kitchen meal (Undo puts them back).
- After **Made it**, an **Any leftovers?** sheet saves what's left as servings (fridge or freezer, and how it's
  put away: container, vacuum sealed, freezer bag, foil). **Save & plan a day** goes straight to planning them.
- **Reheat** (plan rows, On the menu, and a kitchen meal's **How to thaw and reheat**) gives thaw and reheat steps for
  the food (breaded like chicken parm, soups, bakes, pasta, rice, pizza, meat), where it is and how it's packed, plus
  the 165°F rule. Frozen leftovers planned for tomorrow get a reminder on today's diary to move them to the fridge.
- **Serve with**: a recipe's note for its leftovers (e.g. "cook fresh spaghetti"), editable in the reheat sheet or the
  recipe editor, and a hint with the scaled amount of pasta, rice or bread the recipe uses, in case it wasn't kept.

## 2026-12-12: Kinds for chips, ice cream and popcorn

- **Chips**, **Ice cream** and **Popcorn** have a Kind picker (flavor or type), like apples: one row on the list
  instead of one per variety. Baking chips (chocolate, butterscotch...) are left alone.

## 2026-12-12: Browse restaurant meals and snacks

- **Log food → Food list** has a group picker: restaurant meals by cuisine, and snacks by kind. Before, those
  dishes only showed up if you searched for them by name.

## 2026-12-12: Opened items keep less long

- A kitchen item's edit sheet has **Opened yet? Sealed / Opened** (with the day) for foods that keep less once open:
  yogurt, milk, cream, juice, cheese, deli meat, bacon, tofu, broth, sauces, cans and jars. Opening it brings the
  use-by closer (opened yogurt: about 7 days), never later. Back to Sealed puts the normal date back.
- Using some in a recipe (Made it), or lowering how much is left, marks it opened automatically. Undo on Made it
  seals it again.
- Tap an item: **Opened it** marks it opened today (with Undo). Select mode has an **Opened** button for several
  at once. Rows show "opened Dec 12".

## 2026-12-13: Same gestures on every food row

- **My kitchen**, **Use soon** (Food diary) and the **Grocery list** now work the same way, and the buttons on
  each row are gone (kitchen Freeze / ✓, grocery ×):
  - **Swipe left**: remove it (red, with Undo).
  - **Swipe right**: move it along (green). Kitchen and Use soon: add it to the grocery list (it stays).
    Grocery: got it, into the kitchen (the tick box still works too).
  - **Tap**: one menu with everything: Used it up / Ate one, Freeze or Thaw, Add to grocery list, Share, Edit
    details, Tossed it (grocery: Got it, Share, Edit details, Remove).
  - **Double tap**: straight to Edit details.
  - **Press and hold** (My kitchen): select several, as before.
- The kitchen Edit sheet no longer repeats Tossed it / Used up / Buy again; they're in the tap menu.
- Removing a kitchen item goes through `/api/fridge/batch`, so Undo also restores a meal's set-asides.

## 2026-12-12: Add a photo to a logged food

- Tap an entry on the **Food diary**: the edit sheet has **Add a photo** (or **Change photo**). It's kept when you
  tap **Save**, and shows as the entry's picture. For a recipe you can reopen it to share the photo on the recipe.

## 2026-12-12: Swipe items off Use soon

- On the Food diary, swipe a **Use soon** row left or right to remove it from your kitchen (spoiled, thrown out).
  An **Undo** button takes the row's place for 5 seconds.

## 2026-12-12: Log food asks picture, screenshot or manual

- **Log food** (and **Add** on a meal card) offers **Take a picture**, **Upload a screenshot** or **Enter manually**.
  The separate **Snap a meal** button is gone.
- A picture is recognised by photo scanning where it's turned on; otherwise it's attached to a typed entry.
- A screenshot is read on the device (no AI) and fills in calories, protein, carbs and fat to check. One with no
  numbers goes to photo scanning where that's on.

## 2026-12-12: Nutrition audit script and skill

- `tools/nutrition_audit.py` (read-only, GET only) lists recipes with no calories, missed ingredients, no serving
  size or missing macros, recipes another household owns, and catalog foods by source.
- `.claude/skills/nutrition-audit` tells Claude how to run it and fill the gaps through the API (backup first,
  nothing into git, weighing gotchas). Data filled in today: 175 recipes fixed, 77 catalog foods and
  627 restaurant dishes added (data only, not in the repo).

## 2026-12-12: Recipe owners can remove shared photos

- On your own recipe, tap someone else's photo in **Photos from everyone** (or use Remove on the main photo) and
  choose **Remove from recipe**. It comes off the recipe with its votes, but isn't deleted: it stays in the photos
  of the household that shared it.
- Server: `POST /api/recipes/{rid}/photos/{pid}/remove`.

## 2026-12-12: Meals say when, categories say what

- Logging no longer goes by the recipe's category. The meal is the card you tap Add on; otherwise it's where
  you last logged that recipe; otherwise Drinks for drinks and cocktails, or the time of day.
- The portion suggestion follows the meal picked.
- New **Drinks** card in the Food diary, with no calorie budget of its own (it still counts in the day's total).
- Categories are now Mains, Sides, Snacks, Desserts, Baking, Smoothies, Drinks, Cocktails and Meal Prep.
  Existing Breakfast, Lunch and Dinner recipes moved to Mains, and "Juices & Smoothies" split in two.
- Recipes can be marked **Good for** breakfast, lunch, dinner and/or snack: filter the recipe list by it, and
  "Fill empty dinners" picks from recipes good for dinner.

## 2026-12-12: Share photos and vote for the best one

- Recipe pages have a **Photos from everyone** strip under the main photo. Tap **Share yours** to add how
  yours turned out: every household can see it. Tap the heart on your favourite. The photo with the most
  votes becomes the main photo for everyone, and wears a "Top pick" badge.
- Everyone gets one vote per recipe or food. Voting for another photo moves your vote, and tapping your heart
  again takes it back. Tap a photo to see who shared it and how many votes it has.
- When nobody has voted yet, the cover the recipe's owner picked stays. Once people vote, the votes decide.
  The owner choosing a cover counts as their vote, so it settles a tie.
- A photo from your food diary can go on its recipe: **Share this photo on the recipe** when editing the meal.
- Food pictures (rice, basil...) work the same way: uploading adds a picture to vote on instead of replacing
  the old one, and the most-voted one shows on the grocery list, kitchen and recipes.
- Your household's own photos can be shared, stopped sharing or deleted from the photo's sheet.
- Server: `photo_votes` table, `photos.shared` and `photos.profile_id`, `POST/DELETE /api/photos/{id}/vote`,
  `POST /api/photos/{id}/share`, `GET /api/items/photos`.

## 2026-12-12: Pick whose day to look at from a dropdown

- The row of name buttons on Food diary and Health is now one dropdown that looks like the old selected badge.
  It starts on you.

## 2026-12-12: Calmer recipe ideas, with back and forward

- Ideas (Food diary and Ideas & notes) now have ‹ › arrows, in place of Shuffle, so you can go back to one you saw.
- They turn over every 20 seconds with a soft fade, and wait a minute after you press an arrow. They also
  wait while the mouse is over them.
- They no longer reshuffle every time something changes on the PC.
- Recipes eaten in the last week or already planned stay out, unless there aren't enough others.

## 2026-12-12: New people choose their household

- Creating a profile from an invite link now asks: **Start my own** household (the default) or **Join** the
  inviter's. An invite made for a specific household (Add a household, New invite link) starts on Join, as does
  adding a person on a device already in one.
- A new household shares nothing with yours and needs no owner PIN (at most 10 new ones a day). You can still
  change its sharing or remove it under Manage households.
- If someone who started their own household opens the old invite link again, the join screen offers **Back to
  the household I started**.
- Server: `POST /api/households/start`.

## 2026-12-12: Checkboxes sit beside their labels

- A long checkbox label (e.g. Invite someone's photo scanning) no longer drops under its box; the text wraps
  next to it.

## 2026-12-12: Recipe style guide

- `docs/recipe-style-guide.md`: how to write ingredients and steps (step formula, standard cooking and baking
  words, heat words, done signs, blank template), with formats the app's parser reads.

## 2026-12-12: Restaurant dishes in the catalog; footer buttons stay together; ingredient taps

- `POST /api/foods/label` with `restaurant: true` stores a restaurant dish (`source='restaurant'`, `food_group` =
  "Restaurant · Italian" etc). The diary's Food list finds it; `_match_foods` never uses one for a recipe
  ingredient, and search ranks them with USDA foods (by match) so "chicken" still suggests chicken first.
- Sheets: Cancel and the buttons after it (Save, Log it...) are one group (`.foot-btns`, made in `sheet()`), so on a
  phone they wrap to the next line together instead of Save dropping under Cancel.
- Recipe page ingredients: only the box ticks an item off; tapping the amount or name opens the item sheet
  (picture, amount, item, Edit food details), like tapping its picture.

## 2026-12-12: Simpler diary rows, drag between meals

- Each diary row shows a picture (the meal photo, the recipe's, or the food's item picture), the name and the
  calories (plus servings and any ingredient changes), with ✕ beside it. The pencil and meal drop-down are gone.
- Tap a row to edit it: recipes open Edit meal (now with Meal and View recipe), other foods open Edit food
  (name, meal, calories, macros, note).
- Press and hold a row (or drag it with a mouse) and drop it on another meal's card to move it.
- Log food no longer shows an empty box when a recipe has no suggested portion.
- My kitchen: bought items no longer carry an "Item" badge (homemade meals keep "Meal").

## 2026-12-12: Type the servings; switching meals keeps them

- Log food: changing Meal (Lunch, Snack...) no longer resets the servings, the ingredient changes or a food's
  amount. Only the suggested portion updates.
- The number between − and + can be tapped and typed (1.5 or 1 1/2): Log food, Edit meal, a recipe page's
  servings and My kitchen's containers.

## 2026-12-12: Plain beers added to the drinks

- Seven beers (American light and regular averages, ultra-light, light and American lagers, craft IPA, imperial
  IPA/stout; 12 fl oz, typed kcal and carbs) added to `Cocktails` with the `beer` tag through `POST /api/recipes`.
  Style entries use the middle of each range. Data only, nothing added to the repo.

## 2026-12-11: Edit food (package size, serving, nutrition for the item itself)

- Recipe page → tap an ingredient's picture → **Edit food details** opens the catalog food that ingredient is
  weighed against (a "Which food" picker when several match). Name, package size (the 12 oz in the can; other sizes
  already on the food are kept), serving size and weight, and every nutrient per serving. Saving changes the food
  for every recipe; a name with no match starts a new food. Anyone can edit (the catalog is shared).
- `GET /api/foods/match?item=&prep=&unit=` (the foods `_match_foods` picks), `PUT /api/foods/{id}`. per100/portions
  follow the edit (changed nutrients, or all when the serving weight changed). `foods.edited`=1 makes
  `importer/import_usda.py` skip that food, so a re-import doesn't undo it. Needs a MealPrepAPI restart (new column).
- Not browser-tested (the test browser was busy); the endpoints were tested with curl on a scratch server.

## 2026-12-11: Non-alcoholic drink recipes added

- About 50 non-alcoholic drinks (iced teas including Arizona-style and the bottled Arizona Green Tea with Honey from
  its label, lemonades, agua frescas, mocktails, sodas and floats, infused waters, hot drinks) added to `Drinks`
  through `POST /api/recipes`. Data only, nothing added to the repo.

## 2026-12-11: Cocktail and beer drink recipes added

- About 105 classic mixed drinks and beer drinks (whiskey, vodka, gin, rum, tequila, brandy, wine and sparkling,
  liqueur, shots, and beer drinks such as michelada, shandy, black and tan) added to the existing `Cocktails`
  category through `POST /api/recipes`. Each has typed kcal per serving. Data only, nothing added to the repo.

## 2026-12-11: Frying oil counts only what the food soaks up

- An ingredient can have an "Amount eaten" (recipe editor, shown on oil rows): calories use it, while the written
  amount (a quart of frying oil) stays what's cooked with and goes on the grocery list. 0 = none of it.
- With none set, oil for frying (prep says fry, or a cup or more in a recipe whose steps fry) counts 1 tbsp a
  serving (no more than the recipe uses). The recipe page says how much oil was counted.

## 2026-12-11: Every-day meals put running-low food on the grocery list

- A kitchen item an every-day meal uses goes on the grocery list (one full container, note "running low") when it
  runs out within 7 days (`LOW_DAYS`), or when a meal uses up the last of it. Once per purchase: taking it off the list
  keeps it off; stocking it again (`_stock`) clears `item_use.listed`.

## 2026-12-11: Same clean look for Change ingredients, food portions and pick lists

- Change ingredients (recipe page, cook mode) keeps its calorie line in the footer next to Done.
- Log food → Food list: "How many" in the servings card, nutrition as a rounded table with calories highlighted,
  and the calories in the footer next to Log it.
- The recipe and food search lists in Log food and Plan a meal are rounded cards (`.picklist`); Plan a meal shows
  the chosen recipe in a card.

## 2026-12-11: Change an ingredient's amount; Log food gets the new look

- Every ingredient's amount is a pill you can tap to change ("2 tbsp" → "1 tbsp"), extras too. It's stored as a swap
  to the same ingredient (`swap[key].item` has the same key), which the server now treats as just a new amount:
  the row keeps its variety, prep and food match. The recipe page tags it "changed"; summaries read "1 tbsp olive oil".
- Log food (recipe): Servings card like Edit meal, "Change ingredients" as a rounded panel with a chevron and the
  changes underneath, and the calorie count pinned in the footer next to Log it.

## 2026-12-11: Cleaner Edit meal / Change ingredients sheet

- Servings eaten sits in a tinted card; ingredients are one rounded list under an "Ingredients" label (with a
  change count). Amounts are small pills, a name's "(…)" note is set smaller, and Swap / Skip are a quiet pill pair.
- Swapped rows and extras get an accent edge; extras show as rows with a Remove button. "Add an extra" has its own
  label, and the unit dropdown no longer gets cut off.
- Edit meal keeps the calorie line in the footer next to Save, so it stays in view while scrolling
  (`modsEditor(..., { kcalEl })`).

## 2026-12-11: How much is left, spoonfuls from a jar, every-day meals and run-out dates

- Kitchen items remember their full container (`fridge.full`, set when stocked from a measured amount). A small bar
  shows how full it is; the Edit sheet has Full container and How much is left? (Full / ¾ / ½ / ¼ / Almost out sets Qty).
  Buy again and Used up + buy again add a full container, not what's left.
- Pack sizes count as weights: "1 × 4 oz jar" compares with a recipe's ounces, and what's left is written as a
  fraction of the jar or exactly in ounces ("15.83 oz"), so a teaspoon at a time isn't rounded away.
- "Recipes measure it another way?": 2 tbsp = 1 oz. Kept per food (`item_use`, survives rebuying), so a recipe's
  tablespoons come off a jar's ounces when planning and on Made it. A container size seen once is used for the next
  "2 jars".
- Plan a meal → Every day from this date. The plan keeps two weeks of it ahead, and past days are counted as made
  (taken out of the kitchen). Removing one asks Just this day or Stop every day. Kitchen items an every-day meal uses
  show when they run out ("Runs out Dec 24 (13 days)").

## 2026-12-11: Unit dropdowns sorted A-Z

- Every unit dropdown (amounts, serving size, package unit, comes-in) lists its units alphabetically (`AZ` in `web/app.js`). "no unit" stays first.

## 2026-12-11: Label package is a size, a unit and a container

- Scan a label → Package is now a size box, a weight/volume dropdown (oz, fl oz, lb, g, kg, ml, l) and what it comes in (can, jar, bag...). The server stores it as "15 oz can" (`_label_package`), the form the estimate reads for a bare "1 can".

## 2026-12-11: Clear button on the recipe search

- The recipe search box has an X that clears it. Leaving Recipes (another tab, or opening a recipe) clears the search; the 5 s refresh doesn't, so typing isn't interrupted (`render` in `web/app.js`).

## 2026-12-11: Serving size is a number and a unit too

- The recipe's Serving size and the label sheet's Serving size are now a number box and the unit dropdown; the server cleans both (`units.norm_text`). Added serving, bowl and plate to the units, so "1 bowl" can be picked.
- CLAUDE.md: test locally on port 8771; 8770 is the live API and the tunnel.

## 2026-12-11: One set of units everywhere, cleaned on the server

- New `server/units.py`: the one list of units (the app's `UNITS` is the same list, singular in the dropdown,
  written "2 cups" / "1 cup" after the amount). Every amount the server saves goes through it: recipe ingredients,
  grocery adds and edits, kitchen adds and edits, and the amounts planning a meal writes. "teaspoon", "Tbsp.",
  "Lbs" become tsp, tbsp, lb; words that aren't a unit ("12 ounce cup", ", chopped", "(8 oz)") move to the prep or
  the note. Pack and piece sizes stay as the unit ("15 oz can", "4 oz each") so the calorie estimate still weighs
  them, and they read "2 × 15 oz can". "half a bag" = 1/2 bag, "a pinch" = 1 pinch.
- Once at start-up (`meta` units_v1) the saved ingredients, grocery list, kitchen, and the meal-plan links
  (grocery_plan, plan_use) are cleaned the same way, so taking a meal off the plan still finds its amounts.
- The unit dropdowns only offer the list (plus a size like "15 oz can"); a recipe's odd units are no longer added
  to it. A merged grocery amount ("2 cloves + 1/2 large") stays as it is unless you fill the boxes in.
- Amount boxes use the normal keyboard again: the phone number pad has no / or space, so 1 1/2 could not be typed.
- The estimate reads a weight in the prep note ("1 1/2 cups", "6 ounces") and converts fl oz, ml, l, pint, quart,
  gallon and kg.

## 2026-12-11: Amounts are a number plus a unit dropdown

- Everywhere you typed an amount (grocery add/edit, My kitchen edit, scanned items, label food, meal changes, leftovers, the recipe ingredient sheet and rows) is now a number box and a unit dropdown, so units are always ones the app can convert. Recipe rows no longer have Other. Saved odd amounts (such as 15 oz can) stay selectable. Added container and each.
- Loose amounts are cleaned up (`fixIng` in `web/app.js`): "2 tsp" in the amount box with a "12 ounce cup" unit now shows 2 / tsp with "12 ounce cup" moved to the prep note. This runs on recipes opened in the editor, the quick-add box, pasted recipes/lists, the ingredient sheet, label food and the grocery Add a list box (extra words go to the note). The unit dropdown no longer lists other recipes' odd units.

## 2026-12-11: Camera or photos when adding a picture on a phone

- Scan a label, receipt, list screenshot, "Upload my own", the recipe cover and step pictures now ask first on a
  touch device: **Take a photo** (opens the camera) or **Choose from photos**. Android only showed the gallery before.
  Desktops still open the file picker straight away. Multi-file and video inputs are unchanged.

## 2026-12-11: Taking a meal off the plan takes its groceries off too

- Removing a planned meal (Plan page, or "Didn't have it" in the Food diary) now also takes back what it put on
  the grocery list. A row only that meal needed is removed; a row shared with another meal or a manual add just
  loses this meal's amount (garlic 3 cloves → 1 clove). Ticked items stay. Its kitchen set-asides were already
  freed. The confirm says how many items come off, and the toast says what changed.
- Server: new `grocery_plan` table links grocery rows to the planned meals that added them (`_shop`);
  `DELETE /api/plan/{id}` runs `_unshop` for meals not yet made; `GET /api/plan` adds `grocery_n`.
  Meals planned before this change have no links, so their items stay on the list.

## 2026-12-11: Scan a nutrition label; search foods in the recipe quick-add

- Recipe editor → Ingredients → **Scan a label**: photo of a package's Nutrition Facts. Read on the device
  (`web/label.js`, the same Tesseract reader as receipts, no AI). A sheet shows the food name, serving size and
  grams, package size and every nutrient to check, plus the amount for this recipe; Add ingredient saves the food
  to the food list (`POST /api/foods/label`) and adds the row. Recipe calorie estimates then use the label's numbers.
- The quick-add box ("Add: 2 cups flour, sifted") now has the food dropdown: it searches the food part of what's
  typed, and picking one keeps the amount.

## 2026-12-11: Households can share the kitchen, grocery list and recipes

- Add a household is now one sheet: name, which lists it shares with yours (kitchen, grocery list, recipes),
  optionally people of yours to move there, and the owner PIN. It then shows "Invite people to <name>": one
  link for everyone in that family (with an optional photo-scanning token), and a note that once someone has
  joined they can invite the rest from their own Settings → Invite someone.
- Manage households: each household shows what it shares, with a Sharing button to change it.
- Server: `households.share_kitchen/share_grocery/share_recipes`. A shared kitchen or grocery list is household
  1's rows (`kh()`/`gh()`); turning sharing on moves the household's own rows in (grocery rows merge),
  turning it off leaves the list with the owner and the household starts an empty one. Recipes stay a library
  everyone reads; sharing households (and the owner) may change each other's and keep one set of favourites
  (`rgroup()`/`rh()`). New `POST /api/households/{id}/sharing`; `POST /api/households` takes `share`;
  `GET /api/household` returns `shared`/`shared_with`, shown in Settings → Invite someone. A shared list is one pool: every household sharing it (and the owner) sees
  the same rows, and the copy says so. Cache v83.

## 2026-12-11: Health timeline, clearer weigh-in, details in a sheet

- Health: a Timeline card (2 weeks / 30 days / 90 days) with weight, calories stacked by meal against the
  target (a shaded 90-110 % "on target" band, ▲ on days over it) and protein/carbs/fat as % of target, on one
  shared day axis. Pointing at a day lists its weight, calories and every meal; tapping opens that day's diary.
  Arrow keys move between days; "Show as a table" has the same numbers. Chart colours are their own validated
  set (`--tl-1..7`), since the meal colours are too close together for a chart.
- Weight: the form says "Today's weight" with a "Log today's weight" button, says if today is already logged,
  and the date moved to a small "Weighed on another day?" field (label and button follow it).
- The details form (name, height, weights, pace, activity) moved into an "Edit my details" sheet; the page
  shows a one-line summary. Cache v81.

## 2026-12-11: Today and Food diary are one page; a friendlier look

- **One home page.** Today and Food diary merged into **Food diary**, first in the sidebar and the phone tab
  bar. Old `#/today` links land on `#/diary`. Today it greets you ("Good afternoon, Alex"), shows the
  calorie ring, one card per meal (Breakfast, Lunch, Dinner, Snack) with its own **Add** button, what's on the
  menu (Made it / Log it / take it off the plan), what to use soon, ideas and the last 30 days. Other days
  show the same thing without Use soon and Ideas. Empty meals ask instead of hiding ("What's for dinner?").
- **Less techy, more inviting.** Rounded type: Nunito for text, Fredoka for headings and numbers, kept in
  `web/fonts` (SIL OFL, licences beside them), so there is no outside request. A warmer cocoa dark theme
  replaces the cool slate one. Each nav page has its own colour in an icon bubble. Meals get emoji and
  colours. The macros get one colour each, with an encouraging line above them. Labels use normal case
  instead of SHOUTY CAPS. The "Live" pill is now a quiet green dot; Offline still says so.
- Cache v80.

## 2026-12-11: Lighter on the GPU when switching pages

- Switching pages made other apps on the PC (a Discord call or stream) stutter. Every card, day and recipe
  tile had `backdrop-filter: blur()`, so a page switch had the GPU blur dozens of new layers at once. Those
  surfaces are mostly opaque, so the blur barely showed: removed. It stays on the few fixed bars and sheets.
- The page gradient moved from `background-attachment: fixed` (repaints the whole page on scroll) to a fixed
  `body::before` layer. Same look. Cache v79.

## 2026-12-11: Diary servings you can see and change

- Food diary: a recipe entry always shows its servings ("1 serving (1/4 of the recipe) · 1039 kcal"); tapping
  the servings opens Edit meal, whose stepper changes them and the calories follow. The pencil's tooltip says so.
- What a serving is: the recipe's serving size if set ("1 serving = 1 sandwich"), else its share of the batch
  ("1/2 serving = 1/8 of the recipe, which makes 4"), under the stepper in Edit meal and Log food.
- Server: `GET /api/diary` adds `recipe_servings` and `serving_size` from the recipe (the app works without
  them until the PC restarts). Cache v78.

## 2026-12-11: Plan day opens the diary

- On the Plan page, a day's header (date and kcal) is a link to the Food diary for that day
  (`#/diary/<date>`; today goes to `#/diary`). The rest of the card is unchanged. Web only; cache v77.

## 2026-12-11: Meal changes (skip, swap, extras)

- Food diary: a pencil on a recipe entry opens Edit meal (servings, Skip / Swap per ingredient, Add an extra,
  live "2324 → 1183 kcal"). Log food has the same editor under "Change ingredients". Recipe page and cook
  mode: "Skip or swap something" / Changes; Made it, Log it and Add to grocery list follow them.
- Swap suggests My kitchen items first (`GET /api/recipes/{id}/swaps`: light mayo for mayonnaise), else a
  catalog food or typed text. "Make these my usual" saves them per person and recipe (`recipe_usual`,
  `GET/PUT /api/recipes/{id}/usual`), applied the next time (also to quick logs that send no `mods`).
- Server: `diary.mods`, `mods_delta`/`_apply_mods`/`_recipe_nutrition`, `POST /api/recipes/{id}/mods/preview`;
  `/made`, `/plan/{id}/made` and `/shop` take `mods` (skipped items stay in the kitchen, a swap's kitchen row
  is used first). `estimate_nutrition` split into `_ing_nutrition`.
- Better matching: `clean_item` also drops an unclosed "(note" and a "; ..." tail; aliases for mayo and
  bacon, tried on every shorter word set ("applewood smoked bacon" → pork bacon, not meatless). The Turkey
  Club estimate went from 428 to 1102 kcal a serving (bacon and mayo were missed or matched to yogurt).
  Cache v75.

## 2026-12-11: Recipe photo in the editor

- The New/Edit recipe page has a photo tile next to the name: tap it to pick a picture (preview shows at
  once). On Save it uploads (`POST /api/photos` with `recipe_id`) and becomes the cover; it wins over an
  imported page's photo. Edit shows the current cover. Web only; cache v74.

## 2026-12-11: Remove a planned meal from the diary

- The Food diary's Planned list has a ✕ per meal that, after a confirm, removes it from that day's plan
  (DELETE /api/plan, same as the Plan page; set-aside kitchen stock is freed). Planned meals never counted
  toward the day's calories; only logged entries do. Web only; cache v73.

## 2026-12-10: Move a diary entry to another meal

- Each Food diary entry has a small Breakfast/Lunch/Dinner/Snack picker next to its remove button; changing
  it moves the entry to that meal (uses the existing PUT /api/diary). Web only; cache v71.

## 2026-12-10: Log food picks the recipe's meal

- Logging a recipe now sets the Meal to the recipe's category (Breakfast/Lunch/Dinner/Snack) instead of
  guessing from the time of day, which picked Snack late in the evening. A planned meal's slot, or a meal you
  pick yourself, still wins; the time of day is only the fallback. The suggested portion is always sized to the
  recipe's own meal budget (a Lunch recipe uses the lunch budget even if logged as a snack). Web only; cache v70.

## 2026-12-10: Log food buttons in the footer

- The Log food sheet's Pick another / Log it buttons now sit in the pinned footer row under the line, with
  Cancel (Pick another on the left), so there is one button row instead of two. The kcal total moved under
  "Servings eaten", and the suggested-portion banner reads as one sentence on phones (it was split into
  columns) and says "1/4 serving", not "servings". Other sheets already kept their actions in the footer.
  Web only; cache v68.

## 2026-12-10: Log food starts at 1 serving

- Logging a recipe now always starts the "Servings eaten" stepper at 1. The suggested portion banner is still
  shown as a hint but no longer changes the starting count. Web only; cache v67.

## 2026-12-10: servings step by whole numbers

- The recipe page's servings − / + now goes 1/2, 1, 2, 3, 4… (no more 1 1/2). A fractional count snaps to the
  next whole number. Web only; cache v66.

## 2026-12-10: recipes sorted newest first

- The Recipes page now sorts by Newest (most recently added first) by default, and Newest is the first choice
  in the sort menu. A sort you pick yourself is still remembered. Web only; cache v65.

## 2026-12-10: new recipe from Log food

- The Log food sheet's Recipe tab has a "New recipe" button next to the search. It closes the sheet and opens
  the New recipe page, with whatever you typed in the search as the recipe's name. When a search finds nothing,
  the list offers to make that name a new recipe. Web only; cache v64.

## 2026-12-10: edit an ingredient from the recipe page

- Every ingredient row on a recipe page has a picture slot. An empty one shows a faint image icon. Tapping it
  opens an ingredient sheet: find a picture online, upload or paste your own, or remove it (the preview updates in
  place). On your own recipes it also edits the amount, unit, item and prep, saved with Save. Tapping the rest of
  the row still ticks it off. Web only; cache v63.

## 2026-12-10: clearer nav counts

- The sidebar says what each count means under the label ("7 to buy", "2 expired", "2 use soon") and shows a
  pill for each with an icon: cart for grocery, red ✕ for expired kitchen food (gently pulsing), amber clock for
  food to use soon. The phone tab bar keeps one bubble per tab, red when anything in the kitchen has expired.
- Server: `/api/version` also returns `fridge_expired` (kitchen items past their date). Restart MealPrepAPI; cache v62.

## 2026-12-10: a celebration at the end of cook mode

- The cook mode "All done" page bursts confetti from the chef badge, then a green check stamps on and two rings
  ripple out. Below it are tiles for the steps done, how long you cooked (when the time is between 1 min and 8 h)
  and the servings, plus a ticked chip for each phase. The finished progress bar glows. With reduced motion on,
  the page doesn't move. Web only; cache v61.

## 2026-12-10: type the grocery count

- The "How many" box in the add-to-grocery/kitchen sheet is now a number field: tap it and type a count, or
  use − / + as before. A blank or zero entry goes back to the last count when you leave the box. Web only; cache v60.

## 2026-12-10: how a kitchen item was packaged

- Kitchen items have a **packaging** (Fresh, Bag, Frozen pack, Can, Jar, Box): chips in the edit sheet and a
  "Packaging" choice when adding from a food suggestion. It changes the use-by date: a frozen pack keeps ~8 months
  and moves to the freezer when picked, a can ~2 years in the pantry (4 days once opened in the fridge), a jar
  or box a year. Names that say it ("Frozen peas", "canned tuna") and the grocery Frozen aisle set it on their own.
  The row shows it after the food kind.
- Server: `fridge.package`, `shelf_life.PACKAGES` / `with_package` / `guess_package`. Restart MealPrepAPI; cache v59.

## 2026-12-10: search My kitchen

- The add box on My kitchen also searches: typing filters the list by name, description and food kind,
  and food suggestions still appear for adding. Empty sections hide, and "Nothing here matches" shows when no
  item fits. Esc or adding something clears it. The filter stays through refreshes and select mode
  ("Select all" picks only the matches; "Show all" clears it). Web only; cache v58.

## 2026-12-10: no duplicate food suggestions

- Food suggestions (grocery list, My kitchen, recipe ingredients) show each short name once. Typing "marina"
  used to list "Pasta sauce" twice (regular and low sodium). Now only the best match shows. The search asks
  for 20 foods and keeps up to 8 after removing repeats. Web only; cache v57.

## 2026-12-10: no sex picker when joining

- New user on the join screen asks only for a name and password. Sex is set with the other details on Health
  (new profiles start as Female, as before). The welcome toast points there. Web only; cache v56.

## 2026-12-10: one sign-in card

- The join screen is one card with a **Sign in / New user** toggle instead of two separate cards. New user adds
  the sex picker and the button becomes "Create my profile". `GET /api/profiles` now says `has_password` per
  person (never the hash). Restart MealPrepAPI; cache v54.

## 2026-12-10: sign in with your name and password

- The join screen no longer lists people to pick from. You **sign in** with your name and your own password,
  or make a new profile with a password (4+ characters). A device whose sign-in ends (password changed or reset,
  moved to another household) goes back to sign in.
- **People who existed before** have no password yet: the first sign-in with their name sets it, so everyone
  should sign in soon. The owner can **reset** a forgotten password (Settings → Other households → Manage, with
  the PIN); the next sign-in then sets a new one.
- The server enforces it: only the signed-in person can log to their diary, edit or delete its entries, log
  weight, or change or delete their profile. Others in the household can still look (view only).
- Settings → You: change password (signs your other devices out), sign out. Health: no more "+ Person" (people
  join through an invite), and "Delete my profile" only for yourself. The view-only bar lost "I'm ...".
- Server: `profiles.pass_hash` (PBKDF2-SHA256), `sessions` (token hashes), `POST /api/login`, `/api/logout`,
  `/api/password`, `GET /api/me`, `POST /api/profiles/{id}/reset-password`; header `X-Person-Token`; 428 = sign in.
  5 wrong passwords per name lock it for 10 minutes. Restart MealPrepAPI; cache v53.

## 2026-12-10: households, and people's data kept apart

- **Households.** Each household has its own key, so its people, food diaries, weights, kitchen, grocery list,
  meal plan, notes, photos, usual kinds and favourites are its own. Everything that existed is the owner's
  (household 1, `API_KEY`). Settings → Other households (owner only, needs `ADMIN_PIN`): add one (gives an
  invite link with its key), make a new link (the old one stops working), move one of your people there (their
  diary and weights go along), or remove one. A household's own invite (Settings → Invite someone) joins that household.
- **Recipes are a shared library.** Everyone can read and cook every recipe; only the household that added one can
  edit, delete or change its photo. Others get **Copy to edit** ("(my version)"). A recipe another household has
  planned can't be deleted. Personal photos of a recipe are only seen by the household that took them (covers by all).
- **No more wrong-diary logging.** A device whose person was removed goes back to "Who are you?" instead of using
  the first person; removing your own person does the same. Adding a person no longer makes this device theirs.
- **Same name is no longer the same person.** Joining with a name that's taken is refused ("tap your name
  instead"), and the start-up merge of same-named profiles is gone.
- **Name chips are view only.** Tapping someone else's name on Today, Food diary or Health shows their numbers
  with a "Viewing ... (view only)" bar; Log, Snap, delete and the Health form are hidden or locked. "I'm ..." (with
  a confirm) switches the device.
- **Meal photos** from Snap a meal are their own kind (`meal`), out of the Photos gallery, and deleted with their
  diary entry or person.
- Server: every query on those tables is scoped to the key's household; another household's row ids give 404,
  and undo/restore can't reuse another household's ids. Export is per household. New: `GET /api/household`,
  `POST /api/households`, `/api/households/list`, `/api/households/{id}/key|rename|delete`,
  `POST /api/profiles/{id}/move`, `POST /api/recipes/{id}/copy`. Restart MealPrepAPI; cache v52.

## 2026-12-10: pictures and video clips in cook mode

- **Start cooking** shows each step's picture or video above the step (capped so the text and "You'll need"
  stay on a phone screen). Step clips play muted on repeat like a GIF; the next step's picture loads ahead.
  When a step has nothing and the recipe has a video, a "Watch the recipe video" button plays it in place.
- **Importing** a link now brings the page's step pictures (AllRecipes, Serious Eats, Simply Recipes and other
  Dotdash sites have them) and the recipe's video link. The pictures download on the PC after Save.
- **Editor:** each step has a Picture button: take or pick a photo or a short clip (60 MB max), or paste a
  video link. YouTube links can carry `&t=1m20s&end=95`, other links `#t=20,35`, to play just that part. A new
  "Recipe video" field sits under Source. The recipe page shows small step thumbnails.
- Server: `steps.photo_id`, `steps.video_url`, `recipes.video_url`, step clips in `/api/photos` (`kind=step`),
  `POST /api/recipes/{id}/step-photos`, unused step media cleaned up. Restart MealPrepAPI; cache v51.

## 2026-12-10: recipe editor save bar no longer looks cut off

- The sticky Delete / Cancel / Save recipe bar now has side padding, a full border and rounded corners, and
  floats 8px off the bottom on desktop, so the buttons no longer sit flush against its clipped edges. Web only; cache v55.

## 2026-12-10: step phase picker shows just the guess

- The recipe editor's step phase dropdown no longer prefixes the guess with "Auto:" (it shows e.g. "Prep").
  The first option still means "guessed from the step text", so choosing a phase is still optional. Web only; cache v50.

## 2026-12-10: livelier recipe list and recipe page, cook mode

- **Recipes list:** a Sort dropdown (favorites first, A to Z, newest, quickest, fewest calories, most protein),
  quick filters (Under 30 min, Meal prep, High protein, Under 500 kcal), a heart on every card to favorite
  without opening it, total time on the photo, kcal/protein on the card, and **Surprise me** (the cards
  light up in turn and it lands on one). An empty cookbook offers "Import a recipe".
- **Recipe page:** heart on the photo, a strip of time/kcal/protein/carbs/fat, tap an ingredient to tick it
  off while gathering (kept through the live refresh), action buttons scroll sideways on a phone.
- **Start cooking:** full-screen cook mode, one big step at a time, the ingredients that step uses,
  a one-tap timer when the step says "20 minutes" (beeps and buzzes, keeps running if closed), swipe or
  arrow keys, the screen stays on, and the last page offers Made it / Log it / Keep some.
- Importing ignores a serving size that only says "Serves 4". Web + that one server line; cache v49.
- Fixes: dragging a row now follows the finger/mouse all the way (it stopped after one place because
  moving the row dropped pointer capture); tapping away from an empty Other… box puts back the previous
  choice; an imported "1. Chop. 2. Boil." text block becomes separate steps.

## 2026-12-10: recipe editor overhaul + import from a link

- **Import a recipe from a link.** New recipe opens with "Start from a link": paste a recipe page and the
  PC reads it (the schema.org recipe data almost every recipe site and food blog has; old microdata as a
  fallback) and fills in the title, category, servings, times, nutrition, tags, ingredients, steps, notes
  and source. The page's photo becomes the cover when you save. Nothing is saved until Save. Editing a
  recipe has the same thing under "Fill in from a link or text" (asks before replacing ingredients/steps).
- **Paste the recipe text** for sites that block the download, a message or a cookbook: finds the title,
  servings, prep/cook time, Ingredients (with "For the sauce:" groups) and Instructions/Directions.
- **Phone share:** sharing a link to the installed app (Share → Meal Prep) opens the importer with it.
- **Ingredients** are one readable line each with the item's picture; tap to change it (Amount, a Unit
  dropdown with Other…, Ingredient, Kind, Prep, "or" substitute). One quick-add box reads
  "2 cups flour, sifted" (½, 1 (15 oz) can, 1-2, to taste, Tbsp/T...); pasting several lines adds them all.
  Section headings are rows of their own.
- **Drag ⠿ to reorder** ingredients, headings and steps (works with a finger; arrow keys on the handle too).
- **Steps** grow as you type, are numbered, and pasting several lines adds a step per line.
- Category, prep and cook time are dropdowns (with Other…), servings is a −/+ stepper with total time
  shown, tags are chips with suggestions, meal-prep is a switch, and the nutrition boxes are folded away
  (empty ones are estimated; the estimate shows as the placeholder).
- Server: new `server/recipe_import.py`, `POST /api/recipes/import` and `POST /api/recipes/{id}/photo-url`
  (restart MealPrepAPI). Web: new `web/recipeparse.js`; manifest `share_target`; service worker cache v48.

## 2026-12-10: "Find another online" previews instead of replacing

- In the Recipe photo sheet, "Find another online" now shows the found photo (and its caption) in
  the sheet, which stays open. **Save** makes it the cover (and drops the old automatic photo);
  **Cancel** keeps the original and throws the found one(s) away. You can press it again to look
  for another. Web only, no server change. Service worker cache v47.

## 2026-12-10: paste a picture with Ctrl+V in the photo sheets

- With the Recipe photo sheet or an item's picture sheet open, Ctrl+V with an image on the clipboard
  (a screenshot, a copied image) uploads it just like "Upload my own". A hint shows on
  mouse/keyboard devices only. Web only, no server change. Service worker cache v46.

## 2026-12-10: Size "Other…" is typed in place, no separate Amount field

- In the add/quantity sheet, picking **Other…** under Size turns that box into a text box; what you
  type is the size (How many still multiplies it). The separate Amount field is gone. Clearing the
  box goes back to the list. Web only, no server change. Service worker cache v45.

## 2026-12-10: shorter labels in the My kitchen Edit sheet

- The heading "What is it?" reads "Meal or item/recipe?" and its choices are just Item and Meal.
- "Where is it?" reads "Where is it stored?". Web only, no server change. Service worker cache v44.

## 2026-12-10: kinds of an item (apples, pasta sauce...) instead of a row per variety

- The grocery list keeps one "Apples" row; Edit item has a **Kind** picker (Gala, Honeycrisp, Fuji...,
  or Other…) for ~35 everyday items: apples, potatoes, onions, bell peppers, pasta sauce, pasta, rice,
  bread, milk, eggs, ground beef, beans, broth and more. A name that already says the kind ("Red
  onion", "Green pepper") counts as that kind.
- "My usual ..." saves the household's favourite kind; rows with no kind of their own show it (★).
- Recipes can recommend a kind per ingredient (Kind field in Edit, shown on the recipe page). Adding
  the recipe to the grocery list carries it; a recipe's Granny Smith gets its own row rather than
  changing the apples already on the list.
- Ticking an item keeps its kind in the kitchen note; Copy includes it. New `grocery.variety`,
  `ingredients.variety`, `item_pref` table, `GET/PUT /api/varieties/prefs`. The app part went out with the list-screenshot commit (cache v42).

## 2026-12-10: "kitchen" wording in grocery and kitchen

- Grocery and My kitchen said "fridge" where they meant the My kitchen tab (move to, moved to, Add to,
  Take out of, Made it hints, the grocery hint link, the Move to button). They now say "kitchen".
  The Fridge location (fridge / freezer / pantry), "thaw in the fridge" and the use-by hints are
  unchanged. Service worker cache v42.

## 2026-12-10: grocery list from a screenshot

- Grocery: the Paste button is now Add, and its "Add a list" sheet has a "From a screenshot" button.
  Pick a screenshot or photo of a list (Google Keep, a spreadsheet, a notes app); it's read on the
  device (no AI) and the items fill the box, one per line, to edit before Add. Checkboxes, ticked-off
  items, app buttons, spreadsheet headers and row numbers are left out; a spreadsheet amount column
  becomes the qty. Dark-mode screenshots work. Service worker cache v41.

## 2026-12-10: add groceries from a receipt

- My kitchen has a Receipt button: pick a photo or screenshot of a grocery receipt and the items are
  read on the phone (Tesseract.js text reading plus receipt rules, no AI, the picture never leaves the
  device). Receipt shorthand is spelled out ("BNLS SKNLS CHKN BRST" → boneless skinless chicken
  breast) and names the receipt cut short are finished ("HONEY MAPLE TUR" → honey maple turkey).
- Review sheet as for Snap, plus "Bought on" (read from the receipt) and the receipt line under each
  item. Use-by dates count from the day bought. Non-food lines are left out.
- New `POST /api/fridge/preview`; `POST /api/fridge/bulk` takes an optional `date`. Service worker
  cache v40.

## 2026-12-10: saved calorie estimates for recipes

- The ingredient estimate is now saved on the recipe (`est_kcal`, `est_protein_g`, `est_carbs_g`,
  `est_fat_g`), so the recipe list shows calories ("~" = estimated), and the plan, ideas, logging a
  recipe and photo scans use it when no calories are typed in. Typed-in values still win.
- Refreshed when a recipe's ingredients or servings are saved and when it's opened; recipes with no
  estimate yet are filled in when the server starts. Service worker cache v39.

## 2026-12-10: recipe steps split into Prep, Cook, Serve & store

- A recipe's steps are now grouped under Prep, Cook and Serve & store headings. Each step's group
  is guessed from its wording ("Dice", "Strain the beans" = Prep; "Cook", "Put into a crock pot" =
  Cook; "Serve", "Refrigerate" = Serve & store); a step with no clue stays with the one before it.
- In Edit, each step has a picker (Auto shows the guess) to put it in a group by hand. New
  `steps.phase` column. Service worker cache v38.

## 2026-12-10: equipment list on recipes

- A recipe now shows an Equipment card (above Steps) listing the gear it needs (crock pot, skillet,
  colander, oven...), found from the title, steps and prep notes. Everyday items aren't listed.
- Specialty gear (slow cooker, rice cooker, air fryer, blender, grill...) expands to other ways to
  cook it without that appliance.

## 2026-12-10: recipe nutrition from the ingredients

- A recipe with no calories/macros typed in now shows an estimate worked out from its ingredients
  (each matched to the food catalog, amount turned into grams). Typed-in numbers still win.
- The kcal/protein/carbs/fat tiles follow the servings stepper (totals for the servings chosen).
  A note says it's an estimate and lists ingredients that couldn't be counted; hover for the matches.
- Portion advice uses the estimate too. Service worker cache v36.

## 2026-12-10: Cancel button on every sheet

- Log food, Plan a meal, Paste ingredients, Paste a list and Add a person now have a Cancel button
  in their button row, like every other sheet. Made a standing UI rule in `CLAUDE.md`.

## 2026-12-10: tap a note bullet for its foods

- In Ideas & notes, each bullet opens a sheet for the foods in it: "Whey Protein: ..." is whey
  protein, "Cacao/Cacao Nibs" and "Nut Milk or Coconut Water" are both, and "Berry Blast: Berries,
  banana, spinach..." is the listed foods. Each food shows its picture (found online on the spot if
  it never had one; tap to change it), a calorie line from the catalog, what's in My kitchen (exact
  or "similar": oats / rolled oats, with use-by), whether it's already on the grocery list, and Add
  to grocery (size chooser when the catalog knows the food).
- Bullets show a small picture of their first food once one exists.
- Real-note fixes: "(e.g., strawberries, blueberries)" adds those foods, and descriptions like
  "Source of omega-3s, fiber" are no longer read as a food list. The calorie line and add sizes only
  use a catalog food that really is the item (not "Collards" for collagen or "Oat bran" for oats).
- New `POST /api/items/lookup` (names -> picture, kitchen rows, open grocery rows; queues pictures).
  Service worker cache v35.

## 2026-12-10: package sizes audit

- Checked every food's typical package against its USDA food group and fixed the matcher so a rule
  only fires on what the food is, not on ingredients or details later in the name. About 690 foods
  changed, for example: mashed potatoes "prepared with whole milk" no longer show milk gallons,
  ham "with natural juices" no longer shows juice bottles, oyster mushrooms and oyster-blade beef
  no longer show seafood, Ocean Spray drinks are no longer cooking spray, puffed-rice cereals are
  cereal boxes, specialty oils are bottles, drink powders are canisters, instant mashed potatoes,
  rice/pasta mixes, frozen entrées and gravies have their own sizes.
- About 200 foods that only had a wrong size (frostings, fish oil, industrial fats, pies) now have
  none, or USDA's own container measure. The catalog was re-imported.

## 2026-12-10: homemade meals in My kitchen

- Kitchen items can be a **Meal** (something cooked, like chili frozen in containers) or an **Item**
  (bought); a tag on the right of each row says which. New `fridge.meal` column (old "Leftovers" rows
  become meals). Meals keep like cooked food (4 days fridge, 3 months frozen) whatever the name, and
  planning/"Made it" never treat them as recipe ingredients.
- Add one from the kitchen search (matching recipes are listed first, plus "Add ... as a homemade
  meal"), or with "Keep some" on a recipe. The sheet asks how many containers; the row's check button
  then eats one at a time (with Undo). The edit sheet can switch Item/Meal. Scan leftovers are meals.
  Service worker cache v34.

## 2026-12-10: "How many" field styling

- The "How many" stepper in the add-food sheet now uses the same label font and layout as the other
  fields: the `.f` field styles apply to any element, not only `<label>`, and a stepper inside a field
  fills the column at input height. Service worker cache v33.

## 2026-12-10: package size fixes

- Spaghetti squash was listed with pasta box sizes and other winter squashes (acorn, butternut,
  hubbard) as "~½ lb each"; they're now "sold each (~2-3 lb)". Soups that no soup rule caught
  (chunky chicken noodle, beef barley) get can sizes instead of pasta boxes or meat packs;
  restaurant soups get none. The catalog was re-imported (`python -m importer.import_usda`).

## 2026-12-10: description when adding a food

- The "Add to my kitchen" / "Add to the grocery list" sheet has a Description field
  (e.g. "Prego three cheese"), saved as the item's note. Kitchen rows now show the note under the name.
  The edit sheets call the same field "Description" too. Service worker cache v32.
- Adding an item already on the grocery list keeps the new description if the existing row had none
  (it used to be dropped when the quantities merged).

## 2026-12-10: plan shows calories; tap a meal to open that day's diary

- Plan cards show kcal per serving ("Dinner · 520 kcal") instead of the serving count, or
  "no kcal set" when the recipe has no calories. Tapping a meal opens the food diary for that day.
- The diary day is now in the route (`#/diary/2026-12-10`); plain `#/diary` always opens today.
  Fixes a bug: the last day viewed was kept in localStorage forever, so the diary could open on an
  old day and "Log food" saved to that day.
- The diary lists that day's planned meals the person hasn't logged yet, each with a "Log it" button.
- "Nothing logged on this day" for past days, and the 30-day chart's end labels no longer clip.
  Service worker cache v30.

## 2026-12-10: photo grid shows recipe names

- Photos grid labels each photo with its linked recipe title, falling back to the caption.

## 2026-12-10: open a photo's recipe

- The photo sheet (Photos > tap a photo) has View recipe and Edit recipe buttons when the photo is
  linked to a recipe. They follow the Recipe dropdown, so a recipe you just picked opens too.
  Service worker cache v29.

## 2026-12-10: food suggestions when adding items

- Grocery, My kitchen and the recipe editor's ingredient names show a dropdown of matching foods
  from the catalog as you type (arrow keys + Enter, or tap). In Grocery and My kitchen, picking one
  opens a small sheet: the name (made plain, "Pasta sauce" rather than "Sauce, pasta,
  spaghetti/marinara, ready-to-serve"), the size (typical packages and USDA measures, each, or
  your own amount), how many, and where it goes. Typing and pressing Enter still adds the text as is.
- Food search forgives typos: "spagettit sauce" finds pasta sauce. Service worker cache v28.

## 2026-12-10: food catalog from USDA (~6,900 foods)

- `importer/import_usda.py` fills the food catalog from USDA FoodData Central SR Legacy (public
  domain): 6,862 generic grocery foods with calories, protein, carbs, fat, fiber, sugars,
  saturated fat, cholesterol, sodium and potassium, plus every household measure USDA lists
  (1 cup = 244 g, 1 container (6 oz), 1 large egg). Re-running updates in place; the sheet's foods
  are untouched. The download stays in `data/usda/`.
- Typical package sizes (`server/packages.py`): "15.5 oz can · 29 oz can", "1 gal · ½ gal",
  "1 dozen · 18 count" on ~6,000 of them.
- `GET /api/foods` matches every word anywhere ("black beans" → "Beans, black, ... canned") and
  ranks plain matches first; `limit=0` returns all (the sheet importer's duplicate check, which
  the old 100-row cap broke).
- Diary → Food list: tap a food to pick the measure and how many; shows package sizes and the
  full nutrition table, and logs the scaled numbers. Food searches aren't kept in the offline
  cache (one copy per search would fill localStorage). Service worker cache v27.

## 2026-12-10: recommended weight-loss pace

- Health: the Pace dropdown picks a safe pace from the other fields, updating as they change, and
  marks it "(recommended)" with a line saying why. Losing: about 0.75 % of body weight a week, a
  cut of about a quarter of maintenance, never below the 1200/1500 kcal floor, at most 1 lb/wk for
  the last 10 lb. Gaining: 0.5 lb/wk. Picking a pace by hand stops it following; a saved pace
  faster than recommended is moved down (applies on Save). Shell cache v26.

## 2026-12-10: birthday is optional for daily targets

- Daily targets now need only height and weight. Without a birthday the formula assumes age 30
  (each year moves the estimate by about 5 kcal) and the card says so. Birthday field is labelled
  "(optional)".
- The card names whichever of height and weight is still missing. Save refuses a half-typed
  birthday instead of silently saving it blank. Shell cache v25.

## 2026-12-10: Fridge tab renamed "My kitchen"

- The Fridge tab is now called **My kitchen** in the sidebar, page title, "Use soon" button and the
  Snap label. The storage location "Fridge" on items is unchanged. Shell cache v24.

## 2026-12-10: new dark mode

- Dark mode is now a deep slate-green night instead of mocha brown with pink. Accent is warm amber
  orange, with sage and honey glows; category colours retuned to suit. The phone's status bar
  matches it (a second `theme-color` for dark). Shell cache v23.

## 2026-12-10: warmer, shaped look on every page

- New palette: cream and honey page with soft sage/honey glows, coral accent (less pink than
  before), sage for "done/healthy", honey for warnings.
- Cards, sidebar and tab bar are frosted panels with rounded corners and soft depth; recipe cards
  lift on hover. Primary buttons, the active nav item, step numbers and the FAB use a coral
  gradient; chips, segments and steppers are pills. Calorie ring and bars run sage to honey.
- Dark mode gets the same shapes on its mocha colours. All CSS (a layer at the end of `app.css`
  plus new theme variables); no layout or JS changes. Shell cache v22.

## 2026-12-10: Fridge rows fit on a phone again

- With the food picture added, the "Expired / Use by" badge squeezed the item name into a narrow
  column. The badge now sits under the name. Shell cache v21.

## 2026-12-10: pictures of single foods (rice, apples, milk)

- Grocery and Fridge rows show a small picture of the food, and so do recipe ingredients that have
  one. The server matches the name ("White rice" -> Rice, "Canned sweet corn" -> Sweetcorn) to
  TheMealDB's ingredient pictures and fetches them in the background for grocery and fridge items
  (not Household) and for a recipe's ingredients when it's opened.
- Tap a picture (or the letter where there is none) to find another online (it steps through
  related ones, e.g. Jasmine, Basmati, Brown rice), upload your own, or remove it. One picture per
  food, shared by every row with that name.
- New `photos.item_key` column and `item_tried` table. Item pictures stay out of the Photos
  gallery. `POST /api/items/photo`; `POST /api/photos` takes `item`. Shell cache v20.
  Server change: restart MealPrepAPI.

## 2026-12-10: serving size on recipes

- New `recipes.serving_size` column (text, added on startup). The recipe editor has a
  **Serving size** field next to Servings (e.g. "1 cup", "1 bowl"). The recipe page shows
  "One serving is ... Makes N." and logging a recipe shows "1 serving = ..." under Servings eaten.
  Shell cache v19. Server change: restart MealPrepAPI.

## 2026-12-10: Save / Cancel / Close always in reach

- The Photos card at the bottom of a recipe is gone: tap the big photo instead. A recipe with no
  photo shows an "Add a photo" box there.
- In the Recipe photo sheet, Save (for the caption) sits next to Cancel at the bottom.
- In every pop-up sheet, the row with Save / Cancel / Close is pinned to the bottom and the rest
  scrolls above it. The recipe editor's Save / Cancel row stays in view above the tab bar.
- The Fridge item sheet has a Cancel button next to Save. Shell cache v18.

## 2026-12-10: tap a recipe's photo to change it

- Tapping the big photo at the top of a recipe opens a **Recipe photo** sheet. From there you can edit
  the caption, pick another of the recipe's photos as the cover, find another one online, upload your
  own (which becomes the cover), or remove it. The source link in the corner still opens the source.
- If the cover photo was deleted, the recipe now falls back to its first photo instead of showing an
  empty frame. Shell cache v17.

## 2026-12-10: no Select button on the Fridge; app updates show up sooner

- The Fridge's **Select** button is gone: press and hold an item to start selecting. **Done** still
  appears at the top while selecting.
- The service worker now fetches app files with `cache: 'no-cache'`, so a new deploy isn't hidden
  behind the browser's 10-minute GitHub Pages copy. Shell cache v16.

## 2026-12-10: press and hold to select fridge items

- On the Fridge tab, press and hold an item (or right-click it) to start select mode with that item
  ticked, then tap more and use the bottom bar (Bought date, Move to, etc.). The **Select** button
  at the top still works. Long-pressing a row no longer pops up the text-selection menu. Shell cache v15.

## 2026-12-10: restarting MealPrepAPI replaces the old server

- `scripts/windows/run_api.ps1` stops any running `uvicorn server.app:app` on the same port before
  starting. Ending the scheduled task only killed the wrapper, so the old server kept the port and
  the new one couldn't start. Now "Restart" is just Start (or End, then Run) on the task.

## 2026-12-10: bulk edit on the Fridge tab

- Fridge → **Select**: tap items (or "Select all" per section), then from the bar at the bottom
  change the bought date (optionally the frozen or use-by date), move them to fridge/freezer/pantry,
  "Buy again" (add to the grocery list, they stay), "Used up" (optionally + buy again) or "Tossed".
  Each action shows Undo. Shell cache v14.
- Server: `POST /api/fridge/batch` (`set`, `move`, `grocery`, `delete`, `restore`), one transaction.
  `fridge_update`/`fridge_move` logic moved into `_fridge_edit`/`_fridge_move` so single and bulk
  edits behave the same.

## 2026-12-10: "Used up" and "Buy again" are separate buttons

- The fridge item sheet's **Used up, buy again** button is now two: **Used up** removes the item
  (with an "Add to grocery list" option in the toast, like the row's check button) and **Buy again**
  puts it on the grocery list but leaves it in the fridge, for when you're running low. Buy again
  has Undo. The `/rebuy` endpoint is no longer used by the app. Shell cache v13.

## 2026-12-10: icons no longer huge in lists

- Icons outside buttons/tab bar (More page rows, chevrons in the Log food recipe/food pickers) had
  no size and stretched to fill the row. Every `icon()` now has class `ic`, 20px by default;
  existing per-context sizes still win. Shell cache v12.

## 2026-12-10: scan reviews can't be closed by accident

- The photo scan sheets (and the "Looking..." spinner) only close with their own buttons: Cancel,
  Log it, Add to fridge, Back. Tapping outside, Escape, and the phone's Back gesture no longer close
  them (Back shows "Tap Cancel to close this first"); closing or reloading the tab asks first.
  `sheet()` takes `sticky: true`. Other sheets behave as before. Shell cache v11.

## 2026-12-10: switching meal/groceries keeps your edits

- In a scan review, **It's groceries** / **It's a meal** now hides the first sheet instead of closing
  it. The new sheet has a **Back** button that returns to the first one exactly as you left it
  (edited name, calories, etc.). Saving or cancelling the second sheet discards the hidden one; if
  the re-ask fails or finds nothing, the first sheet comes back. `sheet()` takes an `onClose`.

## 2026-12-10: Claude workspace ID

- Optional `ANTHROPIC_WORKSPACE_ID` in `.env`, sent as the `anthropic-workspace-id` header. Needed
  when the API key isn't scoped to a workspace (scans failed with "must include the
  anthropic-workspace-id header"). A key created inside a workspace doesn't need it.

## 2026-12-10: photo scanning is off unless the owner turns it on

- Snap / Snap a meal now only appear on devices the owner approved, so other people can't spend the
  owner's Claude credit. Approve with the new `ADMIN_PIN` from the PC's `.env`: Settings → Photo
  scanning → **Turn on for this device**, or tick **Let them use photo scanning** on an invite link.
- **Manage devices** lists approved devices with photo counts and last use; **Turn off** revokes one.
- Each device gets its own token (`X-Scan-Token`, hashed in the new `scan_devices` table), so the
  shared API key or switching profiles isn't enough. Server change: add `ADMIN_PIN`, restart `MealPrepAPI`.
  Shell cache v9.

## 2026-12-10: snap a photo to fill the fridge or log a meal

- **Fridge → Snap** opens the camera. Photograph groceries (cans, boxes, produce, a fridge shelf)
  and a review sheet lists what it found with amounts and Fridge/Freezer/Pantry picked by the
  shelf-life rules. Untick or fix anything, then **Add to fridge** (one Undo for the batch).
- **Snap a meal** (Today, Diary) photographs a plate: it names the dish, matches it to one of your
  recipes when it can (servings = portion size) or estimates calories and macros, and logs it to
  the diary **with the photo** (thumbnail in the diary; tap to enlarge). Tick **Save leftovers to
  the fridge** to also add "Leftovers: ..." (4-day use-by).
- Wrong guess? "It's a meal" / "It's groceries" re-asks with the same photo.
- New: `server/vision.py`, `POST /api/scan`, `POST /api/fridge/bulk`, `diary.photo_id`.
  Needs `ANTHROPIC_API_KEY` in the PC's `.env` and `pip install -r server\requirements.txt`
  (adds `anthropic`); see setup.md 2b. Server change: restart `MealPrepAPI`. Shell cache v8.

## 2026-12-10: edit the bought date

- **Fridge → tap an item** now has a **Bought** date (and **Frozen** for freezer items). Changing it
  re-works the use-by date from the new day, unless the use-by was set by hand. The time of day
  is kept. `PUT /api/fridge/{id}` accepts `purchased_at` / `frozen_at` (date or ISO datetime) and
  returns 404 for a missing item. Server change: restart `MealPrepAPI`. Shell cache v7.

## 2026-12-10: paste a grocery list

- **Grocery → Paste** adds many items at once: one per line, amount after the last comma
  ("Chicken breasts, 2 lb"). Bullets are stripped; one Undo removes the whole batch.
- Pasting several lines into the "Add an item" box does the same, instead of the phone joining
  them into one long item (a one-line input turns newlines into spaces). Shell cache bumped to v6.
- Aisle guesses now know asparagus (Produce), cheddar and hummus (Dairy), sweet/canned corn and
  pretzels (Pantry). Server change: restart `MealPrepAPI` after pulling.

## 2026-12-09: unit suggestions

- **Unit field has a drop-down.** In the recipe editor, tapping Unit lists common measurements
  (cup, tbsp, tsp, oz, lb, g, can, clove, pinch...) plus any units the recipe already uses; typing
  filters the list. Anything can still be typed in. It's a native `<datalist>` (`UNITS` in `app.js`).

## 2026-12-09: meals use the fridge

- **Planning a meal checks the fridge.** What's there is set aside for that meal (new `plan_use`
  table, shown on the Fridge tab as "for Parm (Sat, 2 tbsp)"); only what's missing or short goes on
  the grocery list. A second meal can't count the same stock. Removing the meal frees it.
- **Made it** (Plan, Today, recipe page) takes what the meal used out of the fridge: quantities are
  subtracted when units agree, otherwise the item goes. Pantry staples with no amount stay.
  Undo puts everything back. `plan.made_at` stops it running twice.
- The recipe page's "Add to grocery list" skips what the fridge has. "Add this week to grocery list"
  now only shops meals not yet shopped for (`plan.shopped`), so it can't double-add.
- New endpoints: `POST /api/recipes/{id}/shop`, `/api/recipes/{id}/made`, `/api/plan/{id}/made`,
  `/api/plan/shop`, `/api/made/undo`. `POST /api/plan` shops unless `shop: false`.

## 2026-12-09: recipes page fits phones

- **Recipes looked like desktop mode on phones.** The category chip row doesn't wrap, and `main` (a
  grid item) kept its default `min-width: auto`, so the row stretched the page wider than the screen
  and the phone zoomed out. `main` now has `min-width: 0`, so the chips scroll sideways instead.

## 2026-12-09: fridge, food photos, warm theme

- **Duplicate person fixed.** The join screen offered "I'm new here" even when the person already
  had a profile, so a second one with the same name got made. Now: `POST /api/profiles` returns the
  existing profile for a name that already exists (`existing: true`), the join screen asks
  "Is this you?" first, and on startup profiles with the same name are merged into the oldest
  (diary and weights move over). Removing a person no longer drops the device back to the join
  screen (which looked like everyone was deleted). Person chips only show with 2+ people.
- **Fridge tab.** Ticking a grocery item means "got it": it leaves the list and goes to the fridge
  with the date and time and a use-by date guessed from the food (`server/shelf_life.py`, e.g. raw
  chicken 2 days, milk 7, frozen months). Freeze / Thaw recalculates it. The date only needs typing
  to override (then marked "set by hand"). Warnings at 2 days (14 for the freezer); Today shows a
  "Use soon" card. Household items (paper towels, soap...) just leave the list. "Used up" offers
  to put it back on the grocery list. Ticks have Undo.
- **Grocery:** × on every row removes it (with Undo), and adding a recipe or a week to the list
  has an Undo that takes the items back off (merged quantities are restored).
- **Nav badges:** open grocery count and fridge items to use soon, from `/api/version`
  (`grocery_open`, `fridge_alerts`), refreshed on every poll and after each change.
- **Food photos:** recipes without a photo get one found online (`server/images.py`: TheMealDB,
  then Wikimedia Commons; the file name has to mention the food). Runs in the background at one
  recipe every ~20 s, saved as a 'professional' photo with the credit (shown on the recipe photo).
  Recipe → Photos → **Find one / Try another**; Settings → **Find photos now**. `AUTO_PHOTOS=0`
  turns the startup run off.
- **Category highlight:** each category has a colour ring and a label on cards, plan items and
  filter chips (breakfast honey, lunch sage, dinner terracotta, snack peach, juice lime, drinks
  blue, cocktails plum, desserts rose, baking caramel). New categories: Drinks, Cocktails.
- **Warm theme:** oatmeal/cream with a clay-rose accent; dark mode is mocha. Settings → Look picks
  light, dark or the device setting.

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

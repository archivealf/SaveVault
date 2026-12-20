# Save Garage 1.53.0: a calmer, task-first page

1.52.0 made each step quieter (one main action, folded options, More help, one warning at a time). The Edit step was
still a wall: 13 round section buttons, a save row, two folds and three cards before anything could be changed. Players
kept asking where things live ("where can I change the relationship?", "where is Show details?", "where do I open a
VIctory save?"), which save to edit and load (Autosave or manual, Continue or Load Game), and what Experimental means.
1.53.0 keeps every feature and every data flow, and changes how they are found.

## Principles

1. **Start from the task, not the file format.** The Edit step opens on "What do you want to change?" with task cards
   (Money, Clothes and outfits, Guns and ammo, Cars and garages, 100% and trophies, Lucia and Jason, Fix a problem),
   each with one line on what it covers and a live status (bank balance, completion, edits waiting).
2. **Always say which save is open.** A save header names the save (Autosave or Manual save N), its mission and when
   the game saved it, and turns into a slim sticky bar while scrolling. On the Autosave it says plainly why a manual
   save is safer.
3. **Simple first, the rest one click away.** Sections keep their content; the section switcher becomes a compact,
   scrollable row of chips under the save bar, and the hub is always one click back ("All tasks").
4. **Experimental looks the same everywhere.** One yellow-diamond chip that reads "Experimental" in front of the
   existing test status, the same switch row for every experimental switch, and one Help answer that says what it
   means.
5. **Plain language.** One sentence for what a thing does, one for the risk; technical detail under Show details.
6. **Nothing hidden.** Find a feature (the search pill in the masthead, or the / key) reaches every section, sub-tab,
   tool, step option and Help answer, and jumps straight to it with the place highlighted.
7. **Guidance at the moment it matters.** After sending: a numbered "What to do next" that names the exact save to
   pick from Load Game. On Download and Connect: "Open a save on this computer" is a visible button (VIctory, Xbox and
   Whiplash saves included). On Pair: the two lines people miss (pick "Save Garage Pairing"; "can't transfer" on the
   PS5 is normal there) and Windows Internet Connection Sharing as a last resort.

## Information architecture

```
Masthead: wordmark · status · [Find a feature /] · Help · Support · Language
Steps:    Connect › Sign in › Pair › Download › Edit › Send back          (unchanged)

Edit
 ├─ Save header  [Manual save 7] The End of the Road · saved 24 Nov 11:47 · account   [sticky slim bar on scroll]
 │               Autosave: one plain warning + "edit a manual save" advice
 ├─ Choose a save (the row of saves, as before)
 ├─ Home: "What do you want to change?"
 │    Money · Clothes and outfits · Guns and ammo · Cars and garages · 100% and trophies · Lucia and Jason
 │    Fix a problem (repairs gathered in one list, each jumping to its tool)
 │    More tools: Consumables · Stats · Teleport · Trophies · All stats · Save data
 │    At a glance: Lucia, Jason and BuckMe cards (the old Overview)
 └─ A section: [← All tasks]  chip row of every section  →  the section as before
Send back: … Done → "What to do next" (1 start GTA VI, 2 open Load Game, 3 pick THIS save, 4 check the edits)
```

The Overview tab id stays `overview` (it is the home), every `data-act="tab"` target, sub-tab, id and keep-key stays,
so saved drafts, tests and the Xbox flow keep working.

## Key screens

- **Edit home**: save header, save row, a 2-3 column grid of task cards (one icon, title, one line, status), a
  "More tools" chip row, then the at-a-glance cards. Phone: one column, cards 64px tall, status under the title.
- **Section**: sticky slim save bar with "All tasks", the chip row scrolls sideways on phones, then the section.
- **Fix a problem**: a list of the problems players report, in their words ("The hair or tattoo shop is stuck"),
  each with one line and a button that opens the right tool.
- **Find a feature**: a modal dialog with a search box and a results list (combobox + listbox, arrow keys, Enter),
  each result showing where it lives ("Edit › Wardrobe and gear › Tools & hair"). Empty query lists the common tasks.

## Components

One card (surface-1, line-2 edge, radius-lg, elev-1, hover lift), one toggle (the existing tube switch), buttons in
three levels (primary sunset fill, secondary outlined, quiet text), the type scale and spacing from tokens.css,
focus ring `--sg-focus` 2px with offset on every control, 44px touch targets on phones.

## Out of scope

Engine behaviour, data flows and wording of game names; the gun, weight and watch fixes (engine/guns.py, levels.py,
gangops) and the PR branches (garage, plates, standouts, cloud re-pack) land separately.

## Inside the Garage tab (branch rd3-garage)

Presentation only; every id, data-act, keep-key and engine call stays. New CSS is the `ga3-` block at the end of
styles.css; new texts come from dev_scratch/i18n/delta_153_garage.py.

- Each sub-tab opens with one sentence and numbered steps (`GA3_LEAD`); Your garages marks the step the player is on.
- Your garages: 1 Pick a garage (cards with the first car's picture, how full it is, changes waiting; All garages and
  Not in a garage are cards too, still `data-act="ga-gfilter"`), 2 Pick a car or a free spot. A car is a card of one
  size with one main button, Change this car (the old Customize, `data-act="ga-customize"`), which opens its panel:
  upgrades, plate, light bar, owner, other parts, then More for this car (Mod shop, Remove tracker, Replace, Remove).
  Free spots are small tiles after the cars. Waiting changes show as before and after (`ga3Diff`).
- Mod shop: parts grouped by where they sit on the car (`GE_GROUPS`), what the car has now and what it will have by
  name, the hashes only under Show details.
- Refusals say what is wrong and how to fix it (`ga3Problem`; `gaBlockNote` writes the same markup inline because the
  tests run it under Node). TODO(pb-problem-card): render both through the shared pb- problem card after the merge.

# Collectible cards: what picking one up writes (GitHub #121, 1.52.0)

Report: sauronshotdogs on #121. After Save Garage's "mark collectible cards found", the 100% line and the Collections
menu were full, but the cards were still on the map, no card items were in the inventory, and Don't Touch My Deck
stayed at 0 of 3. Two PS5 saves were uploaded, made just before and just after picking up one card in the same session
(title PPSA01547). Both were decrypted on the test PS5's helper and read only; nothing from them is in the repo.

## Which save is which

SARC0001 is the "after" save: the card's entry and both card counters are one higher (below), and its pickup time is
52 seconds before that save's time. SARC0000 is the "before" save, about 14 minutes earlier.

## What the pickup wrote (everything that changed and belongs to the card)

1. **The table entry** (InfiniteCollectibles, section e4fcc5fa). Card key `dacfae14` went from
   (bulk edit time, 5, 1, 0) to (pickup time, 5, 2, 0): timestampsSec set to the real pickup time, stateFlags kept at 5,
   foundCounts 1 to 2, turnedInCounts kept at 0. The game took the card although the table already called it found.
2. **The stats** (section 0635cbd9). `numcollected.collectiblecards` 481 to 482 and `numcollected.collectibles`
   614 to 615. Nothing else card related: `totalprogressmade.soldsportscards` stayed 100,
   `lifetimemoneyearned.soldsportscards` and the sets-turned-in row `numcollected.<3207163f>` (0) did not move, and no
   row that could be a set or trophy counter changed.
3. **The card item** (inventory section d3f59a5e). Jason picked it up, so Jason's inventory (1) got one new main-list
   row: item `aed8c9f4`, SlotIds `slotid_pocket` (dfb35a06), parent Jason's own character row, quantity 1,
   EquippedFlags false. It was appended at the end of the main list, with its Items entry `(row << 4) | 1` appended at
   the end of Items, and a GUID with the console's high 32 bits. This is the same shape consumables.py writes for a new
   pocket row. Lucia's inventory got nothing.
4. **AwardIds** of Jason's inventory (767f4a33) got one new id, `eea10820`, with value 1, inserted in the middle of the
   list. On the owner's earlier card pickups AwardIds gained 2 to 8 ids per interval for many reasons, so this one can't
   be tied to the card, and its meaning is unknown.
5. **The catalog** (unlock lists 6df5d2cf / 7f587594) did not change: `aed8c9f4` was already state 18, as every card
   item is from early on.

Everything else that changed is the session itself (position, clock, distances, vehicles, police, world persistence,
a removed weapon kit, a tutorial id the owner's saves have had since before their first card).

## What is not in the save

- **No map pickup record.** The only new world-persistence entry (ClearData) is where the "before" save was made, not
  where the card was picked up. No section holds a pickup list for cards. So the map most likely follows the table
  entry together with something the game derives (probably the card item: a card the player holds is not on the
  map). The bulk edit wrote the entry without the item, the card stayed on the map, and picking it up raised
  foundCounts to 2, the way the game records a second pickup of an infinite collectible.
- **No set or trophy counter.** One card in a set the table already called complete moved nothing. The trophy text is
  "Collect and complete three full card sets"; with no counter in the save, set completion is evaluated by the game at
  pickup (or turn-in) from the cards held, and the trophy is reported to the PS5 at that moment. An edit that only
  writes save data can't trigger it.
- **Turning in.** This save has 44 cards at stateFlags 7 with turnedInCounts 1 (the player's sold or turned-in cards)
  and $33,620 in `lifetimemoneyearned.soldsportscards`, with the sets row still 0. So state 7 / turnedIn 1 is what
  selling a card writes, and 44 cards sold this way left the sets row at 0.

## Why "give the card items" is not built

Writing what the game writes needs, for each card key, the item id the game gives for it. The save has no link
between the two: the table key isn't derived from the item id (the old brute force found nothing), no section holds
both, and GUIDs can't be used to pair held cards with pickup times (the new row's low GUID bits are below the console's
highest, so they don't count up with time). Pinned pairs, from game-written pickups only:

| Table key | Item id | Label | Source |
|---|---|---|---|
| e33a6d7a | dc2dcd96 | General Surgeon - Pink | owner's saves, A3 to A4 |
| 31934269, 351ae1d5 | 6eab07b0, 78830409 | Leroy Rook - Silver, Anthony Herndon - Silver (which is which not split) | owner's saves, A5 to A5as |
| dacfae14 | aed8c9f4 | label not known | this report |

That is 3 to 4 of 480. The item ids of the other cards, and which 13 or so cards make up each of the 18 sets, are not
in any save here. An option that gives items for 4 cards would not help with the trophy and would mislead, so none is
offered. The existing cards option is unchanged (checklist line only, card_items: 'skip').

## What would settle it

- The full key to item table, from the game's files (the collectible placement data that names the card item for each
  pickup), not from saves.
- Which items form each set (the 18 set descriptions are in the game text; the members are not).
- Then a PS5 test: give one complete set's items with the entries in the game's shape, and see whether the map clears
  and whether the set counts on load, on the next pickup, or only when turned in. If the trophy only fires on the
  pickup that completes a set, the useful edit is "every card of three sets but one", leaving the player one pickup per
  set.

Until then the advice for #121 stands: to earn Don't Touch My Deck, collect (or re-collect) the cards in the game. A
card the edit marked found can still be picked up and it goes into the pocket as a real card item.

## 1.55.0: all 480 mapped, card items given

The 1.55.0 research (dev_scratch/findings/world-progress.md, section 1) cracked the key from the game's prop container:
the 13 card layouts of `container_excon_and_collectibles.zmt` pair a CollectibleId with a card prop, and from those pairs

    table key = joaat('collectiblecards' + team + player + colour)

(`collectiblecardsswingerskingsilver` = dacfae14, `collectiblecardsedunisurgeonpink` = e33a6d7a). The item database's
480 card items carry the same props, so every key has its item and label. All four game-written pairs above agree,
and the split pair is resolved: 351ae1d5 > 6eab07b0 Leroy Rook (Silver), 31934269 > 78830409 Anthony Herndon (Silver).
`engine/carddata.py` (written by `tools/gen_carddata.py` from the private research table) ships key, item, team,
player and label only.

Holding a card means having its item. In SARC0001 (game-written) 40 of its 41 cards at stateFlags 5 have their item in
a pocket (the one without is Ichiro Yamada (Silver), 2703387e); a card at (7, 2, 1) holds one, sold cards (7, 1, 1)
none. Other game-written saves: 5 of 5, 3 of 3, 12 of 12. The bulk-edited saves have 479 or 480 found and 3 to 5 items.

What collectibles2 does now (CARD ITEMS, CARD SETS):

- `card_items: 'give'` with `card_character`: every card at stateFlags 5 whose item no inventory holds gets one pocket
  row (items.add_pocket_rows, the shape point 3 above shows). Sold and held cards are skipped. The same alone is the
  repair `repair: ['card_items']`, offered when cards are found without their items.
- `cards: 'sets_but_one'` (experimental 'cardsets'): every card of every team found and given, except all cards of one
  player per team, left for a real pickup.

PS5 tests that would settle it:

1. A save from the bulk-edited state (479 found, 4 items) with the repair applied: are the cards gone from the map, and
   does the Collections page still read the same? Does the game keep 475 new pocket rows after a load and a save?
2. The sets pick on a played save: pick up one left-out card of a team. Does Don't Touch My Deck move (1 of 3)? If it
   doesn't, sell that set at a pawn shop and check again. Also note whether it moved on load already.

## 1.56.0: the set counter, and putting a card back on the map

sauronshotdogs on 1.55.0: with every card already marked found (an older bulk edit), and the cards given, each pickup
still made the game say a set was complete, and Don't Touch My Deck stayed at 0 of 3.

What 111 distinct saves on the development machine show (read only):

- `numcollected.3207163f` is `joaat('sportcardsetscompleted')`. It is 3 in VIC and 0 in every other save. VIC is the
  one save with sets completed in play: BY Wrestling, Delights and Hooker have every player (every colour) found with
  the player's own timestamps, from before the sweep that marked the other 425 cards.
- `numcollected.allsets` = `collectiblesetscompleted` (Kenton) + `sportcardsetscompleted` in every save not edited on
  that row (VIC 6 + 3 = 9, SARC0001 8 + 0).
- `saves/SARC0000` (swept, then played) has The Educated Woman (Blue) picked up again at (pickup time, 5, 2, 0) and
  `collectiblecards` 480 to 481, but `sportcardsetscompleted` 0. The game counts a set only when the pickup completes
  a set that was incomplete before it.
- No per-set record: the 18 `CollectibleCards<Team>Set` names are in no section, no Discovery category follows the
  cards, and the card keys appear only in the collectibles table.
- Game-written saves: a card never picked up is (0, 0, 0, 0) and never held; held cards are one qty-1 pocket row each
  (262 rows); a sold card is (7, 1, 1) without its item (120), and one sold card picked up again is (7, 2, 1) with it.

So the experimental repair "Put one card per set back on the map" (collectibles2 CARDS BACK, `repair: ['cards_back']`)
takes one player per chosen set whose cards a bulk edit marked (none of their own), puts those entries back to
(0, 0, 0, 0), takes their items out of the pocket and lowers `collectiblecards` and `collectibles` to match. Sets
completed in play are never reopened, so the set counter never needs lowering. On the 26 swept saves here 18 sets are
ready (15 in VIC), and applying it twice changes nothing.

PS5 test that would settle it: on a swept save, put three sets back, load it, check the cards are on the map, pick
each one up, and watch Don't Touch My Deck (and the card sets line of the 100% checklist, which the edit leaves as it
is but the game may write again from its own count).


## 1.61.0: the names the game shows for three sets (GitHub #403)

PchTraffic on Xbox (1.60.0), card sets pick: picking up the cards left completed JOH, Eduni and N1N and gave the
trophy, so the keys left are the right ones. But the game's Collections menu showed them as other players: JOH kelly
keys (Kelly Purple/Pink/Red) as Zaria "RI RI" Luckett, Eduni effects (Side Effect Blue/Pink/Orange) as Right Wing,
N1N serena (Serena Silver/Gold/Bronze) as Meghan.

What the game files and saves say (read only):

- The item database is consistent for all six players: key name, item id (joaat('collectible_card_' + team + '_' +
  player + '_' + colour)), name label, card front text ("MEGHAN ... NINE1NINE", "ZARIA LUCKETT") and prop all name the
  same player. No placement data that pairs a pickup with its key, beyond the 13 container layouts, is in the files here.
- SARC0001 (game-written): key n1nmeghanbronze was picked up at 1796422283 and the Meghan - Bronze item was added in
  the same place of the pickup order (pocket rows follow the 41 pickup timestamps one for one). So the meghan key does
  give Meghan's item, which speaks against a plain Serena/Meghan swap.

So only what the player saw is applied: carddata.SHOWN names the nine cards "<player> (n of 3)" (the colour each key
shows in game is not known; Kelly and Side Effect are colour cards, Zaria and Right Wing metal ones), and the lists of
cards left (card_sets_left_open, setsButOne, CARDS BACK) use it. Keys, items, item labels and hash names are
unchanged, and the partners (luckett, rightwing, meghan keys) keep their names. Still open: what the game shows for
those partner keys, and which colour each of the nine shows.

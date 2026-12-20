# Wyman's Classic Car Collection and the WAiNK scan sweep (1.52.0)

Report: aliamin2006 on Discord, Save Garage 1.50.0, PS5. The Completion tab's WAiNK pick was used on a save where the
'67 Transgressor had been scanned, paid for and collected, and the other four cars were not. Afterwards:

- the mission still asks for the '70 Riata's parts;
- the wrecks are gone from Key Lento, Southwind and Shoeless Keys, and WAiNK gives no scan prompt;
- nothing waits at the scrapyard, Wyman never calls, and there's no 1,500 BuckMe request and no W marker;
- this has lasted through several in-game days and story missions.

## What the sweep writes

The Completion WAiNK and underwater lines both pick collectibles2 `scantargets`. That marks every one of the 146 keys
of the numbered family (prefix state 73eb3813, `%03d` 001..146) in UniqueCollectibles as (save time, 5) and sets both
lines to 100. It never writes the five `wyman<car>vehicle` keys; neither does 'everything' or extras.

The wrecks vanished and the scan prompt went with them, so the Wyman shells are scan targets this sweep marked, which
puts them in the 146 family. The chain only moves on the game's own scan event (Wyman's text, then the stage). So the
flags say scanned while the chain still waits.

## What the saves here show (6 Dec 2026, 83 distinct decrypted saves under saves/, research_scratch/, backups/,
dev_scratch/ and /home/helm/sandbox)

- `wyman{kitcar,mamba,riata,transgressor,deviant}vehicle` (5e4079bb, cc5a1921, d2ab4b7d, 252dbd4a, 64cc6f26) are the
  five entries of the Collections page's Wyman group: the game text `PROG_COLLECT_EXP_WYMAN_STAT1..5` holds the car
  names, and `PROG_COLLECT_EXP_WYMAN_DESC` reads "Help Wyman source parts to rebuild classic cars".
- In every game-written save all five are (0, 0). They are found only in bulk-edited 100% saves: VIC, the mega save
  and the owner's marked playthrough, where all five share one timestamp, or (1, 5) from an editor.
- `unlock_flow_story000_wyman_cars` (the unlock lists) is 2 in the late saves and 0 in the early ones. It shows the
  chain was offered, not how far it got.
- No save here has a Wyman car in a garage. The model hashes in section dbf71c51 are catalogue rows, not owned cars.
- The 146 family is never split: only #046 is pinned (an underwater discovery). Groups found minutes apart (47..51,
  99..103, 119..128) look like a dive or one session. Nothing ties any number to a Wyman shell. 33 underwater + 108
  WAiNK = 141 leaves 5, but the game text names at least 2 Transgressors, 3 Riatas, 2 to 3 Mamba GTs and 2 Kit Cars,
  so the shells may be counted inside the WAiNK 108, or the counts differ.
- Not located: the chain's stage, the BuckMe payment request (1,500), the scrapyard delivery and the W blip. No
  section of any save here holds a value that tracks them, because no save is from inside the chain.
- The script data (out/script_code) is empty and the PSO script files hold no Wyman or shell hash, so the game files
  don't settle it either.

## The reporter's saves (6 Dec 2026)

aliamin2006 sent three decrypted manual saves from one playthrough. They are kept outside the repo as private,
untrusted data, and only derived findings are written here. None of the three is from after the sweep, and none is
from inside the chain.

| Save | Saved (UTC) | Subtitle | Story |
| ---- | ----------- | -------- | ----- |
| 1    | 20 Nov 2026 | Swamped | 18.8% |
| 2    | 20 Nov 2026 | Girls' Trip | 30.7% |
| 3    | 22 Nov 2026 | Welcome to Vice City | 39.6% |

- **Scan family:** 6 of 146 found in all three. They are #046 to #051, each with its own game timestamp, from one
  dive (#046 a day earlier). A sweep would have marked all 146 with one shared save time. The WAiNK line is 0% and the
  underwater line is 18.18% (6 of 33).
- **Wyman:**
  - `unlock_flow_story000_wyman_cars` is 0 in all three;
  - the five Wyman entries are (0, 0);
  - no Wyman car is in a garage.

  So Wyman's Classic Car Collection hadn't been offered yet.
- **Only save 3 has Wyman as a contact:** the group-chat text in ScriptTextMessage (d7cf1098), plus entries in
  ScriptCellphoneSim, ScriptSocialMedia and PersChars. ScriptBankLedger has a $50 row with Wyman as the other party
  (f0e40798 = 0x01d27a98, amount a662d8be, type 6d0bd92f 0xC0000002). His BuckMe request for a car would likely be a
  row of this ledger, and his texts would be in ScriptTextMessage: diff these first in the saves listed below.
- Nothing here locates the shells, the stage or the request. The repair stays out. Still needed:
  - the save he plays now (after the sweep);
  - and, from any Ultimate Edition player, the saves listed below.

## The reporter's stuck save (1.53.0, 6 Dec 2026)

aliamin2006 then sent his current saves: encrypted PS5 images, decrypted on the owner's local helper with the
codec keys. Like the earlier ones, they are kept outside the repo, and only derived findings are written here. Three
of the story saves are the same pre-chain saves as before (Swamped, Girls' Trip, Welcome to Vice City). The fourth
and the profile are new:

- **Profile (sdimg_SAVEDATAPlayer):** not a story save, so not read.
- **SARC0004, "Bricked Up", saved 6 Dec 2026, story 64.3%:** this is the stuck save.

### What the sweep marked in SARC0004

The sweep is in it, as one edit. A single timestamp, the save time of an edit about 2.5 days earlier, is on 386 unique
and 460 infinite entries:

| Category | Swept | Game-written |
| -------- | ----- | ------------ |
| 146 family | 134 | 12 (#046 to #051 from the old dive, #099 to #103, #106) |
| Unnamed 112 | 100 | 12 |
| Flamingos | 125 | |
| Watches | 27 | |
| Infinite table | 460 | |

So it wasn't the WAiNK pick alone. The flamingos and playlists pick, or Pick everything with experiments, was in it
too. The checklist reads 100% on waink, underwater, both flamingo/playlist rows, Kenton and card sets.

### The chain state in SARC0004

- **Unlock entry:** `unlock_flow_story000_wyman_cars` is 2.
- **The Transgressor:** `wymantransgressorvehicle` is **(1, 5)**, and the other four Wyman entries are (0, 0). Save
  Garage never writes these keys, so (1, 5) is how the game marks a collected car. This confirms the second condition
  of the gate.
- **Wyman's text thread (ScriptTextMessage, d78473bf, entries {9525e813: text hash, 943db143: flags}), in order:**
  1. "Project cars..."
  2. "Any luck on that Transgressor?"
  3. "YES!! ... I'll send Sparky out to grab it."
  4. "Hell yeah ... Should only need one more."
  5. "Last one!" (three Transgressor shells)
  6. "Any luck on those '70 Riata shells?" / "Still looking."
  7. Six texts with unresolved hashes.
  8. "Looks like we can finally get started on this Kit Car."
  9. "Got one here. Someone's been taking care of it."
  10. "That's a wrap on the '70 Riata."
  11. "Abandoned gas station in Shoeless Keys." / "Come get it."

  He says he never found those Riata wrecks. So after the sweep the script took the swept keys for found shells:
  - it sent the location texts;
  - it moved the Riata on to being built ("I'll let you know when we're done with it");
  - it started the Kit Car.

  It then never finished the build, never sent the BuckMe request and never showed the W marker: the reported state.
  The ledger has no Wyman row in this save.
- **Where the Transgressor shells are:** three unnamed keys, 459290fb, 53c7ad65 and b02ce62e. These are game-written,
  within half an hour of each other, in the same order in both saves below. They are found in exactly the two
  game-written saves whose thread shows Transgressor shells found: his, and saves/SARC0001 (two Transgressor and two
  Mamba GT shells by its texts). They are found in none of the 30 game-written saves with the chain offered but no
  shell found. #106 is not one of them: it is found in a save with no Wyman texts. So the shells are most likely
  among the 112 unnamed keys, not in the 146 family. The 146 family stays gated as well, since nothing shows it is
  free of mission scans. The Riata, Mamba GT and Kit Car shell keys are not pinned.

### What 1.53.0 changes

- **Unnamed keys gated too.** scan_gate now also holds back the unnamed keys:
  - the category is `unidentified`, with the aliases `playlists` and `flamingoplaylists`;
  - naming any of them raises `mission_scans`;
  - 'everything' leaves them out and logs `unidentified_left_out`;
  - the two flamingo/playlist lines on the Completion tab say why;
  - the flamingos alone are still offered.
- **The Transgressor shells are reported.** read() lists them (`WYMAN_SHELLS`, never written).

### Still no repair

- **The chain stage moved on the swept keys:** the Riata is "wrapped" and the Kit Car is started. Where the script
  keeps that is not located, so clearing the keys back to (0, 0) would not give a state any game-written save holds.
  It could leave the chain further off than now.
- **The other cars' shell keys are not pinned:** the Riata's, Mamba GT's and Kit Car's.
- **What would settle it:** a game-written save just before and just after one Riata shell is found in normal play,
  from any Ultimate Edition player. That would show both the key and whether a stage record moves with the text.

## GitHub #166: the Mamba GT steps (1.54.0 research, 7 Dec 2026)

Report (sauronshotdogs): with a collectibles pick from 1.47 to 1.52 on the save, Wyman texted that all the Mamba GTs
were found after the player had scanned only one. The other Mamba wrecks then vanished, and the map still shows the
Mamba step with 0 collected although the player sent Wyman all 4 locations. No older save. No save from this player
is on this machine.

Survey: 619 decrypted files on this machine (saves/, backups/, research_scratch/, dev_scratch/, the app's console
sessions, /home/helm/sandbox, /tmp), 168 distinct. Wyman's texts were read from ScriptTextMessage (d78473bf, the
{9525e813 text hash, 943db143 flags} slots) against all 1,114 English text tables of the game
(out/text/.../american_final.rpf), so the whole thread reads, not only the keyword lines.

### The game counts the swept keys, at the next real scan

The owner's own playthrough (PS5 C0151B94DE35, app sessions 20261125-074227 to 20261202-142816) holds the whole
sequence, all for one save slot:

| Save | Written by | Chain | Unnamed keys found |
| ---- | ---------- | ----- | ------------------ |
| A: SARC0006, 24 Nov 11:47 | the game | Transgressor asked for, no shell found ("Any luck on that Transgressor?" / "Nothing yet.") | 0 of 112 |
| B: the same SARC0006 after a Save Garage 'everything' edit | Save Garage | unchanged | 112 of 112, one timestamp (1795520823, the edit's save time), stateFlags 5; 709 of 722 unique and 881 infinite entries marked |
| C: memory.dat, 1 Dec 21:44, B loaded and played | the game | new: "Found a classic Riata here. Interested?" (the player's scan text), then Wyman: "Shit you really came up on these '70 Riatas. I'll start on it when I'm done with the '67 Transgressor." and "Think you found enough Kit Car shells! I'll get to that when I finish what I'm working on!" | 112 of 112, every entry still B's (B to C changes only meteorite bb37d528 in either table) |

So one real Riata scan made the script count the Riata shells and the Kit Car shells from the table, find them all
marked, and declare both cars complete. These are the texts it sends after the last shell, with no "Heyy, a '70 Riata!"
(the first-shell text) before them. The Transgressor, the car it was really on, got no text. #166 is the same thing
for the Mamba GT: "Looks like we're good on '64 Mamba GTs. Lemme finish this '67 Transgressor then I'll hop on that."
(82fa7177) is the text after the last Mamba shell.

It also explains the vanishing wrecks. In C the player could still scan a Riata wreck although every unnamed key was
already marked, so a marked key alone doesn't hide a wreck. The wrecks went once the script had declared the car
complete. That fits both reports: aliamin2006's Riata wrecks and #166's Mamba wrecks went after the first scan
that followed the sweep.

### Where the chain keeps its stage: still not located

- B to C changes 37 sections. Each changed scalar of the small ones (ScriptContentPersistent c5c89169, e528fe31,
  f3b0a9d2, 22a87829, f3401149, 46f14889, 5399d3f4, 765fb4e3, 82d20a80, 39f9d084, 1ed95b5e, 5299e475, 557e6aef,
  dee848ca, ec2a7ce9) is a time, a position or a counter of something else.
- ScriptFlow (d9851844) gains 69 flags in its sorted hash list e528edb8 and changes 140 entries of its variable list
  aabfe8db ({e30a73b2 hash, fd24cf9c count, 7c27f103 bits}). None of these hashes has a name in the hash database or
  in the 'wyman/<car>/shell/scan' names tried, and a normal play session changes as many. One of them may be the
  stage, but nothing ties any of them to Wyman.
- No stat row is named for a Wyman car, a shell or the chain (car and shell names in 12 patterns, joaat-checked
  against every base and qualifier).
- The script (story000 script_story000_master.rpf/wymanscrapyardvehicles) is encrypted, and its data isn't in any
  dump here.

So the texts the script has sent ("good on Mambas", "came up on these Riatas") are remembered somewhere this research
hasn't found. Putting the shell keys back to (0, 0) would undo the count, but not that memory.

### The Mamba GT shell keys: not pinned

Only one game-written save is inside the Mamba step: saves/SARC0001 (story 100%, 4 Dec 2026, its thread: the
Transgressor texts up to "Should only need one more", then "Found an old Mamba shell if you want that?", "Heyyy - a '64 Mamba GT! ... Gellhorn", "Some
garage in Capri.", "Mmmm! Look at that thing. Good job. You tried Rialto Island?", so two Mamba shells found). The
unnamed keys found after its three Transgressor shells, and found in no other game-written save outside the bulk
100% ones, are 4: d2637ee8 (1 Dec 21:32), 4e590c48 (22:54), 50c8c888 (23:02) and 19b975a3 (2 Dec 23:10). Two of these
are probably the Mamba shells, but which two, and the keys of the other Mamba wrecks, aren't known. (adbf8b5b,
f6181328, 03b2ce68, 0e91e426, 9d1f8143 and 6b7782d1 are also found there after the Transgressor, but also in
game-written saves with no Mamba text, so they aren't Mamba shells.) A name search over 'wyman/<car>/shell/scan'
patterns found no shell key (one hit, scansirius_car015vehicle = 0e91e426, is a chance collision: about 2 are
expected over that search).

### Why no repair in 1.54.0

The repair asked for would un-mark the current car's shells. That's not supported:

1. The Mamba keys aren't known, so it would have to un-mark every key the sweep marked (it can find those by the
   sweep's shared timestamp).
2. The script has already sent "good on Mambas" and moved on. Nothing shows that un-marking the keys makes it ask for
   Mambas again: no save here was un-marked and then played.
3. If it doesn't, the wrecks may come back while the script no longer counts them. Every unnamed collectible the
   player hadn't really found would also go back to unfound, and the flamingo and playlist lines would have to follow.

### What would settle it

- **Quickest, the owner's own PS5:** save C above with the 112 swept unnamed keys put back to (0, 0) (a scratch copy is
  made by /home/helm/sandbox/wyman154-scratch/make_unsweep_test.py; not committed, not uploaded). Load it, then
  look for a Riata wreck at Key Lento, Southwind or Shoeless Keys and scan one. If Wyman answers "Heyy, a '70 Riata!"
  (the first-shell text), the chain counts again from the table, and the repair can be built. If he says nothing or
  repeats "came up on these Riatas", the stage is kept elsewhere, and un-marking alone won't help.
- **From any Ultimate Edition player, no edits in between:**
  - a save just before and one just after scanning one Mamba GT wreck. This pins its key and shows what else the scan
    writes.
  - a save just before and one just after the last Mamba shell (the "good on '64 Mamba GTs" text). This shows where
    the stage is kept.
- **From the #166 reporter:** the save as it is now (the PS5 save folder), to see which keys the pick marked and
  which car the script is on.

## What 1.52.0 does

- **Sweep held back.** collectibles2 `scan_gate()` opens the 146 family only when:
  - the story line is 100%;
  - all five Wyman entries are found (5 or 7).

  Otherwise naming scantargets, waink or underwater raises `mission_scans`, and 'everything' leaves the family out
  with a `scantargets_left_out` log entry. read() reports `scanGate` and `blocked` on the three categories. The
  Completion tab shows the reason on both lines, skips them in "Pick everything", and has a note under the summary.
- **Effect on played saves.** No game-written save has a Wyman car marked, so for played saves the gate stays shut
  until a save shows how the game marks a collected car. Only the bulk-edited 100% saves open it.
- **No repair yet.** Which family numbers to clear, and whether clearing them alone respawns the wrecks and restarts
  the chain, is unknown.

## Saves needed to build the repair

All must be game-written (no Save Garage edit in between), from the same playthrough and with Ultimate Edition. Note
the in-game step at each save:

1. **Just before and just after scanning one Riata wreck** (the scan prompt, before texting Wyman). This shows which
   family number or other key the scan sets and its stateFlags.
2. **After the last Riata wreck is scanned**, then **after Wyman's "Hit me on BuckMe for labor" text** (payment
   request open, W marker shown). This shows the stage and the BuckMe request record.
3. **After paying the 1,500**, then **after collecting the Riata at the scrapyard**. This shows the delivery, the car
   in the garage, and whether `wymanriatavehicle` goes to 5 (the gate depends on this).
4. **A save with the Transgressor collected and nothing of the Riata scanned.** This is the state the repair must
   restore.
5. **Optional: the reporter's save as it is now**, plus a copy before any further play. This shows what the sweep left,
   and lets a repair be tested on it.

From 1 and 4 the repair can clear exactly the shell keys of cars past the chain's stage, back to the (0, 0) a
game-written save at that stage holds. It would verify after writing, as invrepair and lookrepair do, and refuse when
the layout differs. From 3 the gate can be checked against a car really collected in play.

Undoing a sweep outright is possible to detect: the sweep wrote every untouched member with one shared timestamp, the
save time of that edit. But putting those entries back to (0, 0) is only safe once 1 and 4 show that the chain
resumes when the shells are unscanned and doesn't need its stage written as well.

## 1.55.0: the 15 shell keys, and an experimental undo

### The keys, from the game files

The research for 1.55.0 (dev_scratch/findings/world-progress.md, section 2) found the shells in the game data:
`story000.rpf/levels/americas/gameshapes/americasstory000.rpf/americasstory000/collectibles/excon.zmt`, a GameShape
container with 23 nodes whose discoverable presets name the layer `excon_projectcars`. Its per-node selectors switch a
config on by a CollectibleId condition, and those ids are 15 UniqueCollectibles keys:

    19bdda73 572e80f9 0860b7b9 6c6cab75 e821aa64 459290fb f6181328 d2637ee8
    a0159a4d 50c8c888 33c441b0 cefaf090 53c7ad65 b02ce62e abd9fea9

- All 15 are unnamed Unique keys (they were among the 112 "unidentified"). None is in the 146 scan family.
- The three Transgressor keys (459290fb, 53c7ad65, b02ce62e) are among them.
- Mamba GT, for saves/SARC0001: of the four candidates above, d2637ee8 and 50c8c888 are in the container and
  4e590c48 and 19b975a3 are not. So the two Mamba shells of its thread are d2637ee8 and 50c8c888.
- f6181328 is a shell key too (found after the Mambas in SARC0001, and in saves/SARC0005 (1)); its car isn't known.
- 19bdda73 also gates a Vehicle layout in the prop container (`AND(NOT(COLL), TAG 0baec8c3)`), probably the wreck.
- Which key is which car is still not settled: the node positions are decoded, but the selector-to-node link goes
  through shared hashmap clusters.

### What 1.55.0 changes

- `collectibles2.WYMAN_SHELLS_ALL` holds the 15. They are named now, so 'unidentified' is 97 keys, and neither it,
  'everything', 'playlists' nor 'flamingoplaylists' ever writes a shell. The old gate (story at 100% and the five cars
  collected) still holds the 97 back.
- read() reports each shell (`other.wymanShells`: entry, found, swept) and `repairs.wymanShells.swept`.
- **Undo (experimental, `repair: ['wyman_shells']`, opt-in 'wymanshells').** Each shell found with a timestamp that
  SWEEP_MIN (20) or more entries share goes back to (0, 0). No game-written save here has more than 3 entries on one
  real time, and every game-written shell has its own time, so shells scanned in play stay. No counter moves (the
  sweep raised none). On saves/SARC0009 (swept by another tool, every entry at 1) all 15 go back; on the owner's
  game-written saves none.
- The page shows it under Experiments, "Card sets and Wyman's shells", and says plainly that it isn't tested and that
  Wyman may not count the shells again.

### Still to test (PS5)

The owner's save C above (swept, then played into "came up on these Riatas") with the undo applied: load it, scan a
Riata wreck at Key Lento, Southwind or Shoeless Keys, and see whether Wyman answers with the first-shell text ("Heyy, a
'70 Riata!"). If he does, the chain counts again from the table and the undo works; if not, the stage is kept
elsewhere and the undo alone doesn't help. Also check whether the Mamba and Riata wrecks come back on the map.

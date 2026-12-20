# Save Garage 1.53.0: problem cards (every error, one look)

## API (for the other sections: use this for any error or refusal you show)

Everything lives in `ui/app.js`, in the block "problem cards (1.53.0)" right after `SIGNIN_ERR`. CSS: the
`pb-` block at the end of `ui/styles.css`. Texts: `dev_scratch/i18n/delta_153_errors.py` (outer repo).

```js
problemOf(err, ctx)          // -> {code, key, tone, title, why, steps, fix, fix2, help, raw}
problemCard(err, opts)       // -> HTML string of the card
problemShow(box, err, opts)  // draws the card into box, then brings it into view and focuses it (once)
problemNear(el, err, opts)   // draws the card right after el's row/field (replacing one shown there before)
problemToast(err, opts)      // the card in the toast corner, until closed (for a switch or a request with no place)
pbReveal(scope, key)         // a card drawn by your own innerHTML: into view and focused once per key
window.SGProblem             // {of, card, show, near, clear, reveal} for scripts outside app.js (xbox-download.js)
```

- `err` is what the engine sent: `{code, detail, part, field, until, slot, log}` (a job's `error` plus its `log`), or a
  bare code string, or a ready problem `{pb: true, code, tone, title, why, steps, fix, help, raw}` for a card with
  words of its own (the firewall cards do this).
- `ctx`: `{kind}` the job kind or step (`pair`, `download`, `upload`, `patch`, `connect`, `signin`, `xbox`...), used
  for the "do it again" button; `{os: 'win'}` adds the firewall button to a failed pairing; `{firmware: '14.40'}` adds
  the 14.40 send-back step; `{errText: code => text}` the words for a code when the page's `ERR` has none (the Xbox
  flow's own map, the sign-in's `SIGNIN_ERR`, `platErr`).
- `opts`: `ctx`, `compact` (smaller, for the bottom bar and the toast), `level` (heading level of the title, 2 by
  default; 3 inside a panel), `close` (a Close button), `title`, `whyHtml`, `steps`, `fixHtml` (your own in place of
  the code's), `noFix`, `noHelp`, `raw` (the Show details text).
- A step is a string or `[step, smaller line under it]`. A fix is `{act, label, data}` (any `data-act` the page
  handles), `{go: {...}, label}` (anywhere Find a feature goes: `{view}`, `{tab, wd, ga, find}`, `{help: [group, id]}`;
  the card renders `data-act="pb-go"`), `{xbox: step, label}` (the Xbox flow's steps), or `{retry: true}` (the action
  that failed, from `ctx.kind`).
- New codes: add an entry to `PB` (or let a `PB_FAMILY` pattern catch it) and keep `ERR[code]` as the specific Why.
  Every new English text needs a translation in all 12 languages (`tests/test_problem_cards.py` checks them).

Examples for the sections being redesigned now:

```js
// Wardrobe: an inventory that can't be read (was `<div class="callout danger">${esc(ERR['save_' + c.problem])}</div>`)
head + problemCard('save_' + (c?.problem || 'items_layout'), {level: 3})
// Garage: a refusal with your own button
problemCard('save_vehicle_limit', {level: 3, fixHtml: '<button class="btn small primary" data-act="ga-sub" data-sub="mine">Your garages</button>'})
// Completion: the preview that would fail, with your own words
problemCard({pb: true, code: 'preview_fails', tone: 'warn', title: 'Saving these edits together would fail',
  why: ERR['save_' + code], steps: ['Undo the edits in the parts listed.', 'Or reload the save.']}, {level: 3})
```

Cards drawn by `renderMain`/`wdRender` into `#main` come into view by themselves (a `MutationObserver` runs
`pbRevealAll`): the first new card on screen scrolls into view if it is off screen and takes focus, once per problem;
a redraw of the same problem doesn't move the page.

## What a card is

```
┌ [red octagon | amber diamond]  Title: what went wrong, in plain words        (h2/h3, role=alert with Why)
│ Why this happened     one or two short sentences
│ How to fix it         1  step
│                       2  step  (a smaller line with where it is)
│                       3  step
│ [Fix button]  (?) More help  [Close]
│ [v Show details]  → the code, the engine's detail and log, [Copy details] (version and system added)
```

- Red (`pb-bad`): something failed. Amber (`pb-warn`): Save Garage stopped to keep the save safe, or something has to
  be done first. The sign is the same red octagon and yellow diamond as the rest of the page.
- Announced: the title and Why sit in a `role="alert"` region; the card is a labelled `section` with `tabindex=-1`,
  focused when it appears (not while the player types in a text box), with a short focus ring.
- Placed where the player looks: in the step's job box under the button that started it; in the bottom bar next to
  Save edits for a refused save (and the Outfit editor's check, which before showed nowhere on the Edit step); in the
  picker for a file that can't be opened; in the toast corner (until closed) for a switch that couldn't be changed.
- No hex, codes or "client" in a title. The PS5's own codes (CE-112025-1) only where the PS5 shows them.

## Inventory: where errors reached the player (before) and now

| Place | Before | Now |
|---|---|---|
| Job box on Connect, Sign in, Pair, Download, Send back, Undo, encrypted save, recovery | one red line + Help link + Show details | card (`jobProblem`) |
| `S.localError` (a request refused: Find my PS5, Start pairing, Download...) | same line, every job box | card, focused once |
| Bottom bar, a save refused (`patch` job) | red pill text + raw detail line | compact card, fix opens the place (Outfit editor, Weapons & gear, Garage) |
| Outfit editor's check before saving (`oeGate`) | `S.localError`, but no job box on the Edit step showed it | compact card in the bar |
| Sign in: code expired, refused, GarlicSaves down | red callout | card with "Get a new code" / "Sign in again" |
| Pair: firewall blocks, rules failed, Public network, other firewall | callouts | cards (blocked and failed red, Public and other firewall amber) |
| Open a save on this computer: file, key file, export, encrypted save, earlier downloads | red callouts | cards (level 3) |
| A part of the save that couldn't load (`failed()`) | callout + Try again | card + Try again |
| Toasts for errors (switches, Copy to other saves, Quit, Save data, Stunts, update restart) | 4 s toast | card in the toast corner until closed; any `toast(msg, 'error')` stays until closed and is `role=alert` |
| Xbox flow (ui/xbox-download.js) | red status line + Show details | card via `window.SGProblem`, fixes go to the Xbox steps |
| Section refusals inside Wardrobe, Garage, Completion | callouts | unchanged here (those sections are being redesigned in parallel; they adopt the API above) |
| Send back hints while waiting (no files, IPv6, stall), Help answers | callouts with numbered steps | unchanged: guidance while a job still waits, not an error |
| Update dialog (`UPD_WHY`) | its own line | unchanged |

## Codes and messages mapped (engine → card)

From the details (the PS5's own answer; `pbCode`):

| Detail | Card |
|---|---|
| `A0 failed: 0x8002000d` (dt_download.py, PS5 refused to list its saves; seen on 14.40) | ps5_list_denied: "Your PS5 didn’t let Save Garage see your saves" |
| `result 0x11` / "Request User is not exist" (dt_backend.py) | ps5_user_unknown: "Your PS5 doesn’t know this pairing’s user" |
| `hardware mismatch (0x17)` | ps5_hw_mismatch: "Your PS5 turned down this computer" |
| `download_failed` + `no files` | download_no_files: "The PS5 sent no save files" |
| `Selected console identity changed` (dt_backend.py: the PS5's console ID or system software differs from the chosen, paired one; 1.55.0) | console_changed: "Your PS5 looks different since pairing", fix Go to Connect |
| `backup service: ... (HTTP 401` (relayworker.BackupClockError from either relay, the key relay too: the request's time was outside the relay's 90 s window; 1.55.0. Once one happens in a job, the job ends with backup_clock whatever failed after it: engine/app.py clock_first) | backup_clock: "Check your computer’s date and time", plus how far off the clock is when the relay's Date header said |
| `backup service: ... (HTTP 403` (relayworker.BackupRefused: not a current or previous official release's token; 1.55.0) | backup_refused: "The backup service didn’t take this copy" |
| `PermissionError` (Linux ports) | permission: "This computer blocked the PS5 connection", with the sysctl command |
| `upload_failed` / `upload_incomplete` on system software 14.40 or later (GitHub #126) | extra step: a second try right away, a cable |
| `pair_failed` on Windows | second button: Allow Save Garage through Windows Firewall |

Codes with their own card (`PB`): console_not_found, no_console, port_in_use, adapter_query_failed, request_failed,
busy, garlic_unreachable, garlic_unavailable, key_timeout, key_rate_limited / garlic_rate_limited (minutes from
`until`), key_disabled / garlic_key_disabled, not_signed_in, signin_* (expired, refused, unavailable, bad_answer,
bad_link, not_saved, internal, unreachable, rate_limited), not_paired, pair_failed, console_rejected, power_timeout,
console_timeout, no_gta_save, no_story_slot, no_pending_download, download_failed, decrypt_bad / decrypt_bad_backup /
decrypt_failed (the "damaged copy"), incomplete_backup, bad_request, no_session, no_change, tool_failed,
save_autosave_too_big, save_bad_request, save_unowned_garment, save_no_base_kit, save_gun_not_owned,
save_weapons_lost, save_garment_worn, upload_failed, upload_incomplete, upload_unconfirmed, nothing_to_upload,
resign_failed, cloud_not_fixable, invalid_recovery_file, recovery_import_failed, recovery_interrupted, bad_slot,
selection_changed, no_slot, delete_failed, enc_decrypt_* , enc_cow_failed, enc_cow_layout, xbox_cloud_denied (403),
xbox_cloud_changed, xbox_signed_out, xbox_broker_*, xbox_account_changed, xbox_network, xbox_service_busy,
xbox_cloud_not_found, xbox_app_missing, xbox_gaming_services, xbox_cloud_failed, not_installable, internal.

Families (`PB_FAMILY`, the code's own `ERR` text is the Why): a part of the save laid out unexpectedly (`*_layout`,
`enc_bad_*`...: "Save Garage left this part of the save alone"), Experimental needed, the Outfit editor's refusals,
Garage refusals, plates, values, inventory, any other `save_*`, damaged files, files that can't be opened, too big,
gone, the key file, and any other `enc_` / `xbox_` / `platform_` code. Anything else: "Something went wrong" with
Try again, restart, and Copy details for Discord or GitHub.

## Open points

- 0x8002000d: the fix steps (sign in as the save's user, forget and pair again, try once without the backup service)
  follow the support thread with IbrahimKrnfl06; the cause isn't known yet.
- The 14.40 send-back step says a second try often works and a cable is faster (nichtlegacy's retry, chenyubo's
  10 to 25 KB/s); it is advice, not a fix.

# New Wardrobe (3D editor): the contract between lanes

Contract version 1 (branch wardrobe-base-157, off save-garage main 1a6d9283; amended by lane H on wdx-h-157, see the
changelog in section 15). Design spec:
dev_scratch/research/wardrobe3d/01-ux-spec.md in the outer repo (section 3 is the UX, section 4 the lanes). This file
says how the pieces fit. If code and this file disagree, this file wins until it is amended (see "Changing the
contract"). The machine-readable block at the end is what tests/test_wardrobe3d_contract.py checks.

## 0. Rules for every lane (repeat them in every brief)

1. Clean room. Never name, credit or link any reference website or product (dress-up sites or others) anywhere: code,
   comments, UI text, commit messages, file names, release notes, tests. Never copy their assets, images, models,
   renders, text, tag lists, preset names or data. Every model, picture and name comes from our own export
   (savegarage.dev/assets3d) and our own engine data. Mood, backdrop, tag and camera names are the ones in this file.
2. Commits are plain: no AI attribution of any kind (no "Co-Authored-By" lines naming an AI, no "Generated with"
   lines) in commits, PR text or notes. No push and no version bump unless the owner asks.
3. No em dashes in user-facing text (UI strings, translations, notes). Use a comma, a colon or two sentences.
4. Stay in your files (section 2). Only lane H edits ui/app.js, ui/styles.css, ui/index.html and ui/wardrobe/index.js,
   bus.js, shell.css and this file. A change you need elsewhere is a request to that file's lane.
5. CSP (engine/models3d.page_csp, sent by engine/app.py with every page): script-src 'self' (plus the import map by its
   hash), no eval, no `new Function`, no WebAssembly, `worker-src 'none'` (no Web Workers, no service workers),
   connect-src 'self', blob:, discord.com and the 3D assets origin only, img-src 'self' data: blob: and the assets
   origin. Decode meshes with the bundled plain-JS meshopt decoder (ui/vendor/meshoptimizer), textures as WebP via
   `<img>`/blob URLs, and slice long work across frames instead of using a worker. Widening the CSP is a separate,
   owner-approved change, never part of a lane.
6. Modules never import each other. Each gets the others through `ctx` (section 4). A module file has no top-level
   side effects and touches no DOM, `window` or storage at import time, so Node can import it (the contract test does).
   No static `import` at all: `three` is reached at run time through `ctx.viewer.three()` or
   `await ctx.host.viewerModule()`, or a dynamic `import('three')` inside a function.
7. Every module brings its own tests (tests/test_wardrobe3d_<lane-or-module>.py, Node for the JS, as the existing
   tests/test_garage3d_*.py do). Run `node --check` on your files and the full suite before you hand in.

## 1. How it loads (the preview switch)

- ui/app.js shows "Try the new Wardrobe (preview)" at the top of Wardrobe and gear > Outfit editor
  (`nw3Switch`, input `data-wdx-preview`). It is stored per browser in localStorage `sg-wdx-preview` ('1' on), and is
  **off by default**. While it is off nothing under ui/wardrobe/ is loaded and the Outfit editor is unchanged.
- While it is on, the Outfit editor's place holds `<div class="wdx-host" data-wdx-host>` instead of `oeMain`. After
  every drawing of the page, `nw3Mount` moves one persistent root element (`div.wdx-root`) into that placeholder (the
  page redraws its main area often; the editor is never rebuilt by a redraw). The first time, it does
  `import('./wardrobe/index.js?v=<page version>')` and calls `mount(root, nw3Host())`. On later drawings it calls the
  handle's `update()`. When the placeholder is gone (another tab, the switch off) it calls `unmount()` and drops the
  root. A failed import shows "The new Wardrobe couldn't load..." with the switch still there.
- The old 3D outfit view (W3) is not drawn while the preview is on, so there is one WebGL view at a time.
- The page's declutter passes (More help clamping, warning folding) skip `.wdx-root`.
- A shared look's link, `#wdx=SG2-L-...` or `#wdx=SG2-J-...` (`SG1-` before 1.57.0; share.js LINK_PREFIX), opens Wardrobe > Outfit editor
  with the preview on for that visit (not stored), on the code's character (app.js openHash, at load and on
  hashchange); share.js then reads `location.hash` and wears the look. Without an open save the page asks for one first,
  as the Wardrobe always does.
- Switching "Try the new Wardrobe (preview)" on scrolls the editor's card to the top of the window once it has mounted
  (app.js nw3Reveal), so the stage fills the window under the page's head.
- Switch-over (later, lane H): the switch goes, the Outfit editor and Saved outfits render the new editor, and the
  w3d*/w3e* rendering code is removed from app.js. The oe* engine paths (oeLoad, oeSet, oeAutoCheck, oeGate) stay. The
  plan, step by step, is section 16.

## 2. Module map (who owns what)

| Lane | Module (ui/wardrobe/) | Also owns | Region it draws |
|---|---|---|---|
| A. 3D avatar viewer, HD streaming | viewer.js | ui/viewer3d.js (the Viewer class only, not Showroom or Thumbs), new ui/wardrobe/avatar-stream.js, viewer.css | stage (the canvas, camera bar, HD indicator) |
| B. Lighting, backdrops, Photo mode | lighting.js | new ui/wardrobe/photo.js, lighting.css | stage overlay controls; Photo panel in overlay |
| C. Catalogue data, manifest split | data.js | new tools/split_wardrobe_manifest.py (or the web3d export step), engine/models3d.py (pointing to the split files), tools/thumbs3d (sprite sheets) | none |
| D. Browse panel | browse.js | browse.css | browse |
| E. Outfit builder model | builder.js, store.js | builder.css | wearing (the Wearing strip) |
| F. Looks library | looks.js | looks.css | looks |
| G. Share and export | share.js | ui/outfitshare.js (extend only, keep its API and format), share.css | overlay (the Share sheet) |
| H. Shell, layout, i18n, a11y, integration | index.js, bus.js | shell.css, new ui/wardrobe/shell.js if needed, this file, ui/app.js, ui/styles.css, ui/index.html (icon sprite), the i18n deltas' merge | bar, footer, live |
| I. QA and performance (optional) | none (reads only) | new tests/ui/wardrobe3d/*, new tools/w3bench.mjs | none |

A lane may add private files under ui/wardrobe/ prefixed with its module name (`viewer-*.js`, `browse-*.css`...) or
named in its row above. Private files are imported only by their own module, with dynamic `import()` and the
version query (`new URL(import.meta.url).search`).

## 3. The host bridge (ui/app.js `nw3Host`, the only way into the page)

`host` is passed to `index.mount(root, host)` and is `ctx.host` everywhere. Functions are read fresh on each call.

| Member | What it is |
|---|---|
| `contract` | 1 |
| `version` | the page version string ('' when unknown) |
| `demo` | true in the savegarage.dev web demo (no engine: Write to save is disabled with a reason) |
| `file()` | the open save's file name, '' without one |
| `who()` | 'lucia' or 'jason' (the Wardrobe's character when the editor opened) |
| `api(path, body?)` | the page's engine call: GET without body, POST JSON with one; resolves the JSON, rejects an Error with `.code` (and `.detail`) |
| `T(s)` | a text in the page's language (window.SGI18N.tr), English when there is none |
| `esc(s)` | HTML escape |
| `lang()` | the page language code ('en', 'ar', ...) |
| `experimental()` | the Wardrobe's Experimental options switch |
| `platform()` | the platform this save is for: `'xbox'` (opened as an Xbox save, or the Xbox cloud console chosen on Windows), else its source (`'ps5'` by default). The Write sheet warns, only on Xbox, that the Xbox game may drop an outfit holding an experimental / non-wardrobe piece on load, while a PS5 keeps it (xboxwarn-164) |
| `models3d()` | the page's 3D state: `{assets: {base}, manifest, sameSite?, failed?, error?}` or null; `manifest` is app.js m3dManifest's parsed object (chars, items[who][id], looks, thumbs, backdrops, hd) |
| `loadModels3d()` | loads it when missing (`GET /api/models3d`, then the assets' manifest.json); the page redraws when done, which reaches the editor as `host:update` |
| `viewerModule()` | Promise of ui/viewer3d.js (the page's one copy, guard and game rooms set) |
| `quality()`, `setQuality(q)` | the 3D quality 'simple' / 'web' / 'hd' (ui/quality3d.js); setting it stops loads in every view |
| `guard(kind)` | before a 3D load: keeps unsaved edits, marks the load; resolves `done()` to call once drawn |
| `toast(text, kind)` | the page's toast ('ok', 'info', 'error') |
| `outfitEditor(force?)` | Promise of `GET /api/outfit-editor?file=` for the open save (null without one) |
| `editorDraft(who)` | a copy of the save's Outfit editor draft for a character: `{slots: {slotHex: target or null}, acknowledgeUnverified?, allowUntested?}` |
| `stageSlot(who, slot, target, opts?)` | puts a target into that outfit slot of the draft (app.js oeSet: undo step, Saved outfits conflicts, auto check). The page's Save edits writes it. `opts`: `{allowUntested, acknowledgeUnverified}`, the character's two switches as the Outfit editor keeps them (set in the draft first; a key left out is left as it is) |
| `lastCheck()` | the page's last `/api/outfit-editor/check` result for the open save, or null |
| `outfitSlots(who)` | the save's outfit slots, after `outfitEditor()`: `[{slot, number, listed, name, empty, pieces, free, edited, staged}]` (number as the Outfit editor counts them; name the game's outfit name or ''; free: a new outfit may go there (app.js oeFree); edited: changed in the edits; staged: 'add', 'replace', 'clear' when Saved outfits stages something there, else null); [] without a save |
| `takeEdit()` | the saved outfit the page's "Change it in the Outfit editor" asked for (app.js oeOpen, Saved outfits: a ready-made or story outfit in this save, or a row of Your outfit slots), handed over once: `{who, slot, label, flag, allowUnwritten, kits: [[id, state]]}` as the Outfit editor shows that slot, else null. index.js makes it the character's draft in that slot (builder `load`), at mount and on every `update()` (editpremade-160) |
| `lost(quality)` | a 3D view's WebGL context was lost at that quality: the page's rule (ui/quality3d.js: Simple from now on, the note under the views); answers whether to make the view again (false when it was Simple already). The viewer calls this instead of `window.SGQuality3D` |
| `charLooks()` | what Character looks (engine/charlooks.py, read with `GET /api/items`) offers: `{experimental, who: {lucia, jason: {now: 'own'\|'mixed'\|'preset'\|null, nowName, problem, picked: {preset, parts}\|{restore}\|null, presets: [{id, name, about, src, pieces, outfit, confirmed, tested, players, playersLabel, whole, gen, kind, faceOnly, note, aka, model, face}]}}}` (tested: proven on a console, charlooks.PROVEN (testedbadge-159); players: reported working by players, charlooks.PLAYER_CONFIRMED, "Confirmed by players" (npcswap-159), or playersLabel when the report names its own tag ("Confirmed on PS5 (community)", nikolook-160); whole: a look written whole as a confirmed recipe holds it, its parts not picked apart (nikolook-160); confirmed: a look written as working saves hold it, charlooks.py CW; gen: generated from the game's ped data, never tried in the game; kind: 'cast' or 'people', one face of a model of many people, face and hair only; faceOnly: a story character whose skin in the game's data is the player's own, face and hair only too (playaswrite-158); note: how the look's tattoos come with it, '' for most looks (charlooks.LOOK_NOTES, Bones; bones-161); aka: another name the search finds the look by, never shown, '' for most looks (Freddie Gibbs; baldnpcs-161); in Character looks' order: confirmed, story characters, other people, each A to Z), or null before the save is read (wardrobeux-157; gen, kind, model npcall-158; face: the look's face picture on the assets origin, thumbs/npc by the model's hash, ui/npcfaces.js, '' when the assets have none, npcfaces-161). `now` and `nowName` are the save as last written (Save edits included, GET /api/charlooks/now; npcnow-160, GitHub #337); `nowId` the id of that look (npcdress-160) |
| `useCharLook(who, id)` | stages that Character look for the character (`id` a preset id), or takes the pick back (`id` null), through Character looks' own handler (app.js onCharLooks: the Experimental gate, the kept copy of the own look, the toast); answers false for a bad `who` |
| `goTo(place, who)` | the classic page for the rest, the editor closing as the page moves: 'charlooks' (the NPC swap section, from 1.59.0; Barber & salon's Character looks before), 'modelswap' (NPC swap's Advanced part, the player model swap) or 'experimental' (the Experimental options switch) |
| `npcLook(who)` | the model the character is dressed as (npcdress-160): `{id, name, staged, label, pieces}` for an NPC look (picked, else in the save as last written; `label` "Dressing Lucia as Mandy" in English, `pieces` the look's pieces in the outfit worn, from `/api/outfit-editor`'s `current.lookPieces`), `{mixed: true, label}`, `{own: true}`, or null before the save's looks are read |
| `pickModel(who, id)` | the model picker (npcdress-160): stages NPC swap's look `id`, or the character's own look for `''`/null, through Character looks' own actions (app.js ndPick, onCharLooks: the same edit NPC swap stages); a Promise of the actions sent |
| `wearNow(who, kits)` | Wear it now over an NPC look (npcdress-160, engine npcdress.py): `kits` `[[id, state]]` (the builder's `target().kits`) go into the outfit the character has on when Save edits writes, the look's pieces kept there; null takes it back. Answers whether it was staged (false without an NPC look or with Experimental options off) |
| `wornNow(who)` | what Wear it now has staged for the character, `[[id, state]]`, or null |
| `close()` | turns the preview off and redraws |

Lane H may add members (documented here first); nobody removes one while a module uses it.

## 4. Context (`ctx`, given to every `create(ctx)`)

| Member | What it is |
|---|---|
| `version` | the contract version (1) |
| `root` | the editor's root element (`.wdx-root.wdx`) |
| `host` | the bridge above |
| `signal` | an AbortSignal aborted at unmount: pass it to fetches and listeners |
| `bus`, `store`, `data`, `viewer`, `lighting`, `builder`, `browse`, `looks`, `share` | the module instances, created in this order (a module may use the ones created before it in `create`, all of them after `mount`) |
| `t(s, ...args)` | a text in the page's language for text that isn't in the DOM (canvas, file names, confirm, a select's options), `{0}` filled from args (numbers before the lookup, as the page finds texts with numbers; other values after) |
| `esc(s)` | HTML escape |
| `css(name)` | adds `ui/wardrobe/<name>` as a stylesheet once (with the version query) |
| `region(name)` | the shell element of a region (section 8) |
| `announce(text)` | the live region (screen readers): English in, translated by `t()`; the same text twice is read twice |
| `exports` | every module's exports by name, frozen, set before any `create`: `ctx.exports.viewer.AUTO_FRAME`, `ctx.exports.data.CATEGORIES`, `ctx.exports.builder.STATUS`... Read constants here instead of copying them |
| `setWho(who)` | dress the other character, as the bar's Lucia and Jason buttons do (store, `char:change`, data.load, the 3D view); a Promise. Use it instead of clicking the bar |
| `layout()` | the shell's layout now: 'desktop' (1280 px and wider), 'compact' (1024 to 1279), 'tablet' (700 to 1023), 'phone' (under 700); `layout:change` says when it changes |
| `prefs.get(k, default)`, `prefs.set(k, v)` | small preferences in localStorage `sg-wdx-prefs` (JSON) |

Lifecycle: `index.mount` draws the shell, imports all modules, calls `create(ctx)` for each in MODULES order, restores
the session draft, calls `mount(regionElement)` on each module that draws, then switches to the character (data.load,
viewer.setCharacter, viewer.dress). `update()` (each page drawing) emits `host:update`. `unmount()` aborts `signal`, calls
`dispose()` in reverse order and empties the root. `create` must be cheap and synchronous; async work starts in `mount`
or on events.

## 5. Store (store.js, lane E)

One store per mounted editor. The state is replaced, never mutated (except `ext` slices, below). `set` never records
history; `commit` is the one way to change an outfit and is one undo step.

State (`initialState`):

```
{
  v: 1,
  who: 'lucia' | 'jason',                 // the character being dressed
  file: string,                           // the open save's file, '' in the demo
  outfits: {lucia: Outfit, jason: Outfit},// the drafts being built, one per character (history per character)
  saved: {lucia: Outfit|null, jason: Outfit|null},   // the save's own outfit to compare with (builder fills it)
  selected: id | null,                    // the selected worn piece (chip, model pick)
  hover: {id, who} | null,                // a tile previewed on the model (not worn)
  camera: {preset: CAMERAS key, auto: bool, turntable: bool},
  lighting: {mood: MOODS key, backdrop: BACKDROPS key, colour: '#rrggbb', lights: [Light]},
  quality: 'simple' | 'web' | 'hd',
  ui: {rail: 'open'|'icons'|'closed', sheet: 'peek'|'half'|'full', panel: 'browse'|'looks'|'wearing',
       photo: bool, compare: null|'split'|'wipe', busy: number},
  browse: {cat: CATEGORIES key | 'all', sub: string, q: string, facets: {key: value(s)}, sort: SORTS key, view: 'grid'|'list'},
  status: {lucia: {id: STATUS}, jason: {id: STATUS}},
  check: CheckResult | null,
  ext: {A: {...}, B: {...}, ...}          // lane-private, by lane letter
}
```

API: `get()`, `set(patch, {silent})` (top-level keys replaced whole; `outfits` is ignored here),
`subscribe(fn(state, prev, keys), keys?)` -> unsubscribe, `outfit(who?)`, `commit(outfit, {label, who})` -> bool,
`undo(who?)`, `redo(who?)`, `canUndo(who?)`, `canRedo(who?)`, `history(who?)` -> `{undo: [label], redo: [label]}`,
`reset(who?)` (empty draft, no history), `seed(who, outfit)` -> bool (lane E: the starting draft, what the save has on,
when the character has no draft and no history yet; not an undo step; the builder asks after every read of the save's
outfits, so a draft started over by the shell, another save, is dressed again), `persist()`, `restore()`, `ext(lane)` -> that lane's mutable object,
`dispose()`. Exports also `WHO`, `QUALITIES`, `CAMERAS`, `HISTORY_MAX` (100 steps per character), `DRAFT_KEY`,
`emptyOutfit(who)`, `piece(id, state)`, `initialState(opts)`.

Persistence: every commit, undo and redo writes `{v: 1, outfits, hist}` to sessionStorage `sg-wdx-draft:<file or
'demo'>` (the draft and its undo history survive a reload in the same tab). Preferences (camera auto-frame, rail,
browse view, last mood) go through `ctx.prefs`. My looks, favourites and recents are lane F's (localStorage keys in
section 6). Quality is the page's (host.quality), mirrored in the store.

Labels passed to `commit` are short English phrases ("Put on", "Took off", "Loaded a look"); the page translates
them where they are shown.

### Event bus (bus.js, lane H)

Names are `area:verb`. Payloads are plain objects; ids are 8-hex garment ids; `who` is 'lucia' or 'jason'.

| Event | Emitted by | Payload | Who listens (typical) |
|---|---|---|---|
| `store:change` | store | `{keys, state, prev}` | anyone redrawing from state |
| `host:update` | index | `{}` (the page drew again: save, language, 3D list) | data (reload), browse (refresh), builder |
| `char:change` | index | `{who}` | viewer, browse, builder, looks |
| `layout:change` | index | `{layout}` ('desktop', 'compact', 'tablet', 'phone') | browse (columns), viewer (pixel ratio), looks (rail) |
| `outfit:change` | store | `{who, outfit, label, canUndo, canRedo}` | viewer (dress), builder (strip, check), browse (worn marks), index (Undo/Redo) |
| `item:try` | browse, looks | `{id, who, off?}` (`off`: Browse's tile of a piece already worn, 1.60.0) | builder (applies `wear`, or `remove` with `off`) |
| `item:preview` / `item:preview-end` | browse | `{id, who}` / `{id}` | viewer |
| `item:fav` | browse (also builder, looks: 1.58.0) | `{id, on, who?, from?}` | looks, browse, builder |
| `item:select` | builder | `{id}` or `{id: null}` | viewer (highlight), browse (reveal) |
| `viewer:pick` | viewer | `{id, slot}` | builder (select the chip) |
| `viewer:ready` | viewer | `{who}` | index, lighting |
| `viewer:progress` | viewer | `{loaded, total, hd: {done, total}}` | index (footer, "HD 3 of 7") |
| `viewer:lost` | viewer | `{quality}` | index |
| `camera:change` | viewer | `{preset}` | index, browse |
| `light:change` | lighting | `{mood, backdrop}` | viewer |
| `photo:open` / `photo:close` | lighting | `{}` | index (hides the side panels) |
| `quality:change` | index | `{quality, hdplus}` (hdplus: High with the HD+ tier, also `ctx.prefs.get('hdplus')`) | viewer |
| `look:wear` | looks | `{look, source}` | builder (applies `load`) |
| `check:result` | builder | `{who, pieces: {id: STATUS}, blocking: [code]}` | browse, index (footer) |
| `write:request` | index | `{who}` (after index applied `{type: 'slot'}` with the slot picked in the Write sheet) | builder (stage) |
| `write:done` | builder | `{who, ok, code}` (and `ids`, `names`, `need` on a refusal), exactly once per write:request, failures too (index waits 15 s, then says it failed) | index |
| `share:open` | index, share | `{}` | share |
| `toast` | any | `{text, kind, undo}` (English text, index translates it; `undo`: true shows the shell's own toast with an Undo button that calls builder.undo, else the page's toast) | index |
| `announce` | any | `{text}` (English) | index (live region) |
| `error` | any | `{module, code, detail}` | index (logs; shows a quiet note) |

A new event is added to this table, to `bus.EVENTS` and to the block in section 14 before it is used.

## 6. Module APIs

Every module exports `NAME`, `LANE` and `create(ctx)`; `create` returns the instance. Every instance has `dispose()`;
every module that draws has `mount(regionElement)`. Promises never reject for an expected failure (a missing model, no
engine): they resolve a neutral value and emit `error` on the bus.

### bus.js (lane H)
`EVENTS` (name -> emitter). Instance: `on(name, fn)` -> off, `off(name, fn)`, `once(name, fn)`, `emit(name, detail)` ->
handler count, `clear()`, `dispose()`. `'*'` listens to everything as `fn(name, detail)`. A throwing handler is
logged and the others still run.

### data.js (lane C)
Exports `CATEGORIES` ([key, English label]: tops, bottoms, full, shoes, hats, glasses, jewellery, under, hair, other),
`FACETS` ([key, kind, values]: colour, fits, owned, hd, isNew), `SORTS` (relevance, name, colour, recent).
Instance:
- `load(who, {force})` -> `{who, count, source}`; source 'split' (the per-character wardrobe manifest), 'manifest'
  (the full one the page read) or 'none'.
- `ready(who)` -> bool.
- `query({who, cat, sub, q, facets, sort, offset, limit})` -> `{ids, total, counts: {cat: {k: n}, sub: {k: n},
  <facet>: {value: n}}}`; synchronous after `load`, one id per model unless `facets.colour` picks a colour (the tile's
  swatches are `item(id).colours`). Search uses window.SGSearch (ui/garmentsearch.js) in the page language and English.
- `item(id, who)` -> Item | null; `group(id, who)` -> `{model, ids}`.
- `categories(who)` -> `[{id, label, count, subs: [{id, label, count}]}]`.
- `thumb(id, who)` -> `{url}` | `{sheet, x, y, w, h, sw, sh}` | null (sw, sh: the whole sheet's size in pixels, for
  `background-size`).
- `storyLooks(who)` -> Promise `[Look]` (the manifest's looks plus the game's bundled outfits from `/api/garments`), each
  with `gameOutfit` (section 7) where the game's outfit id is known, and `group`, `chapter`, `bundled` for sorting.
- `saveOutfits(who)` -> Promise `[Look]` (the save's 11 outfit slots and "Wearing now", `/api/outfit-editor`; "Wearing
  now" has `current: true`, an empty slot `empty: true`).
- `names(ids, who)` -> Promise `{id: name}` in the page language (`/api/garment-names`).
- `info(who)` -> `{source, generated, count, models}` of the loaded catalogue (source as `load` answers; generated: the
  split manifest's date, '' otherwise; count: pieces; models: garment models), null before `load`.

### viewer.js (lane A)
Exports `CAMERAS` (full, upper, face, hands, feet, back, three-quarter: keys 1 to 7), `AUTO_FRAME` (category ->
preset). Instance: `mount(el)`, `setCharacter(who, {shape})`, `dress(pieces)` (exactly these pieces, web tier first,
HD swapped in place when quality is 'hd'; resolves when the web tier is drawn), `preview(id)` / `endPreview()` (web
tier only, started at once: Browse has already waited `PREVIEW_DELAY` or `LONG_PRESS` before it emits item:preview, so
the viewer adds no delay of its own; aborted on end), `camera(name, {instant})` (or 'reset'), `highlight(id|null)`,
`setHidden(id, bool)`, `setQuality(q)`, `setStage(stage)` (lane B's `{apply({THREE, scene, camera, renderer}),
dispose()}`, applied whenever the scene is built), `renderTo(w, h, {transparent, scale})` -> Promise<Blob|null> PNG
off-screen, `stats()` -> `{fps, frameMs, drawCalls, triangles, gpuBytes, hd: {done, total}, tier}`, `three()` ->
`{THREE, scene, camera, renderer, viewer}` | null, `on(name, fn)` -> off (a bus listener; a bare name means
`viewer:<name>`, so `on('ready', f)` hears viewer:ready), `wear(id)` -> Promise (adds one piece to what is drawn, view
only: the outfit is the builder's), `showLook(look | null, {hd = true})` -> Promise<bool>: draws the game's whole story
look, the manifest's file `host.models3d().manifest.looks[look.who][look.gameOutfit]` (body and clothes in one; HD only
on this explicit call, the caller shows its size first: Looks' "Show the whole look in high detail" on a story look
with `hd` and `gameOutfit`) in place of the pieces, until `showLook(null)` or the next `dress()`; false when there is no
such model. Emits viewer:ready, viewer:progress, viewer:pick, viewer:lost, camera:change. Keeps the page's
`sg-3d-lost` recovery through `host.lost()` (Simple, redraw, never reload) and calls `host.guard` before loads.
Keyboard on the stage: arrows turn, +/- zoom, 1 to 7 presets, R resets; drag, wheel, pinch. Strand hair keeps under
the triangle budget per file (viewer-hair.js `HAIR_TRIS`: fewer child strands first, phones less). Hair pass
(wdx-hair-157): strand hair's level of detail is by strand count: far away (a strand under `LOD.px` pixels wide) a
random share of the strands is drawn, each as much wider, so a style covers what all its strands would; close up every
strand at its own width; while the view moves a file draws at most `LIVE_SEGS` segments (the still picture draws them
all). Sub-pixel coverage is cut per strand, so dense hair fills up.
Studio pass (wdx-studio-157): the character stands in one still frame of the game's own idle clip (viewer-stances.js,
made by tools/gen_wardrobe_stances.py; Lucia's heels idle while a mid or high heeled shoe is on), with the feet on the
floor and what isn't skinned (strand hair) carried by the head; the camera bar's "Arms out" switch (`ctx.prefs`
'armsOut') shows the bind pose to check the fit. Pieces under other pieces (the game's layer masks) and the body under
clothes (not its hands and face) are drawn a few millimetres deeper (depth only), so they can't poke through. Once
nothing has moved for a moment the view draws a still picture (viewer-still.js): 48 jittered passes at High, 20 at
Normal, averaged, with soft key-light shadows, stochastic hair coverage and ambient occlusion, then stops (0 frames a
second); not on Simple or a software driver unless `ctx.prefs` 'still' is true. At High a garment uses its HD+ file
where it is at most 25 % bigger than its hd file (the stitch repair). Viewer gains `setStance(stance)` and `studioEnv()`
(ui/viewer3d.js) and a `drawHook`.

### lighting.js (lane B)
Exports `MOODS` (neutral, daylight, sunset, neon, spotlight, mono, overcast, pastel, storm, poolside, with labels
Neutral, Daylight, Sunset, Neon night, Spotlight, Monochrome, Overcast, Pastel morning, Storm light, Poolside; the
first six are the spec's, the last four lane B's), `BACKDROPS` (plain, gradient, room = the game's walk-in wardrobe from our export,
transparent), `MAX_LIGHTS` 3, `ASPECTS` (1:1, 4:5, 9:16, 16:9), `PHOTO_MAX` 4096. Instance: `mount(el)` (its controls
in the stage region, which the shell mounts it into after the viewer, index.REGIONS; a shell that doesn't still gets
them on the first viewer:ready, and a second mount does nothing; hands the viewer its stage), `apply(mood)`, `backdrop(kind, {colour})`, `addLight(Light)` ->
index | -1, `updateLight(i, patch)`, `removeLight(i)`, `openPhoto()`, `closePhoto()`, `capture({aspect, long,
transparent})` -> Promise<Blob|null>. Light = `{colour: '#rrggbb', intensity: 0..10, angle: degrees, height: -1..1}`.
Real three.js lights only. Photo mode's own SSAO and accumulated anti-aliasing stay; the live view's still picture
(viewer.js, studio pass) is the viewer's. The neutral mood is the studio (wdx-studio-157): five lights placed as the
viewer's studio environment's lamps (`studio: true`, Viewer.studioEnv) and Neutral tone mapping (`tone: 'neutral'`).

### browse.js (lane D)
Exports `PREVIEW_DELAY` 350 (120 before 1.60.0), `MAX_TILES` 60, `LONG_PRESS` 380 (ms of touch before a preview). Instance: `mount(el)`, `refresh()`, `setCategory(cat, sub)`,
`focusSearch()`, `reveal(id)`. Every category is on view with its count (wardrobeux-157): beside the pieces as a list
when Browse is 440 px wide or more (container `wdx-br`), else as wrapping chips that scroll away above the pieces (the
grid keeps the panel's height); kinds wrap as chips over the pieces. Emits item:try, item:preview, item:preview-end, item:fav. Reads `data.query`,
`data.item`, `data.thumb`, `builder.status`, `looks.isFavourite`, and `looks.list('story')` for a search's whole looks
(above the pieces; "Wear this look" calls `ctx.setWho` for the other character's look, then `looks.wear`). Keyboard: roving tabindex, arrows move, Enter
wears, Space previews, F favourites. Hover (desktop) or long-press (touch) previews; tiles are buttons named with
the garment, its colour and its status.

### builder.js (lane E)
Exports `ACTIONS` and `STATUS` (safe, added, experimental, refused, unknown). Instance: `mount(el)` (the Wearing
strip: one chip per piece with thumbnail, name, status and way of wearing, and a take-off cross; since 1.60.0 the
wear-style toggle, eye, pin and heart are in the selected piece's details under the strip), `apply(action)` ->
bool (one undo step), `undo(who?)`, `redo(who?)`, `diff(who?)` -> `{added: [id], removed: [id], changed: [{id, from,
to}]}`, `target(who?)` -> the engine target, `status(id, who?)`, `check(who?)` -> Promise<CheckResult|null>,
`stage(who?)` -> Promise<{ok, code}> (a refusal also carries `ids`, `names` and `need`: the pieces that stop it, their names, and the switch that lets them through, 'allow', 'untested', 'ack' or ''), `blockers(who?)` -> [{code, ids, need}] from the last check (1.60.0). Listens to item:try, look:wear, write:request; emits item:select, check:result,
write:done, toast (what came off, with Undo), announce ("Put on X, took off Y"). The strip starts from what the save
shows the character wearing (`store.seed()` once the save's outfits are read). The selected piece is shown under the
strip with its whole name, kind and colour (chips cut long names short; their title holds the whole name).

Actions (`{type, who?, ...}`; `who` defaults to the store's):
`wear {id, state?}` (what shares its wardrobe slot comes off, a one-piece takes off top and bottom, pairs in
`layers`/`pieceLayers` stay; the state defaults to what the game writes for it: `shown`, `guessStates`,
`modelStates` of `/api/outfit-editor`), `remove {id}`, `state {id, state}`, `hide {id, hidden}` (view only),
`pin {id, pinned}` (kept by Randomise and Clear with keepPinned), `clear {keepPinned?}`, `load {outfit}`,
`slot {slot}` (the save's outfit slot to write into), `label {label}`, `allow {on}` (allowUnwritten, Experimental),
`untested {on}` (allowUntested: "Allow pieces with an untested way of wearing", per character), `acknowledge {on}`
(acknowledgeUnverified: "Save this way of wearing anyway"). `stage()` passes the last two to `host.stageSlot` as its
`opts`.

### looks.js (lane F)
Exports `STYLE_TAGS` (everyday, street, smart, night, beach, sport, work, heist, biker, retro, dark, bright, story),
`SOURCES` (story, save, mine, favs, recent), `RECENT_MAX` 30, `KEYS` (localStorage `sg-wdx-looks`, `sg-wdx-favs`,
`sg-wdx-recent`). Instance: `mount(el)`, `list(source, who)` -> Promise<[Look]>, `wear(look)` (emits look:wear),
`saveLook(name, {tags, outfit})` -> id, `renameLook(id, name)`, `removeLook(id)`, `favourite(kind, id, on)` (kind
'item' or 'look'), `isFavourite(kind, id)`, `recent()` -> [id], `randomise({slots, owned, experimental, sameColour,
keepHair})` -> bool (one undo step through builder; `slots`: CATEGORIES keys to roll, null for all; Item `part` words
are accepted too, for callers that have those), `compare(mode)` ('split', 'wipe' or null). The rail draws itself as
icons only while the store's `ui.rail` is 'icons' (76 px wide: section titles as icons with their name as the button's
label, no text lines). Compare is a modal `<dialog>` inside the looks region.

### share.js (lane G)
Exports `LINK_PREFIX` ('#wdx='). Instance: `open()`, `close()`, `code(who?)` -> SG2 code or '', `file(who?)` ->
.sgoutfit.json text or '', `link(who?)` -> demo link fragment or '', `readLink(hash)` -> `{outfit, skipped}` | null,
`importText(text)` -> Promise<{outfit, skipped: [{id, why}]} | {error}>, `card(who?)` -> Promise<Blob|null>. Codes
and files use window.SGOutfitShare (encode, decode, buildFile, parseFile); an import is checked against the save
with `/api/outfit-editor/import` and `/check` when there is an engine, and in the demo only against the catalogue.

### index.js (lane H)
Exports `CONTRACT_VERSION`, `PREFIX` ('wdx-'), `MODULES`, `REGIONS`, `BUDGETS`, `LAYOUTS` ([name, width it is under]),
`SHEETS` (peek, half, full), `SHORTCUTS` ([keys, English, where]), `QUALITY_CHOICES`, `DEBUG_KEY`, `layoutFor(width)`,
`statusCounts(outfit, checkResult)` -> `[[STATUS, n]]`, `mount(root, host)` -> Promise `{ctx, update(), unmount()}`,
`update()`, `unmount()`. `REGIONS` maps a region to its module, or to a list mounted in order (stage: viewer, then
lighting).

QA hook: while the page has `window.__wdxQA` (tests/ui/wardrobe3d's probe) or localStorage `sg-wdx-debug` (DEBUG_KEY)
is '1', the mounted editor sets `window.__wdxDebug`, frozen and read-only: `contract`, `stats()` (viewer.stats()),
`layout()`, `who()`, `worn()` (ids), `status()` (the last check's `{id: STATUS}`). Removed at unmount; never set
otherwise. Nothing may change the editor through it.

What the shell draws and does:
- The bar (1.62.0): Back to the page (phone full screen), Lucia or Jason, "Play as another character" with the
  Experimental tag (in More on a phone), the Quick mode mark while it is on, Undo and Redo (their title names the step),
  the side panel's drawer button (tablet), full screen (phone), and More: 3D quality (Simple, Normal, High, and Highest
  (HD+) when the assets have the HD+ tier), Quick mode, Keyboard shortcuts, Back to the classic editor.
- Panels (1.62.0): Looks and Browse are each in a `section.wdx-panel` with the shell's heading (`h3.wdx-ph`: "Looks",
  "Browse", for screen readers), both in the side panel behind its two tabs; Looks and Browse draw no title of their
  own.
- Play as another character (wardrobeux-157): the bar's button and the Looks card open the Characters sheet (a modal
  `<dialog>` in the footer region): Lucia or Jason to dress (`ctx.setWho`), the Experimental warning (keep a backup),
  and for each character the Character looks `host.charLooks()` lists (Vicki, Mandy...) with "Use this look" or
  "Remove pick" (`host.useCharLook`, disabled while Experimental options are off, with a button to that switch), then
  "Open NPC swap" and "Player model swap" (`host.goTo`). The 3D view shows the NPC look's own head, eyes, teeth,
  skin and hair when `npc/index.json` in the 3D assets has it (viewer-npc.js, wdx3d-161), and the character's own look
  otherwise; the sheet says which. A page redraw (a pick redraws it) shows an open dialog as a modal again (`update()`). With more than 24
  looks (npcall-158: the game's other people) the sheet has a search on the name (and model name), group headings
  (Confirmed by working saves, Story characters, Other people) and "Show more" per character, 24 at a time; a picked
  look always shows. Generated looks say "Not tested yet"; a 'people' look says it is face and hair only.
- The splitter between the stage and Browse (desktop, compact): drag it or use the arrow keys, Home and End on it
  (`role="separator"`); a double click goes back to the default. Kept in `ctx.prefs` 'browseW' (px), Browse never under
  300 px and the stage never under 360 px. The Wearing region is in `section.wdx-wearbox` (named
  "Wearing" for screen readers) with no shell heading: the builder draws its own head (title, count, Clear all).
- The footer (sticky at the bottom): "n pieces on." and one pill per status from the last `check:result` (icon and
  words, never colour alone), "Loading n of m" or "HD n of m" from `viewer:progress` (not on phones: lane A's stage
  indicator says it there), Share (emits `share:open` only; the Share module opens its sheet on it), Write to save. On phones a tab bar: Looks,
  Browse, Wearing (with the number of pieces on), Share, Write.
- Write to save opens the shell's Write sheet (a dialog in the footer region): in the demo it explains that writing
  needs the app and links `/download`; without a save or without pieces it says what to do first; else it lists what
  comes on, comes off and is worn differently (`builder.diff`), the status pills, the outfit slot (`host.outfitSlots`,
  the draft's slot else the first free one; a slot Saved outfits stages is refused), refused pieces block it, then "Add
  to my edits" applies `{type: 'slot'}`, emits `write:request` and waits for `write:done`. The result goes to the live
  region and the page's toast ("It’s in outfit n now. Press Save edits to this save to write it."). The page's Save
  edits bar writes it, unchanged.
- Keys inside the editor, never while typing in a text box: Ctrl+Z undo, Ctrl+Shift+Z and Ctrl+Y redo, `/` search
  (opens the drawer or sheet first), `?` the shortcuts sheet, Esc closes Photo mode, the drawer, or lowers a full sheet.
  The stage's and the grid's own keys are lanes A and D's (listed in the sheet).
- The live region: `announce` events and the shell's own lines (who is being dressed, the sheet's height, the write
  result, the 3D view lost).
- `error` events go to the console and show one quiet line in the footer for 8 s.

## 7. Data shapes

```
Outfit = {who, slot: hex8|null, label: hex8|null, flag: 0..999, allowUnwritten: bool, allowUntested?: bool,
          acknowledgeUnverified?: bool, pieces: [Piece]}
Piece  = {id: hex8, state: hex8|null, hidden: bool, pinned: bool}           // each id once; state null = builder picks
Item   = {id: hex8, who, name: string|null, cat: CATEGORIES key, sub: string, slot: hex8|null (the game's wardrobe slot),
          part: string (the 3D slot word: top, bottom, feet, hat, hair...), model: string (colour group key),
          colours: [hex8] (the group, in order), colour: {name, rgb: '#rrggbb'|null, family: FACETS colour|null},
          fits: 'own'|'kit'|'npc'|'story', owned: bool|null, states: [hex8],
          m3d: {web: Src, hd: Src|null, hdp: Src|null, tint, layer: hex8|'', hides: [[hex8, hex]], hair: bool} | null,
          thumb: {url}|{sheet, x, y, w, h, sw, sh}|null, isNew: bool}
Src    = {url, size, meshopt: true}                                           // as app.js m3dManifest's src()
// Item.m3d.hdp: the HD+ file (04-hdplus-contract.md), only while the manifest has that tier; a character's default hair
// also has hdpFace (the HD+ brows and lashes, a file of their own) beside hdp (the scalp)
Look   = {id, who, source: SOURCES key | 'shared', name: string, game: bool (name is game text: data-no-i18n),
          tags: [STYLE_TAGS key], outfit: Outfit, hd: {bytes}|null, thumb: {url}|null,
          gameOutfit: hex8|null}  // a story look's game outfit id (the key of manifest.looks[who], for viewer.showLook)
// data.js's looks may carry more, which looks.js doesn't keep: story looks group, chapter, bundled, hd.url, hd.hair;
// save looks current (Wearing now), empty (an empty slot)
Target = {kits: [[hex8 garment, hex8 state]], label: hex8, flag: 0..999, allowUnwritten?: true}   // outfiteditor._target
CheckResult = {problems: {who: {slotHex: [code]}}, pieces: {who: {slotHex: {id: [code]}}}, preview?, refused?, detail?, field?}
```

Status from codes (builder): no code -> 'safe'; not owned but will be added -> 'added'; `unwritten_garment`,
`untested_state`, try-on kits -> 'experimental'; `not_compatible`, `hides_outfit`, `garment_dropped`, `not_shown`
(1.57.0: a piece a player's Xbox never showed, the character's `noShow`, refused before the check too),
`unverified_garment`, `unowned_garment` (until allowed), `slot_clash`, `bad_state` -> 'refused' (with the page's
words for the reason, app.js oeSay/oeErr); no check yet -> 'unknown'.

## 8. DOM, CSS, accessibility

- Class prefix `wdx-` for every class; data attributes `data-wdx-*`. (`wd3-` belongs to the current Wardrobe, 1.53.0.)
  Never use `data-act` or the page's other `data-*` handlers inside the editor: app.js listens on the whole document.
  Reserved by lane H: `data-wdx-preview`, `data-wdx-host`, `data-wdx-region`, `data-wdx-who`, `data-wdx-undo`,
  `data-wdx-redo`, `data-wdx-shell`, `data-wdx-css`, and every other `data-wdx-*` index.js draws (`data-wdx-panel-of`,
  `-grip`, `-tab`, `-share`, `-write`, `-write-*`, `-quality`, `-keys*`, `-full-on`, `-full-off`, `-rail-toggle`,
  `-drawer-toggle`, `-snack*`, `-status`, `-counts`, `-load*`, `-note`, `-sum`, `-slot*`, `-dlg-close`, `-chars*`,
  `-split`, `-skip`, `-quick`, `-classic`, `-npc*`, `-model`, `-wear-now`, `-wear-undo`, and `data-wdx-rove`, which any lane may put on its own group of buttons:
section 15, wdxnext-160). Other lanes
  name theirs after their module (`data-wdx-browse-*`, `data-wdx-view-*`...). Classes too: the shell's are
  `wdx-shell`, `-bar`, `-panel`, `-ph`, `-stage`, `-wearbox`, `-wearing`, `-foot`, `-sum`, `-status`, `-counts`, `-st*`,
  `-load*`, `-fnote`, `-acts`, `-tabs`, `-tab*`, `-snack*`, `-dlg*`, `-wdiff*`, `-field`, `-fine`, `-warn`, `-keys*`,
  `-sb`, `-who*`, `-tube`, `-hist`, `-q`, `-back`, `-rail-b`, `-drawer-b`, `-full-b`, `-grip`, `-flip`, `-overlay`,
  `-live`, `-looks`, `-browse`, `-chars*`, `-ch-*`, `-exp-tag`, `-split`; a module's start with its module's word or a short prefix of its own (`wdx-lk-`,
  `wdx-share-`, `wdx-wear-`...). The shell renamed its `wdx-ib`, `wdx-wear`, `wdx-diff` and `wdx-note` to keep clear
  of the builder's.
- The shell's state is on `.wdx-shell` for every lane's CSS to read (never to set): `data-wdx-layout` (desktop,
  compact, tablet, phone), `data-wdx-rail` (open, icons, closed), `data-wdx-sheet` (peek, half, full),
  `data-wdx-panel` (looks, browse: the phone's sheet), `data-wdx-full` (phone full screen), `data-wdx-drawer`,
  `data-wdx-photo`, `data-wdx-compare`, `data-wdx-who-now`. `--wdx-tube` is the character's colour (Lucia orchid,
  Jason lagoon) for accents. The store's `ui.rail`, `ui.sheet`, `ui.panel` and `ui.photo` are the shell's: modules
  read them; `ui.photo` follows `photo:open` and `photo:close`.
- Regions (`ctx.region(name)`): bar, looks, stage, browse, wearing, footer, overlay, live. Draw only into yours. A
  modal `<dialog>` (shown with showModal, so the browser draws it above everything) may live in the module's own region
  (lane F's Compare, lane H's Write sheet in the footer); the overlay region is for non-modal layers over the stage.
  Two regions are shared, each lane appending its own element and never touching the other's: stage (A's canvas and
  camera bar, B's mood and backdrop controls) and overlay (B's Photo panel, G's Share sheet).
- Each lane's CSS is its own file under ui/wardrobe/, loaded with `ctx.css('<file>.css')` in `mount`. Selectors start
  with `.wdx`. Colours, radii, spacing and motion come from ui/tokens.css (`--sg-*`). The page's shared classes may be
  used as they are (`btn`, `btn small`, `quiet`, `primary`, `toggle`, `icon`, `vh`), never restyled outside `.wdx`.
- Icons: the page's sprite, `<svg class="icon" aria-hidden="true"><use href="#i-name"/></svg>` (ids in ui/index.html).
  A new icon is a request to lane H. For the wardrobe: `i-flask` (experimental), `i-cube` (has a 3D model; "No 3D"
  draws it struck through or with its words), `i-undo`, `i-redo`, `i-keyboard`, `i-panel`, `i-share`.
- RTL: Arabic sets `dir="rtl"` on `<html>`. Use logical properties (`inline-start`, `inline-end`, `margin-inline`,
  `inset-inline`) only; the columns mirror by themselves. Turn arrows mirror; the 3D picture and the camera never do.
- Layout: desktop three columns (Looks 236 to 280 px, Stage flex and at least 360 px, Browse 360 to 760 px, 46% of
  the editor's width by default, or the splitter's width), Wearing strip and footer
  below, about the window's height; under 1280 px the rail is icons (76 px: the Looks module draws an icon list when
  `ui.rail` is 'icons'); under 1024 px Browse is a drawer over the stage's end side; under 700 px (phones, 390 x 844)
  the stage on top, the Wearing row and a tab bar, and full screen (the default; Back to the page leaves it) holds
  Looks, Browse or Wearing (store `ui.panel` 'wearing'; the strip is not shown under the stage then) in a bottom
  sheet (peek about 8.5rem, half 34% of the height, full 52%; drag the grip or press it). The stage never scrolls
  away and keeps at least 30% of the height. Photo mode shows the bar and the stage alone.
- Accessibility: every control is a real button or input with a name; tiles named with garment, colour and status;
  state never by colour alone; visible focus; 44 px touch targets; roving tabindex in the grid; the Wearing strip is
  the text alternative of the 3D; `prefers-reduced-motion` stops the turntable and eased cameras; the live region
  says what changed ("Put on X, took off Y") and write results.

## 9. Words and translations (i18n)

- The page is written in English and ui/i18n.js translates it as it appears: the key of a translation is the English
  text itself (ui/i18n/<code>.json, `{"English": "translation"}`), whole text first, then sentence by sentence.
  Numbers in a text become `{0}`, `{1}` in the key. So: write plain, complete English sentences in the DOM; never
  build a sentence from pieces; put numbers as digits.
- Text, `aria-label`, `title`, `placeholder` and `alt` in the DOM are translated automatically. Text that isn't in the
  DOM (canvas, a PNG card, a file name, `confirm`) goes through `ctx.t()`.
- Game text (garment names, outfit names, the save's labels), codes and hashes are wrapped in an element with
  `data-no-i18n`.
- 15 languages plus English: ar, de, es, fr, it, ja, ko, nl, pl, pt-BR, ru, tr, vi, zh-CN, zh-TW. Arabic is right to left.
  Every new English string needs all 15, no em dash, the same `{n}` placeholders.
- Each lane writes its strings as a delta script in the outer repo, `dev_scratch/i18n/delta_158_wdx_<lane letter>.py`
  (the format of `delta_158_wdxbase.py`: KEYS, TR per language, idempotent, `--root <save-garage dir>`), applies it in
  its branch and commits the changed ui/i18n/*.json. On a merge conflict in ui/i18n/*.json take the target branch's
  files and run the deltas again.
- Tone: as the rest of Save Garage, short and friendly, "you" informal where the language has it (du, tu, tú, ты).

## 10. Engine endpoints

Used as they are (no change needed to start):

| Endpoint | For | Used by |
|---|---|---|
| `GET /api/models3d` | the assets base (`assets.base`); host.loadModels3d reads it and the assets' manifest.json | C (through host) |
| `GET /api/garments` | garments (id, label, readable, cat, kind, who, slot, tags, inCatalogue), the game's outfits, states, slots | C |
| `GET /api/items/catalog` | the item catalogue (items: id, k, c, s, cat, tg, t), tryOn kits, labels, families | C |
| `GET /api/garment-names?lang=` | names in the page language | C |
| `GET /api/items?file=` | what each character of this save owns | C (owned facet) |
| `GET /api/outfit-editor?file=` | per character: current, 11 slots, labels, states, shown, owned, wholeOutfits, untested, modelStates, guessStates, layers, pieceLayers, maxKits, barePreset | C (saveOutfits), E (rules, states), F |
| `POST /api/outfit-editor/check` `{file, edit}` | problems, pieces, preview (nothing written) | E |
| `POST /api/outfit-editor/import` `{code}` or `{file}` or `{data}` | read a share code or file | G |
| `GET /api/outfit-editor/export?file=&who=&slot=` | one slot as JSON | G |
| `GET /api/equip?file=&who=&hash=` | one item for a character (its slot and state) | E |
| `GET /api/outfit-art` | local outfit screenshots | F |
| writing | through `host.stageSlot` (oeSet) and the page's Save edits (oeGate, then the save job), unchanged | E |

`edit` is `{who: {slots: {slotHex: Target|null}, acknowledgeUnverified?, allowUntested?}}`. The engine's refusal codes
and checks are not changed by any lane.

New, owned by the lane named:

| What | Lane | Notes |
|---|---|---|
| Per-character wardrobe manifests on the assets host: `<assets base>wardrobe/<who>.json`, format `save-garage-wardrobe/1` (items grouped by model with colourways, colour family, facets, HD flags, thumbnail sprite cells), under 400 KB gzipped each | C | static files, not an engine endpoint; data.js falls back to the full manifest when missing |
| `GET /api/models3d` gains `assets.wardrobe: {lucia: path, jason: path}` when the split exists (optional hint) | C | engine/models3d.py index(); the response stays compatible |
| Optional later: `GET/POST /api/wardrobe-looks` to keep My looks in the data folder (desktop app) | F | only if localStorage proves not enough; a POST needs the same guards as other POSTs (tests/test_api_guards.py) |

No other engine change is planned. A lane needing one asks lane H to amend this table first.

## 11. Performance budgets (spec 3.7; `index.BUDGETS`)

- Frame time 16.7 ms on desktop while interacting, 33 ms on phones; render on demand, 0 fps when idle, except the idle
  animation (1.62.0): at most `IDLE.fps` (30 desktop, 24 phone or Simple, 12 software) and at most a quarter of the time
  where a frame costs more (`IDLE.duty`); 0 while it is off, held, the tab is hidden or the stage is off the screen.
- Under 150 draw calls for a full outfit (web tier); triangles under 300k (web), 1.5M (HD).
- GPU memory: Simple 192 MB, Normal 384 MB, High 1.2 GB; past that drop HD textures of hidden or covered pieces first.
- Pixel ratio caps: Simple 1, Normal min(dpr, 1.5), High min(dpr, 2); photos off-screen up to 4096 px.
- No main-thread task over 50 ms during a try-on (parse in slices, one texture upload per frame).
- First lit frame under 1.0 s warm, 2.5 s cold; a try-on under 150 ms warm, 600 ms cold.
- HD only when quality is 'hd', per piece after the web tier is on screen, 2 fetches at a time, aborted when the piece
  comes off; whole HD story looks only on an explicit action that shows the size.
- Hover previews web tier only, after 350 ms (1.60.0; was 120), aborted on leave.
- Browse: under 60 tile elements in the DOM; thumbnails as sprite sheets or lazy WebP at 2x, `decoding="async"`.
- Manifest: the per-character wardrobe manifest under 400 KB gzipped; never load the vehicles section for the wardrobe.
- Context loss: the existing `sg-3d-lost` recovery (switch to Simple, redraw, never reload the page).

## 12. Order, branches and merging

- Each lane works in its own branch off wardrobe-base-157 (`wardrobe-<lane letter>-<topic>`), in its own files.
- A, C and E land first (others build against the stubs meanwhile, which already answer every call).
- Lane H merges lanes in, keeps the preview switch working at every merge, and runs the full suite.
- A lane's done means: its module implements this API, its tests pass, `node --check` passes, the full suite passes,
  and with the switch on the page loads the editor with no console errors.

## 13. Changing the contract

Only lane H edits this file. A lane that needs a new export, event, state key or host member asks lane H; the change is
added here (and in the block below, and the stub) in its own commit before anyone uses it. Additions are fine at any
time; renames and removals need every lane that uses the name to agree. Bump `CONTRACT_VERSION` only for a change that
breaks a caller.

## 14. Machine-readable API (checked by tests/test_wardrobe3d_contract.py)

```json
{
  "contract": 1,
  "prefix": "wdx-",
  "previewKey": "sg-wdx-preview",
  "modules": {
    "bus": {"lane": "H", "exports": ["NAME", "LANE", "EVENTS", "create"],
            "instance": ["on", "off", "once", "emit", "clear", "dispose"]},
    "store": {"lane": "E", "exports": ["NAME", "LANE", "WHO", "QUALITIES", "CAMERAS", "HISTORY_MAX", "DRAFT_KEY", "emptyOutfit", "piece", "initialState", "create"],
              "instance": ["get", "set", "subscribe", "outfit", "commit", "seed", "undo", "redo", "canUndo", "canRedo", "history", "reset", "persist", "restore", "ext", "dispose"]},
    "data": {"lane": "C", "exports": ["NAME", "LANE", "CATEGORIES", "FACETS", "SORTS", "create"],
             "instance": ["load", "ready", "query", "item", "group", "categories", "thumb", "storyLooks", "saveOutfits", "names", "info", "dispose"]},
    "viewer": {"lane": "A", "exports": ["NAME", "LANE", "CAMERAS", "AUTO_FRAME", "BUSY_DELAY", "PREFETCH_MAX", "dressPlan", "stillGone", "create"],
               "instance": ["mount", "setCharacter", "dress", "preview", "endPreview", "camera", "highlight", "setHidden", "setQuality", "setStage", "renderTo", "stats", "three", "showLook", "on", "wear", "prefetch", "pause", "holdPose", "idle", "dispose"]},
    "lighting": {"lane": "B", "exports": ["NAME", "LANE", "MOODS", "BACKDROPS", "MAX_LIGHTS", "ASPECTS", "PHOTO_MAX", "create"],
                 "instance": ["mount", "apply", "backdrop", "addLight", "updateLight", "removeLight", "openPhoto", "closePhoto", "capture", "dispose"]},
    "builder": {"lane": "E", "exports": ["NAME", "LANE", "ACTIONS", "STATUS", "create"],
                "instance": ["mount", "apply", "undo", "redo", "diff", "target", "status", "check", "stage", "dispose"]},
    "browse": {"lane": "D", "exports": ["NAME", "LANE", "PREVIEW_DELAY", "MAX_TILES", "create"],
               "instance": ["mount", "refresh", "setCategory", "focusSearch", "reveal", "dispose"]},
    "looks": {"lane": "F", "exports": ["NAME", "LANE", "STYLE_TAGS", "SOURCES", "RECENT_MAX", "KEYS", "create"],
              "instance": ["mount", "list", "wear", "saveLook", "renameLook", "removeLook", "favourite", "isFavourite", "recent", "randomise", "compare", "dispose"]},
    "share": {"lane": "G", "exports": ["NAME", "LANE", "LINK_PREFIX", "create"],
              "instance": ["open", "close", "code", "file", "link", "readLink", "importText", "card", "dispose"]},
    "index": {"lane": "H", "exports": ["CONTRACT_VERSION", "PREFIX", "MODULES", "REGIONS", "BUDGETS", "LAYOUTS", "SHEETS", "SHORTCUTS",
                                     "AREAS", "QUALITY_CHOICES", "DEBUG_KEY", "layoutFor", "statusCounts", "mount", "update", "unmount"]}
  },
  "events": ["store:change", "host:update", "char:change", "layout:change", "outfit:change", "item:try", "item:preview", "item:preview-end",
             "item:fav", "item:select", "viewer:pick", "viewer:ready", "viewer:progress", "viewer:lost", "camera:change",
             "light:change", "photo:open", "photo:close", "quality:change", "look:wear", "check:result", "write:request",
             "write:done", "share:open", "toast", "announce", "error"],
  "host": ["contract", "version", "demo", "file", "who", "api", "T", "esc", "lang", "experimental", "platform", "models3d", "loadModels3d",
           "viewerModule", "quality", "setQuality", "guard", "toast", "outfitEditor", "editorDraft", "stageSlot", "lastCheck", "outfitSlots", "lost",
           "charLooks", "useCharLook", "goTo", "close", "npcLook", "pickModel", "wearNow", "wornNow", "takeEdit"],
  "strings": ["Try the new Wardrobe (preview)",
              "An early look at the new 3D Wardrobe. It isn’t finished yet. Turn this off to go back to the Outfit editor you know.",
              "The new Wardrobe couldn’t load. Turn the preview off to use the Outfit editor.",
              "Try things on. Nothing changes in your save until you write it.", "Write to save",
              "Write this outfit to your save", "Keyboard shortcuts", "Looks", "Browse", "Wearing"]
}
```

## 15. Changelog

- Contract 1, wardrobe-base-157: first version.
- Contract 1, wdx-h-157 (lane H, additions only, nothing renamed or removed):
  - host: `outfitSlots(who)` (the Write sheet's slot list).
  - ctx: `layout()`, `setWho(who)` (lane G's request: no more clicking `data-wdx-who`); `t()` fills numbers before
    the lookup, so number templates ("Outfit {0}") are found (lane G's request; share.js's own fill-then-t still works);
    `announce()` translates and repeats.
  - the Share button emits `share:open` only (lane G's request), on the footer and on the phone's tab bar.
  - builder (lane E's requests): `host.stageSlot(who, slot, target, opts)` with `{allowUntested,
    acknowledgeUnverified}` (app.js sets them in the Outfit editor's draft first); actions `untested` and
    `acknowledge`; Outfit fields `allowUntested` and `acknowledgeUnverified`; `store.seed()`. A `toast` with `undo: true`
    gets the shell's Undo button, which calls `builder.undo()` as the bar's Undo does. `seed` joins the block in section 14
    when lane E merges (the base stub lacks it). `ctx.t` fills numbers first (D, E,
    F and G asked; done above).
  - looks (lane F's requests): randomise's `slots` are CATEGORIES keys (part words accepted); a modal `<dialog>` may
    sit in the module's own region (Compare); `viewer.showLook()` planned for the whole HD story look (section 6,
    viewer.js); the rail's icons mode is the Looks module's to draw (section 6, looks.js).
  - app.js opens a `#wdx=` link (lane G's request): Wardrobe > Outfit editor, preview on for the visit, the code's
    character (section 1).
  - events: `layout:change {layout}`; `quality:change` carries `hdplus`; `write:done` is owed once per
    `write:request`; a `toast` with `undo` is the shell's own.
  - index exports: `LAYOUTS`, `SHEETS`, `SHORTCUTS`, `QUALITY_CHOICES`, `layoutFor`, `statusCounts`.
  - DOM: the Looks and Browse regions sit in shell panels with the shell's headings, Wearing in `section.wdx-wearbox`
    (the builder's own head is its title);
    the shell's state attributes on `.wdx-shell`; more reserved `data-wdx-*` names (section 8).
  - HD+ (dev_scratch/research/wardrobe3d/04-hdplus-contract.md): app.js m3dManifest reads the tier only when
    `hdplus.format` is 'save-garage-hdplus/1': each `tiers()` answer gains `hdp` (the HD+ Src or null: characters'
    base and hair, garments, looks), and the parsed manifest gains `hdplus: {format, totals}` (null without it). The
    shell offers "Highest (HD+)" then; it is quality 'hd' plus `ctx.prefs` 'hdplus' true, so the store's QUALITIES and
    the page's quality3d levels stay as they are. Lane A: with quality 'hd' and hdplus on, prefer `src.hdp`, fall back
    to `hd`, then `web`, per piece; never start HD+ on a phone unless picked.
  - icons in ui/index.html: `i-undo`, `i-redo`, `i-keyboard`, `i-panel`, `i-flask`, `i-share`, `i-cube`.
  - browse (lane D's requests): `ctx.exports` (AUTO_FRAME and the other modules' constants, so browse drops its copy);
    `data.thumb()` sprite cells carry `sw`, `sh` (lane C to fill); the hover delay is Browse's alone (`viewer.preview`
    starts at once); `browse.LONG_PRESS` 380; `i-flask` and `i-cube` for Experimental and "No 3D"; ui/garmentsearch.js
    `fold()` strips every combining mark (Arabic letters with a hamza, Japanese voiced kana no longer split a word),
    a shared-file fix made by lane H.
  - words: dev_scratch/i18n/delta_158_wdx_h.py (68 texts, 12 languages).
  - the contract's checked strings: the base shell's placeholder line ("The new Wardrobe is being built...") is gone
    from the page; the footer's first line, Write to save, the Write sheet's title, Keyboard shortcuts and Wearing are
    checked instead.

- Contract 1, wdx-polish-157 (lane H's polish pass, additions only):
  - host: `lost(quality)` (the viewer no longer calls `window.SGQuality3D.lost` itself).
  - store: `seed()` joins section 14; the builder seeds after every read of the save's outfits, so the editor opens
    dressed as the save is (the strip, the avatar and Looks' "Wearing now" agree).
  - data: `info(who)`; `Item.m3d.hdp`; a Look's `gameOutfit`, which looks.js keeps and viewer.showLook reads (no more
    parsing `story:<id>`); app.js m3dManifest keeps the HD+ face hair as `hdpFace`.
  - viewer: `on`, `wear`, `showLook` join section 14; strand hair keeps under `HAIR_TRIS` per file.
  - builder: actions `untested`, `acknowledge`, Outfit fields `allowUntested`, `acknowledgeUnverified` (section 6 and
    7, unchanged); the selected piece's whole name under the strip.
  - lighting: the 4 extra moods are named here; the shell mounts lighting into the stage (`REGIONS.stage` is
    ['viewer', 'lighting']), its own mount on viewer:ready stays as a fallback.
  - index: `DEBUG_KEY` and the QA hook `window.__wdxDebug`; the phone's Wearing tab and sheet panel; the stage keeps
    30% of the phone's height.
  - words: dev_scratch/i18n/delta_158_wdx_polish.py.

- Contract 1, wdx-studio-157 (the studio pass, additions only): viewer.js's standing pose, "Arms out" switch, clothes
  inset, still picture and contact shadows; private file viewer-still.js and viewer-stances.js (the standing poses; since
  1.64.0 also shared by the editor's Body sliders 3D preview, slideranim-164); lighting.js's neutral
  mood as the studio (RIGS `studio`, `tone`); ui/viewer3d.js's Viewer `setStance`, `studioEnv`, `drawHook`, and
  `changedAt` (set by `render()`). Words: dev_scratch/i18n/delta_158_wdx_studio.py.

- Contract 1, wdx-hair-157 (the hair pass, additions only): viewer-hair.js's strand order, level of detail (`LOD`,
  `LIVE_SEGS`, `lodShare`, `hairLod`, set on every copy by viewer-look.js `patchTree({lod})`) and per-strand coverage;
  research in dev_scratch/research/wardrobe3d/07-hair.md. No new words.

- Contract 1, outfitsearch-157 (additions only): browse.js shows the whole looks a search names (story looks and the
  game's ready-made outfits, by name: `lookHits`, `LOOKS_SHOWN`) above the pieces, read with `looks.list('story')` and
  worn with `looks.wear`. No new event. Words: dev_scratch/i18n/delta_157_outfitsearch.py.

- Contract 1, wardrobeux-157 (the owner's layout pass, additions only): host `charLooks()`, `useCharLook(who, id)`,
  `goTo(place, who)` and the Characters sheet ("Play as another character": the bar's button, the Looks card); the
  splitter beside Browse (`ctx.prefs` 'browseW'); wider default columns from the editor's width (container units) and a
  taller main row; Browse's categories always on view (a list beside the pieces, or wrapping chips that scroll away),
  kinds wrapping, the picked category lit with the accent colour (the hovered picked chip no longer loses its words),
  tile names on two lines; the Wearing strip lower (a piece with ways of wearing is wider instead of taller); app.js
  nw3Reveal keeps the bar under the page's sticky section bar; ui/app.js clPromo, the same entry at the top of Clothing &
  style and the Barber. `SHORTCUTS` gains "[  ]" (Change its colour), the hint line's keys where it isn't drawn. Lanes D
  and E's files were edited in this pass (browse.js/css, builder.css). Words: dev_scratch/i18n/delta_157_wardrobeux.py.

- Contract 1, favpieces-158 (favourite pieces, Discord feature thread 1580873289234911302; additions only): looks
  `favourites(kind = 'item', who)` (the character's favourite pieces, newest first; 'look': the favourite looks' ids);
  `favourite(kind, id, on, who)` and `isFavourite(kind, id, who)` take the character (the current one by default; a piece
  both can wear is favoured per character). The stored item is `{id, who, at}` in `sg-wdx-favs` (v 1), the same record
  the classic Outfit editor's hearts use through ui/favpieces.js (window.SGFavPieces, also the favourites file:
  exportText, importText). `item:fav` may carry `who` and `from` (the module that already kept it; looks.js ignores
  its own), and is emitted by builder (the heart on a Wearing chip and on the selected piece) and by looks (the rail's
  pieces, an import with `id` ''), so every heart and Browse's Favourites chip (the browse slice's `fav`) stay in step.
  Words: dev_scratch/i18n/delta_158_favpieces.py.
- Contract 1, wdxpolish-160 (the look-and-feel pass, CSS and one span; no API, event or text changes): two class
  names two lanes share are kept apart by scope: viewer.css's Preview mark is `.wdx-view > .wdx-pill` (Browse's tile
  pills are `.wdx-pill` too) and builder.css's switch rows are `.wdx-exp .wdx-sw` (Browse's colour dots are `.wdx-sw`).
  The stage row's height (`--wdx-main-h`) leaves room for the page's sticky section bar and the preview switch, so the
  stage ends above the sticky footer in the first view. The icons rail (section 6, looks.js) is drawn: each section
  head carries its icon (`.wdx-lk-si`, shown only under 120 px), the actions are round icon buttons, a section lists
  pictures only; while a Looks form is open the shell gives the rail its full width. Dialogs (Write, shortcuts,
  Characters, Share, Compare) use the page's dialog radius, backdrop and title size; tints of risk and accent colours
  are mixed from the tokens so the colour-vision sets reach them.
- Contract 1, editpremade-160 (Discord 1581164989178187916: edit a saved ready-made outfit such as SWAT; additions
  only): host `takeEdit()`. index.js asks it at mount and after each `update()`, and loads the outfit it answers as
  the draft in its own outfit slot (builder `load`, one undo step), so Write to save picks that slot. No event, module
  export or text changes in the editor.
- Contract 1, npcdress-160 (the owner: dress the NPC swap models in both wardrobes; additions only): host `npcLook(who)`,
  `pickModel(who, id)`, `wearNow(who, kits)`, `wornNow(who)`, and `nowId` in `charLooks()`. The shell draws "Dressing
  Lucia as Mandy" in the bar (`data-wdx-npc-tag`, not on tablets and phones) and at the top of Looks with the model
  picker (`data-wdx-npc`, `data-wdx-model`: the own look and NPC swap's looks; Experimental, not tested on a PS5 yet)
  and the clothing note; the Write sheet gains Wear it now for an NPC look (`data-wdx-wear-now`, `-wear-undo`). The 3D
  view keeps the player's own model: the assets have no models of the game's other people (manifest `characters` holds
  lucia and jason only). Words: dev_scratch/i18n/delta_160_npcdress.py.

- Contract 1, wdxnext-160 (the default-readiness pass and the players' feedback, additions only):
  - Wearing strip (builder): one low row of chips (about 56 px: picture, name, status, way of wearing, pinned and hidden
    marks, a pointer's take-off cross). Favourite, hide, keep and take off, and how it's worn, moved into the selected
    piece's details under the strip (Esc closes them). "Problems and options" and the comparison's lists fold under
    buttons in the strip's head. The strip is one Tab stop (roving tabindex; arrows, Home, End, Delete). A piece with no
    name says "Piece (no name yet)" and a way of wearing with no name "Style n"; codes only in the details or a tooltip.
  - Shell: the Wearing strip sticks just above the sticky footer (`--wdx-foot-h`, measured), and the stage row leaves
    room for it in the first view (`--wdx-main-h` 100dvh minus 28.5rem). Skip links ("Skip to": Looks, 3D view, Browse,
    Wearing) are the editor's first Tab stop; F6 and Shift+F6 move between the areas (`AREAS`). Any element with
    `data-wdx-rove` (reserved; a module names its group) keeps one of its buttons in the Tab order and moves with the
    arrows, Home and End (the camera presets and tools, lighting's rail, Browse's categories, kinds and views, Looks'
    actions and lists). Quick mode (`ctx.prefs` 'quick', the bar's switch, `data-wdx-quick` on `.wdx-shell`): no 3D
    view, Browse in the stage's place. "Back to the classic editor" in the bar calls `host.close()`.
  - viewer: `prefetch(ids)` (the web files' bytes of the tiles on view, lowest priority, PREFETCH_MAX), `pause(on)`
    (Quick mode: no view, no loads; `dress()` keeps the list), `stats()` gains `pieces`, `loading`, `paused`, `camera`.
    A take-off left from an older `dress()` removes only what nobody wants now (`stillGone`; the 1.59 stale take-off),
    each `dress()` counts its own progress, a previewed piece put on keeps its preview until the piece is drawn, and a
    small spinner shows after `BUSY_DELAY` while pieces load (the outfit stays drawn as it was).
  - browse: a tile of a worn piece takes it off (`item:try` with `off`; Delete too); a change of what is worn redraws
    the tiles' marks without making their pictures again; the tiles on view are fetched ahead; PREVIEW_DELAY 350.
  - Words: dev_scratch/i18n/delta_160_wdxnext.py.

- Contract 1, wardroberedo-162 (the owner: "cluttered and overwhelming", and Lucia and Jason "stiff"; done as lane H
  across lanes A, B, E and H; no API removed, nothing the editor writes changed):
  - Layout: the Looks rail column is gone. One side panel beside the stage (`div.wdx-side#wdx-side`, `data-wdx-side`)
    holds Browse and Looks behind two tabs (`role="tab"`, `data-wdx-side-tab`, the store's `ui.panel` picks one; the
    phone keeps its tab bar and sheet, the side panel's parts joining the editor's grid with `display: contents`). The
    Wearing strip and the footer are one dock (grid areas `wear foot` side by side on desktop and compact, stacked on a
    tablet): the status pills, Share and Write to save (the one primary action) at the strip's end; the footer's
    "n pieces on." only speaks while nothing is on (`data-wdx-empty` on `.wdx-sum`). Under 1024 px the side panel is the
    drawer (`data-wdx-drawer-toggle` controls `#wdx-side`). `ui.rail` is 'open' (phone 'closed'): Looks is drawn whole.
  - Bar: who you dress, Play as another character, Undo and Redo, and one More menu (`data-wdx-more`, its panel
    `data-wdx-more-p`): 3D quality, Quick mode (a switch), Keyboard shortcuts, Back to the classic editor, and on a phone
    Play as another character. While Quick mode is on the bar shows it (`.wdx-quick-on`, also `button[data-wdx-quick]`).
    The rail toggle and the Looks card ("Play as another character" with the faces) are gone; the NPC model picker
    (`data-wdx-npc`, `data-wdx-model`) moved into the Characters sheet.
  - Stage (lanes A and B): lighting's four keys are two buttons at the top inline-start corner, Lighting
    (`data-wdx-lt-main`, its panel with three tabs, `data-wdx-lt-open` = mood, backdrop, lights) and Photo mode; the
    camera bar is one dock at the floor: Camera presets (`data-wdx-cam-menu`, the seven presets with their keys and turn
    and zoom in `data-wdx-cam-pop`), then Turntable, Idle animation (`data-wdx-idle`), Arms out and Reset view. The
    stage is one of the page's night places on the light theme (ui/appearance.css), so its tools read on the dark booth.
  - Idle animation (lane A, viewer-idle.js; since 1.64.0 also shared by the editor's Body sliders 3D preview,
    slideranim-164): breathing, a weight shift (the thighs turn back, so the feet
    stay planted), the head and arms moving a little, built over the standing pose; skinned clothes follow their bones,
    grafted bones turn as the body's, strand hair and loose pieces follow their bone. No blink: the export's eyelids
    are not rigged. On by default (`ctx.prefs` 'idle'; off by default on a software graphics driver), off with
    prefers-reduced-motion and Arms out, held while the camera moves, frozen while the tab is hidden or the stage is off
    the screen. viewer gains `holdPose(on)` (the still pose meanwhile, counted; renderTo, lighting.capture and Photo
    mode use it) and `idle(on)`; `stats().idle`. `ctx.prefs` 'idleFps' fixes its frame rate (tests, slow machines).
  - icons in ui/index.html: `i-wind`, `i-camera`, `i-dots`. Words: dev_scratch/i18n/delta_162_wardroberedo.py (2 texts).

- Contract 1, wdxui-161 (the owner's look-and-feel refactor, done as lane H; styling and one markup change, no API,
  event, data hook or text changes): one depth ladder for the editor (shell.css `--wdx-booth`, `--wdx-cut`,
  `--wdx-raise`, `--wdx-ctl`, `--wdx-title`). Looks and Browse lose their own boxes and sit on the page's card; the
  stage is the booth cut into it (lit from above, the character's tube along its top edge, lit again on a change of
  who, the loading scanner on it); the Wearing strip is a tray cut into the card with its chips raised (no coloured
  side bars: a piece that needs a look is tinted and keeps its word and icon). Panel titles, the Wearing title and the
  character names use the display face. The bar's Lucia and Jason buttons carry the page's avatar art in the tube ring
  (index.js shellHtml: an `<img alt="">` inside `.wdx-tube`, the button's name unchanged). A picked chip and the camera
  preset in use are a lit key (light face, dark words); the camera presets and tools and lighting's rail are square
  keys in dark tracks. `.wdx-stage` is a size container (`wdx-booth`): on a booth under 380 px lighting's rail folds
  into a two by two square. Browse is 38% of the editor by default (at least 440 px, so its category list stays
  beside the pieces), the Looks rail 208 to 264 px, the stage row `100dvh - 27.75rem`. On a phone the bar takes two
  rows (Quick mode as its icon, its words for screen readers). Lanes A, B, D, E and F's stylesheets were edited in
  this pass (viewer.css styling only). No new words.

## 16. Switch-over plan (later; not done in the preview)

When every lane is in and the preview has had a release of real use, the new editor becomes the Outfit editor. In
order, each step its own commit, the suite green after each:

1. Readiness: tools/wardrobe_steady.py (or lane I's tests/ui/wardrobe3d) passes against the new editor; the engine
   tests named in 02-audit.md 4.2 pass untouched; no console errors with the switch on at 1280 and 390 x 844, in
   English and Arabic; Write to save checked on a PS5 save (outfit written, worn in game, kept after a game save).
2. Default on, switch kept: `nw3On()` answers true when `sg-wdx-preview` is unset ('0' still turns it off), the switch
   reads "Use the classic Outfit editor" (inverted, same key). One release like this, so anyone stuck can go back.
3. Saved outfits: its sub-tab mounts the same editor with `ui.panel` 'looks' and the Looks rail on "In this save"
   (a host member `start: {panel, source}` added to the contract first), instead of ofMain's cards. Saved outfits'
   staging (ofSetDraft, ofSlotPlan) stays the engine path; Looks reaches it through new host members, documented
   here first.
4. Remove the switch and the classic view: nw3Switch, the `sg-wdx-preview` key (read once more to clear it), oeMain's
   layout, w3ePicker/w3eHtml, the W3/W3E stage (w3d*/w3e* rendering, w3dMount) and their CSS blocks. Keep the oe*
   engine paths (oeLoad, oeSet, oeAutoCheck, oeGate, oeEdit, the draft shapes), ofSlotPlan, wdEstimate and the m3d*
   loader, which the Garage and Teleport share. Rewrite the UI tests that pin the removed text (02-audit.md 4.2 lists
   them) against the new editor in the same commit.
5. Rename `nw3*` in app.js to `wdx*` and drop "(preview)" words; the delta files' old keys stay (unused keys are
   harmless). Bump CONTRACT_VERSION only if a module API changes in the move.
6. Release notes: the new Wardrobe as the Outfit editor, how to find the classic one during step 2, and the PxrpXO
   thanks at the bottom as usual.

// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The one curated "tested on a console" status map behind Save Garage's in-app tested badges (1.56.0).
// Single source of truth: dev_scratch/research/tested-matrix.md and the README's tested/untested wording. Keep the
// statuses here, not scattered through ui/app.js, and add to the map as confirmations come in. A badge is shown from
// this map in the top-level edit-section headers; ui/app.js reads it through window.SGTested.badge(key).
//
// A status is one of:
//   'ps5'      Tested on PS5               a named tester or the owner confirmed it working in game on a PS5
//   'xbox'     Tested on Xbox              the same, on an Xbox
//   'both'     Tested on PS5 and Xbox      confirmed on both
//   'untested' Not tested yet              the conservative default for anything not confirmed either way
//   'crashes'  Known to crash              a reproducible crash with evidence, where the README does not call it tested
//   'maycrash' May crash, see the warning  the README calls it tested but the matrix now has crash reports: a neutral
//              note so the README is not silently overridden. The detailed crash warning is crashwarn-156's job, not
//              this badge's; this is only the short status.
(function (root) {
  'use strict';
  // status -> [.risk colour class, road-sign kind, English label (translated at render by ui/i18n.js)]
  var LABELS = {
    ps5: ['tested', 'tested', 'Tested on PS5'],
    xbox: ['tested', 'tested', 'Tested on Xbox'],
    both: ['tested', 'tested', 'Tested on PS5 and Xbox'],
    untested: ['caution', 'caution', 'Not tested yet'],
    crashes: ['danger', 'danger', 'Known to crash'],
    maycrash: ['caution', 'caution', 'May crash, see the warning'],
  };
  // feature / section key -> status, derived from the matrix. The first group is surfaced in ui/app.js headers.
  var MAP = {
    // top-level edit sections (each shows its badge in its section header)
    money: 'both',          // bank, savings, stats: PS5 owner 30 Nov/1 Dec; Xbox money, BuckMe, stats: NeoK182, LotteWS
    guns: 'ps5',            // add guns, weapon variants, ammo: owner 27 Nov. Xbox gun writes not confirmed (sticky bombs failed)
    completion: 'both',     // 100% owner 1 Dec (PS5); Xbox Series S perrytheplatypus7610 (1.55.0, 4,600+ edits in one
                            // upload): collectible cards, drone challenges and several achievements unlocked on load,
                            // plus the 1010 x Grotti collab (NeoK182, jays8043, Bruh Momentum, noble_tiger_08671)
    world: 'ps5',           // health, armour, time of day, map reveal, four bars: README World row, owner. Xbox skills
                            // and special meter: one Series S tester only (perrytheplatypus7610), so not flipped yet
    wardrobe: 'untested',   // core clothing and saved outfits are PS5-tested, but most of the section is experimental
    garage: 'untested',     // adding a car with a donor is PS5-tested, but calling an added car is the weak point
    // transfer sections (kept here for the owner; not surfaced on an edit header)
    sendback: 'ps5',        // send-back on 01000000 consoles: #7 ImNotTom, NandoWalker
    xboxcloud: 'xbox',      // Xbox cloud download and send-back on Windows: LotteWS, NeoK182, jays8043, mezy; also
                            // Windows 11 ARM64 end-to-end (#187, ultrasliver259-ux) and a Series S end-to-end run of
                            // 4,600+ edits (perrytheplatypus7610)
    xboxPlace: 'xbox',      // Xbox cloud saves > Open a save from this computer (place, 1.52.0): a heavily edited PS5
                            // save put in an Xbox slot loaded fine on a stock Xbox with its 100% story, body changes,
                            // outfits and the Vicki look (GitHub #385, a player, 1.59.5). The note stays Experimental
    // feature-level crash flags, curated for specific cards as the owner wires them in. crashwarn-156 writes the
    // detailed warning; this map only holds the short status.
    marshall: 'maycrash',       // '20 Marshall: README Vehicles lists it tested, but 3 spawn-crash reports on 8 Dec
    calledCar: 'maycrash',      // calling an added car: crashes intermittently (machinecuz, ttteo, 0gk, rr.l4, drkush1738)
    policeLambo: 'crashes',     // Police Lamborghini / Sovereign 107 police / police riot: crash on spawn (zpd3, rolm)
    scooterAircraft: 'crashes', // LAZER, Buzzard, jets, heli, APC under ScooterBrothers: crash on call (flag 4)
    pulsebike: 'crashes',       // PR #192, crash on spawn, PR paused (xey1337 8 Dec)
    // feature-level tested flags, shown on a card of their own
    bodySliders: 'ps5',         // Body sliders (PR #332, their own Edit section from 1.62.0): Hasta187 (GitHub #312) and
                                // MartinXJason (GitHub #202, Jason's back and arms much bigger, no problems) on PS5.
                                // Still Experimental on the card; not tested on an Xbox yet
  };
  function sign(kind) { return '<svg aria-hidden="true"><use href="#i-sign-' + kind + '"/></svg>'; }
  // the badge for a status, in the same markup and styles as ui/app.js riskTag()
  function badgeByStatus(st) {
    var e = LABELS[st];
    if (!e) return '';
    return '<span class="risk ' + e[0] + ' tested-badge">' + sign(e[1]) + e[2] + '</span>';
  }
  // the curated status for a key; the default for anything not in the map is "not tested yet"
  function status(key) { return Object.prototype.hasOwnProperty.call(MAP, key) ? MAP[key] : 'untested'; }
  // the badge for a key; a key that is not in the map gets no badge (so a stray call adds nothing)
  function badge(key) { return Object.prototype.hasOwnProperty.call(MAP, key) ? badgeByStatus(MAP[key]) : ''; }
  // the English label for a status (for tests and tooling)
  function label(st) { return LABELS[st] ? LABELS[st][2] : ''; }
  root.SGTested = Object.freeze({ MAP: MAP, LABELS: LABELS, status: status, badge: badge, badgeByStatus: badgeByStatus, label: label });
})(typeof window !== 'undefined' ? window : globalThis);

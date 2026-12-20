#!/usr/bin/env python3
"""Generate engine/gunvariants.py (weapon variants/finishes, extra parts, more gun recipes, discovered list) from
decrypted story saves. Reads the saves only (never runs anything from them); writes hashes only, nothing about the
account. Usage:

    python3 scripts/gen_gunvariants.py [--out engine/gunvariants.py] SARC0000 [SARC0000 ...]

Pass the decrypted SARC0000 file of every game-written save you have (the "all weapons discovered" reference saves and
ordinary ones). What is read, per character inventory (Lucia 0, Jason 1), for every weapon row under its weapon container:
  * the kit rows under the weapon: a kit that has parts under it is the gun's default kit (weaponkit_<gun>_001), a kit
    with nothing under it is a variant (finish) of the gun, every one with the gun's single kit slot;
  * the parts under the default kit: the mods the character owns for that gun, with their slots;
  * the type-5 compendium list (weapons and variants the game lists as discovered).
Then:
  RECIPES   guns Save Garage has no recipe for yet: a gun seen with a default kit and a name-checked set of default parts
            (the kit and parts are the ones the game writes: every slot's _regular_01 part), else the shape the game
            writes for a story-given gun (the gun plus one equipped finish, no parts), else the bare weapon row.
  VARIANTS  gun -> (kit slot, finishes seen under that gun in a save).
  NAMED_VARIANTS  the finishes the game names (compendium.CANDIDATES) that no save shows yet, with the gun they belong to
            (longest gun name that starts the finish's name; only kept when the gun's kit slot is known).
  EXTRA_MODS  gun -> (default kit, ((mod, slot), ...)): parts owned in any save beyond the default ones.
  DISCOVERED  every hash of the weapons list of the compendium in the saves.
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'engine'))
import compendium           # noqa: E402
import featurelib as fl     # noqa: E402
import gundata              # noqa: E402
import guns                 # noqa: E402
import itemnames            # noqa: E402
import money                # noqa: E402
import statnames            # noqa: E402

J = money.joaat
M32 = 0xffffffff
NAME = {J(n): n for n in list(itemnames.ITEM_NAMES) + list(itemnames.SLOT_NAMES) + list(statnames.QUALIFIER_NAMES)}
SKIP_SPEC = ('weaponspec_unarmed', 'weaponspec_sports_', 'weaponspec_tool_', 'weaponspec_arcade', '_arcade_', 'weaponspec_thrown_item')
OWNED_SLOTS = {J('slotid_owned_weapons_0'), 0xb0d77466}   # the character's own; 0xb0d77466 = carried elsewhere (trunk)
REGULAR = '_regular_01'


def rows_of(inv):
    out = []
    for li, L in enumerate(guns.LISTS, 1):
        o = inv[L]
        col = lambda k: (o[k].get('$data') or []) if isinstance(o[k], dict) else o[k]
        gg, pp, ii, ss = col(guns.G), col(guns.P), col(guns.I), col(guns.S)
        qq, ff = (col(guns.Q), col(guns.F)) if li == 1 else (None, None)
        for k in range(len(gg)):
            out.append({'list': li, 'pos': k, 'guid': gg[k], 'parent': pp[k], 'item': ii[k] & M32, 'slot': ss[k] & M32,
                        'eq': bool(ff[k]) if ff else None})
    pg = (inv[money.K_PARENTS].get('$data') or [])
    for r in out:
        r['pg'] = pg[r['parent']]
    return out


def read_save(path):
    s = fl.Save(open(path, 'rb').read())
    p = fl.payload(s.text(money.SEC_INV), money.SEC_INV)
    invs = p[guns.K_INVS]
    insts = []
    for n in (0, 1):
        R = rows_of(invs[n])
        by = collections.defaultdict(list)
        for r in R:
            by[r['pg']].append(r)
        cont = [r for r in R if r['list'] == 1 and r['item'] == guns.CONTAINER]
        if len(cont) != 1:
            continue
        for w in R:
            if w['list'] == 3 and w['pg'] == cont[0]['guid'] and w['slot'] in OWNED_SLOTS:
                kits = []
                for c in by.get(w['guid'], []):
                    if c['list'] != 1:
                        continue
                    kids = [(m['item'], m['slot']) for m in by.get(c['guid'], []) if m['list'] == 1]
                    kits.append({'kit': c['item'], 'slot': c['slot'], 'eq': c['eq'], 'mods': kids})
                insts.append({'spec': w['item'], 'kits': kits})
    comp = [h for h, _ in compendium._lists(s.text(compendium.SEC)).get(compendium.T_WEAPONS, [])]
    return insts, comp


def tup(items):
    return '(%s)' % ''.join('0x%08x, ' % x for x in items).rstrip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('saves', nargs='+')
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'engine', 'gunvariants.py'))
    a = ap.parse_args()
    insts, discovered = [], set()
    for path in a.saves:
        i, c = read_save(path)
        insts += i
        discovered |= set(c)
    specs = {}
    for it in insts:
        n = NAME.get(it['spec'])
        if n and n.startswith('weaponspec_') and not any(x in n for x in SKIP_SPEC):
            specs.setdefault(it['spec'], []).append(it)
    base, kitslot, variants, eq_first = {}, {}, collections.defaultdict(set), collections.defaultdict(collections.Counter)
    mods = collections.defaultdict(lambda: collections.defaultdict(list))        # spec -> kit -> per-instance parts
    for sp, its in specs.items():
        slots = set()
        for it in its:
            for k in it['kits']:
                slots.add(k['slot'])
                if k['mods']:
                    base.setdefault(sp, collections.Counter())[k['kit']] += 1
                    mods[sp][k['kit']].append(k['mods'])
        if len(slots) > 1:
            raise SystemExit('%s has more than one kit slot' % NAME[sp])
        if slots:
            kitslot[sp] = next(iter(slots))
    default_kits = set(k for c in base.values() for k in c) | {J(k) for k, v in gundata.ALL_RECIPES.items() if v[0] and isinstance(v[0], str) for k in [v[0]]}
    default_kits |= {v[0] for v in gundata.ALL_RECIPES.values() if isinstance(v[0], int)}
    for sp, its in specs.items():
        for it in its:
            has_base = any(k['mods'] for k in it['kits'])
            for k in it['kits']:
                nm = NAME.get(k['kit'], '')
                if k['mods'] or nm.endswith('_001') or k['kit'] in default_kits:
                    continue
                variants[sp].add(k['kit'])
                if not has_base and k['eq']:
                    eq_first[sp][k['kit']] += 1
    # --- recipes for guns without one
    known = set(gundata.ALL_RECIPES)
    recipes = {}
    for sp in sorted(specs, key=lambda h: NAME[h]):
        n = NAME[sp]
        if n in known:
            continue
        if sp in base:
            kit = base[sp].most_common(1)[0][0]
            inst = mods[sp][kit]
            ks = NAME.get(kit, '')
            # name-checked default parts: the slot's _regular_01 part, and only slots that have one (attachments don't)
            keep = []
            for slot in dict.fromkeys(s for ms in inst for _, s in ms):
                reg = [m for ms in inst for m, s in ms if s == slot and NAME.get(m, '').endswith(REGULAR)]
                if reg:
                    keep.append((reg[0], slot))
            unresolved = [x for x in keep if x[0] not in NAME]
            if ks.endswith('_001') and keep and len(inst) >= 2 and not unresolved:
                recipes[n] = (kit, kitslot[sp], tuple(keep))
                continue
            if len(inst) >= 2 and not variants.get(sp):
                # a gun whose parts aren't all named: the parts every save agrees on (a slot in at least 80% of the
                # saves, the part first in that slot most often); the same rule gives back all 12 verified recipes
                cnt, first = collections.Counter(), collections.defaultdict(collections.Counter)
                order = []
                for ms in inst:
                    got = set()
                    for m, s in ms:
                        if s not in got:
                            got.add(s)
                            cnt[s] += 1
                            first[s][m] += 1
                            if s not in order:
                                order.append(s)
                recipes[n] = (kit, kitslot[sp], tuple((first[s].most_common(1)[0][0], s) for s in order if cnt[s] >= 0.8 * len(inst)))
                continue
        if variants.get(sp):
            pick = (eq_first[sp].most_common(1) or [(sorted(variants[sp])[0], 0)])[0][0]
            recipes[n] = (pick, kitslot[sp], ())
        elif sp not in base:
            recipes[n] = (None, None, ())
    # --- variants by gun
    out_var = {sp: (kitslot[sp], tuple(sorted(variants[sp]))) for sp in sorted(variants) if variants[sp]}
    # --- named finishes no save shows
    seen_kits = {k for _, (_, ks) in out_var.items() for k in ks}
    guns_by_prefix = {}
    for sp in specs:
        n = NAME[sp][len('weaponspec_'):]
        guns_by_prefix[n[:-len('_default')] if n.endswith('_default') else n] = sp
    named = collections.defaultdict(list)
    for c in compendium.CANDIDATES[compendium.T_WEAPONS]:
        n = c['name']
        if not n or not n.startswith('weaponkit_') or n.endswith('_001') or c['hash'] in seen_kits or c['hash'] in default_kits:
            continue
        body = n[len('weaponkit_'):]
        hits = [p for p in guns_by_prefix if body.startswith(p + '_')]
        if not hits:
            continue
        sp = guns_by_prefix[max(hits, key=len)]
        if sp in kitslot:
            named[sp].append(c['hash'])
    # --- extra parts beyond the default ones
    defaults = {}
    for n, (kit, ks, ms) in list(gundata.ALL_RECIPES.items()) + list(recipes.items()):
        if kit is not None:
            defaults[J(n)] = (J(kit) if isinstance(kit, str) else kit, {(J(m) if isinstance(m, str) else m) for m, _ in ms})
    extra = {}
    for sp, kits in mods.items():
        if sp not in defaults or defaults[sp][0] not in kits:
            continue
        kit, dmods = defaults[sp]
        seen, order = set(), []
        for ms in kits[kit]:
            for m, s in ms:
                if m not in dmods and m not in seen:
                    seen.add(m)
                    order.append((m, s))
        if order:
            extra[sp] = (kit, tuple(sorted(order)))
    # --- write
    L = ['"""Weapon variants (finishes), extra parts and more gun recipes for guns.py. Generated by scripts/gen_gunvariants.py from',
         'decrypted game saves; do not edit. Hashes only: no account data, no GUIDs.', '',
         'RECIPES: guns without a recipe in gundata, in gundata\'s shape (kit, kit slot, ((mod, slot), ...)): a default kit with',
         'its _regular_01 parts, or the shape the game writes for a story-given gun (one finish, no parts), or (None, None, ())',
         'for a bare weapon row. KIT_SLOT: gun hash -> the slot every kit of that gun sits in. VARIANTS: gun hash -> (kit slot, finishes seen under that gun in a save). NAMED_VARIANTS: finishes',
         'the game names that no save shows (same slot as the gun\'s other kits). EXTRA_MODS: gun hash -> (default kit, parts',
         'owned in some save beyond the default ones). DISCOVERED: the weapons the compendium listed as discovered in the saves.',
         'Not tested on a PS5 yet.', '"""', 'RECIPES = {']
    for n, (kit, ks, ms) in sorted(recipes.items()):
        if kit is None:
            L.append("    %r: (None, None, ())," % n)
            continue
        kn = lambda x: repr(NAME[x]) if x in NAME else '0x%08x' % x
        if not ms:
            L.append('    %r: (%s, %s, ()),' % (n, kn(kit), kn(ks)))
            continue
        L.append('    %r: (%s, %s, (' % (n, kn(kit), kn(ks)))
        for m, s in ms:
            L.append('        (%s, %s),' % (kn(m), kn(s)))
        L.append('    )),')
    L.append('}')
    L.append('KIT_SLOT = {')
    for sp, ks in sorted(kitslot.items()):
        L.append('    0x%08x: 0x%08x,   # %s' % (sp, ks, NAME[sp]))
    L.append('}')
    L.append('VARIANTS = {')
    for sp, (ks, kits) in sorted(out_var.items()):
        L.append('    0x%08x: (0x%08x, %s),   # %s' % (sp, ks, tup(kits), NAME[sp]))
    L.append('}')
    L.append('NAMED_VARIANTS = {')
    for sp, kits in sorted(named.items()):
        L.append('    0x%08x: %s,   # %s' % (sp, tup(sorted(kits)), NAME[sp]))
    L.append('}')
    L.append('EXTRA_MODS = {')
    for sp, (kit, ms) in sorted(extra.items()):
        L.append('    0x%08x: (0x%08x, (' % (sp, kit))
        for m, s in ms:
            L.append('        (0x%08x, 0x%08x),' % (m, s))
        L.append('    )),   # %s' % NAME[sp])
    L.append('}')
    L.append('DISCOVERED = frozenset((')
    ds = sorted(discovered)
    for i in range(0, len(ds), 8):
        L.append('    ' + ', '.join('0x%08x' % x for x in ds[i:i + 8]) + ',')
    L.append('))')
    with open(a.out, 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('recipes', len(recipes), 'variants', sum(len(v[1]) for v in out_var.values()), 'guns', len(out_var),
          'named variants', sum(len(v) for v in named.values()), 'extra mods', sum(len(v[1]) for v in extra.values()), 'discovered', len(ds))
    for n, r in sorted(recipes.items()):
        print('  recipe', n, 'bare' if r[0] is None else ('kit+%d parts' % len(r[2])))


if __name__ == '__main__':
    main()

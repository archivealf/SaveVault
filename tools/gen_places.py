# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds the map's places (ui/map/places.json and ui/map/places-vehicles.json) from a snapshot of GTAVIMap's data.

    python3 -I tools/gen_places.py [--raw DIR] [--out DIR] [--fetched YYYY-MM-DD]

--raw (default /home/helm/sandbox/gtavimap-data/raw) holds GTAVIMap's files as fetched from
https://jeanropke.github.io/GTAVIMap/: data/datasets.json, data/gtavi/*.json and locales_en.json. GTAVIMap's terms
("Use of data and source code" on the site): "You may reuse the data collected by GTAVIMap, subject to the rights of
the game's owners. Reusing or redistributing the site's original source code requires the author's permission." Only
the data is used here (positions, categories, names, descriptions and hints); none of its code, styling, icons, map
pictures or screenshots. Wherever the places are shown: "Map data: GTAVIMap by jeanropke", linked.

Save Garage's own grouping, category ids, icons and colours are made here (GROUPS, RULES); the vehicle spawn lists go
to their own file (places-vehicles.json), loaded only when one of them is shown. Markers GTAVIMap hides are left out.

THE FORMAT ('sg-places/1', JSON):
  format, source {name, author, url, fetched, terms}, groups [{id, name, cats: [cat id]}],
  cats [{id, name, group, icon, color, desc?, collect (a collectible), track? (what the save knows), n}],
  pts {cat id: {p: [x, y, z, ...] (whole metres, world x east, y north, z up, as in a save), id: [place id],
        t: {i: name}, s: {i: subtitle}, h: {i: hint or note}, c: {i: door code}, k: {i: the save's key}}}
  A place id is base 36 of FNV-1a 32 of GTAVIMap's marker key: stable while GTAVIMap keeps the key, used in links.
  track: 'hoops' (k: hoop number 0..99, engine/hoops.py), 'doubloons' (k: 1..99, golddoubloonlocation%03d),
  'stunts' (k: the stunt's hash, hex, engine/completiondata.py). Only markers whose GTAVIMap key carries the very hash
  the save uses get a k: nothing is matched by number or by position. A stunt jump's marker key has no hash, but its
  challenge's key does (checklist item stunt_challenge_<the jump's hash>, 1.58.0, GitHub #308); base jumps have none.
"""
import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'engine'))
import featurelib as fl            # noqa: E402  (joaat)
import completiondata as cd        # noqa: E402

SOURCE = {'name': 'GTAVIMap', 'author': 'jeanropke', 'url': 'https://jeanropke.github.io/GTAVIMap/',
          'terms': "You may reuse the data collected by GTAVIMap, subject to the rights of the game's owners. "
                   "Reusing or redistributing the site's original source code requires the author's permission."}

GROUPS = [
    ('collectibles', 'Collectibles'), ('cards', 'Collectible cards'), ('stunts', 'Stunts'), ('waink', 'WAiNK spots'),
    ('activities', 'Activities and sports'), ('crime', 'Missions and crime'), ('shops', 'Shops and food'),
    ('travel', 'Getting around'), ('encounters', 'Random encounters'), ('mysteries', 'Easter eggs and mysteries'),
]
VEHICLE_GROUP = ('spawns', 'Vehicle spawns')

# GTAVIMap category key (a regular expression) -> (our id or None to keep theirs, group, icon, colour, merged name)
RULES = [
    (r'native_cocaine_flamingos', 'flamingos', 'collectibles', 'bird', '#ff6fae', None),
    (r'native_doubloons', 'doubloons', 'collectibles', 'coin', '#f2c14e', None),
    (r'native_meteorites', 'meteorites', 'collectibles', 'meteor', '#c58cff', None),
    (r'native_luxury_watches', 'watches', 'collectibles', 'watch', '#e8d58a', None),
    (r'native_reading_collectibles', 'reading', 'collectibles', 'book', '#ffd464', None),
    (r'native_tattoo_magazines', 'tattoo-magazines', 'collectibles', 'book', '#e386b7', None),
    (r'native_style_magazines', 'style-magazines', 'collectibles', 'book', '#9eb6f4', None),
    (r'native_book_swaps', 'book-swaps', 'collectibles', 'book', '#7fd1b9', None),
    (r'native_1010_murals', 'murals', 'collectibles', 'paint', '#ff9a5a', None),
    (r'native_ahol_street_art', 'street-art', 'collectibles', 'paint', '#d0a070', None),
    (r'native_scoop_containers', 'scoops', 'collectibles', 'box', '#8fd0ff', None),
    (r'native_underwater_discoveries', 'underwater', 'collectibles', 'wave', '#39c6e0', None),
    (r'native_kentons_treasures', 'kenton', 'collectibles', 'chest', '#e0a83a', None),
    (r'native_unique_playlists', 'playlists', 'collectibles', 'music', '#b48cff', None),
    (r'native_meditations', 'meditations', 'collectibles', 'lotus', '#8fe3a8', None),
    (r'native_wyman_cars', 'wyman', 'collectibles', 'wrench', '#ff8a65', None),
    (r'native_cards_.*', 'cards', 'cards', 'card', '#ff5d73', 'Collectible cards'),
    (r'native_stunt_jumps', 'stunt-jumps', 'stunts', 'ramp', '#ffb347', None),
    (r'native_base_jumps', 'base-jumps', 'stunts', 'parachute', '#7ec8ff', None),
    (r'native_under_bridges', 'under-bridges', 'stunts', 'bridge', '#5fd3c6', None),
    (r'native_knife_flights', 'knife-flights', 'stunts', 'plane', '#a0b4ff', None),
    (r'native_waink_landmarks', 'landmarks', 'waink', 'camera', '#6fd6ff', None),
    (r'native_waink_curiosities', 'curiosities', 'waink', 'camera', '#ffcf6f', None),
    (r'native_waink_sculptures', 'sculptures', 'waink', 'camera', '#c9b8ff', None),
    (r'native_waink_peewees_billboards', 'billboards', 'waink', 'camera', '#ff9ec7', None),
    (r'native_waink_no_flusher_tags', 'no-flusher', 'waink', 'camera', '#9be37a', None),
    (r'native_world_basketball_hoops', 'hoops', 'activities', 'ball', '#ff8f3f', None),
    (r'native_world_pool_tables', 'pool', 'activities', 'cue', '#6fcf97', None),
    (r'native_golf_courses', 'golf', 'activities', 'flag', '#8fe08a', None),
    (r'native_minigolf_venues', 'minigolf', 'activities', 'flag', '#b5ec7f', None),
    (r'native_world_arcade_machines', 'arcade', 'activities', 'gamepad', '#c48cff', None),
    (r'native_fishing_hotspots', 'fishing', 'activities', 'fish', '#56c3f0', None),
    (r'native_region_shooting_ranges', 'shooting-ranges', 'activities', 'target', '#ff6b6b', None),
    (r'native_region_gyms', 'gyms', 'activities', 'dumbbell', '#ffa36b', None),
    (r'native_region_clubs', 'clubs', 'activities', 'music', '#e070ff', None),
    (r'racing_challenges|racing_introductions|native_racing_venue_.*|animal_crackers|hit_n_run_vc', 'races', 'activities', 'flag', '#ffd84d', 'Races'),
    (r'top_fun_drones', 'drone-races', 'activities', 'drone', '#7fe0ff', None),
    (r'criminals|additional_illegal_operations|native_operation_.*', 'operations', 'crime', 'skull', '#ff5a5a', 'Illegal operations'),
    (r'kitty_litter_labs', 'labs', 'crime', 'flask', '#d6ff6a', None),
    (r'kirk_effigy', 'effigies', 'crime', 'tree', '#a3d977', None),
    (r'contacts', 'contacts', 'crime', 'phone', '#7fb2ff', 'Contacts'),
    (r'native_keypad_safes', 'safes', 'crime', 'safe', '#c0c6d4', None),
    (r'keypad_doors', 'keypad-doors', 'crime', 'key', '#e7d27a', None),
    (r'big_banks', 'big-banks', 'crime', 'bank', '#f0c36d', 'Big banks'),
    (r'atm_towables', 'atm-towables', 'crime', 'cash', '#7ad49a', 'Towable ATMs'),
    (r'native_region_banks', 'banks', 'shops', 'bank', '#d9b66a', None),
    (r'native_world_atms', 'atms', 'shops', 'cash', '#6cc28a', None),
    (r'native_region_payday_loans', 'payday-loans', 'shops', 'cash', '#b9a46a', None),
    (r'native_region_pawn_shops', 'pawn-shops', 'shops', 'gem', '#c9a0ff', None),
    (r'native_(low|high)_end_jewelry_stores|native_jewelry_stores_unclassified', 'jewelry', 'shops', 'gem', '#9fe3ff', 'Jewelry stores'),
    (r'native_region_convenience_stores', 'convenience', 'shops', 'cart', '#7fd0a0', None),
    (r'native_region_liquor_stores', 'liquor', 'shops', 'bottle', '#d08a5a', None),
    (r'native_region_fast_food', 'fast-food', 'shops', 'food', '#ffb05a', None),
    (r'native_region_cafes_takeout', 'cafes', 'shops', 'cup', '#d6a77a', None),
    (r'native_region_bars|native_region_juice_bars', 'bars', 'shops', 'cup', '#e08ab0', 'Bars'),
    (r'native_region_street_food|native_region_food_kiosks', 'street-food', 'shops', 'food', '#ffd07a', 'Food trucks and kiosks'),
    (r'native_gun_stores', 'gun-stores', 'shops', 'target', '#ff7b7b', None),
    (r'native_hair_beauty', 'hair', 'shops', 'scissors', '#ff9ed2', None),
    (r'native_tattoos', 'tattoos', 'shops', 'pen', '#c08cff', None),
    (r'native_classified_.*|native_region_formal|native_region_souvenir_swimwear|native_region_thrift|native_shops', 'clothes', 'shops', 'shirt', '#8ab4ff', 'Clothes shops'),
    (r'native_region_electronics', 'electronics', 'shops', 'bolt', '#8fe0ff', None),
    (r'gas_stations', 'gas-stations', 'travel', 'fuel', '#ffcf5a', 'Gas stations'),
    (r'native_world_fuel_pumps', 'fuel-pumps', 'travel', 'fuel', '#d9b45a', None),
    (r'native_region_electric_chargers', 'chargers', 'travel', 'bolt', '#7fe0a0', None),
    (r'native_mod_shops', 'mod-shops', 'travel', 'wrench', '#ffa45a', None),
    (r'native_pay_n_spray', 'pay-n-spray', 'travel', 'spray', '#ff7fae', None),
    (r'native_region_car_washes', 'car-washes', 'travel', 'wave', '#7fc8ff', None),
    (r'purchasable_garages', 'garages-for-sale', 'travel', 'garage', '#9fd07f', 'Garages for sale'),
    (r'garages', 'garages', 'travel', 'garage', '#7fb27f', 'Garages'),
    (r'train_stations', 'trains', 'travel', 'train', '#b0b8ff', 'Train stations'),
    (r'ferry_terminals', 'ferries', 'travel', 'boat', '#7fd8ff', 'Ferry terminals'),
    (r'native_world_bus_stops', 'bus-stops', 'travel', 'bus', '#a8b0c0', None),
    (r'rental_vehicles', 'rentals', 'travel', 'key', '#ffd88a', 'Vehicle rentals'),
    (r'standout_vehicles|native_vehicle_spawns', 'standouts', 'travel', 'car', '#ff9f6b', 'Standout vehicles'),
    (r'randy_vehicles|moses_vehicles', 'contact-vehicles', 'travel', 'car', '#ffcf8a', "Randy's and Moses' vehicles"),
    (r'random_encounter_.*', 'encounters', 'encounters', 'alert', '#ffb86b', 'Random encounters'),
    (r'native_vice_city_portal|native_ufo_abduction|native_presidential_bunkers|native_crab_research_station|'
     r'native_skunk_ape_mystery|native_moreau_mysteries|grayson_ghost_cat|easter_eggs_.*', 'easter-eggs', 'mysteries', 'eye', '#b6ff8a', 'Easter eggs'),
]

DEFAULT_DESC = {'native_vehicle_spawn_note', 'native_card_fixture', 'native_style_magazines_area'}


def fnv36(s):
    h = 0x811c9dc5
    for b in s.encode('utf-8'):
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    n, out = h, ''
    while True:
        n, r = divmod(n, 36)
        out = '0123456789abcdefghijklmnopqrstuvwxyz'[r] + out
        if not n:
            return out


def tidy(t):
    t = (t or '').replace('—', ',').replace('–', '-').replace('  ', ' ').strip()
    return re.sub(r'\s+,', ',', t)


def track_of(cat, key, m=None):
    if cat == 'stunt-jumps':
        # a stunt jump's marker key carries no save hash, but its challenge does: checklist item
        # stunt_challenge_<the jump's hash> (130 of 130, each a different jump of completiondata.STUNT_JUMPS)
        hs = {int(i['key'][len('stunt_challenge_'):], 16) for c in (m or {}).get('checklist', []) for i in c.get('items', [])
              if re.fullmatch(r'stunt_challenge_[0-9a-f]{8}', i.get('key', ''))}
        hs &= JUMPS
        return '%08x' % hs.pop() if len(hs) == 1 else None
    tail = key.rsplit('_', 1)[-1]
    h = int(tail, 16) if re.fullmatch(r'[0-9a-f]{8}', tail) else None
    if h is None:
        return None
    if cat == 'hoops':
        n = HOOPS.get(h)
        return None if n is None else n
    if cat == 'doubloons':
        return DOUBLOONS.get(h)
    if cat in ('under-bridges', 'knife-flights'):
        return '%08x' % h if h in STUNTS else None
    return None


HOOPS = {fl.joaat('basketballhoop%d' % n): n for n in range(100)}
DOUBLOONS = {fl.joaat('golddoubloonlocation%03d' % n): n for n in range(1, 100)}
STUNTS = set(cd.BRIDGES_AND_KNIFE_FLIGHTS)
JUMPS = set(cd.STUNT_JUMPS)
TRACK = {'hoops': 'hoops', 'doubloons': 'doubloons', 'under-bridges': 'stunts', 'knife-flights': 'stunts', 'stunt-jumps': 'stunts'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', default='/home/helm/sandbox/gtavimap-data/raw')
    ap.add_argument('--out', default=os.path.join(HERE, '..', 'ui', 'map'))
    ap.add_argument('--fetched', default='2026-12-06')
    a = ap.parse_args()
    L = json.load(open(os.path.join(a.raw, 'locales_en.json'), encoding='utf-8'))
    tr = lambda k: L.get('base.' + k)                       # noqa: E731
    ds = json.load(open(os.path.join(a.raw, 'data', 'datasets.json'), encoding='utf-8'))
    cats, pts, vcats, vpts = {}, {}, {}, {}
    ids, used_rules, skipped = {}, set(), {}
    hidden = 0
    for d in ds['datasets']:
        for c in json.load(open(os.path.join(a.raw, d['path']), encoding='utf-8')):
            key, veh = c['key'], c['group'].startswith('native_vehicle_')
            if veh:
                cid = 'v-' + c['group'][len('native_vehicle_'):].replace('_', '-')
                gname = tidy(tr(c['group'] + '.name')) or cid
                cat = vcats.setdefault(cid, {'id': cid, 'name': gname, 'group': VEHICLE_GROUP[0], 'icon': veh_icon(cid),
                                             'color': '#a9b6cf', 'collect': False, 'n': 0})
                store, sub_default = vpts, tidy(tr(key + '.name'))
            else:
                rule = next((r for r in RULES if re.fullmatch(r[0], key)), None)
                if not rule:
                    skipped[key] = skipped.get(key, 0) + len(c['markers'])
                    continue
                used_rules.add(rule[0])
                cid, group, icon, color, merged = rule[1:]
                own = tidy(tr(key + '.name')) or key
                cat = cats.setdefault(cid, {'id': cid, 'name': merged or own, 'group': group, 'icon': icon, 'color': color,
                                            'collect': False, 'n': 0})
                if not merged and not cat.get('desc') and tidy(tr(key + '.desc')):
                    cat['desc'] = tidy(tr(key + '.desc'))
                if c.get('collectible'):
                    cat['collect'] = True
                if cid in TRACK:
                    cat['track'] = TRACK[cid]
                store = pts
                sub_default = own if merged else None
            P = store.setdefault(cid, {'p': [], 'id': [], 't': {}, 's': {}, 'h': {}, 'c': {}, 'k': {}})
            merged_or_veh = veh or bool(sub_default)
            cat_note = tidy(tr(key + '.marker_desc')) or (tidy(tr(key + '.desc')) if merged_or_veh else '')
            for m in c['markers']:
                if m.get('hidden'):
                    hidden += 1
                    continue
                pid = fnv36(m['key'])
                if pid in ids and ids[pid] != m['key']:
                    raise SystemExit('place id collision: %s %s' % (m['key'], ids[pid]))
                if pid in ids:
                    continue                                      # the same marker listed twice
                ids[pid] = m['key']
                i = len(P['id'])
                P['id'].append(pid)
                P['p'] += [round(m['x']), round(m['y']), round(m['z'])]
                name = tidy(tr(m['key'] + '.name'))
                if name:
                    P['t'][i] = name
                if sub_default and sub_default != name:
                    P['s'][i] = sub_default
                note = tidy(tr(m['key'] + '.desc')) or tidy(tr(m['key'] + '.hint'))
                dk = m.get('descriptionI18nKey') or d.get('defaultDescriptionI18nKey') or c.get('descriptionI18nKey')
                if not note and dk:
                    note = tidy(tr(dk + '.desc'))
                    if dk in DEFAULT_DESC and note:            # the same words on every marker: once, on the category
                        cat.setdefault('desc', note)
                        note = '' if cat['desc'] == note else note
                if not note and merged_or_veh and cat_note:
                    note = cat_note
                if note:
                    P['h'][i] = note
                if m.get('doorCode'):
                    P['c'][i] = str(m['doorCode'])
                if not veh:
                    k = track_of(cid, m['key'], m)
                    if k is not None:
                        P['k'][i] = k
                cat['n'] += 1
    unused = [r[0] for r in RULES if r[0] not in used_rules]
    if unused or skipped:
        raise SystemExit('rules out of step with the data: unused %s, unmatched %s' % (unused, skipped))
    for store in (pts, vpts):
        for P in store.values():
            for f in ('t', 's', 'h', 'c', 'k'):
                if not P[f]:
                    del P[f]
    for store, cs in ((pts, cats), (vpts, vcats)):
        for cid in [c for c in cs if not cs[c]['n']]:          # every marker of it hidden by GTAVIMap
            del cs[cid], store[cid]
    order = [g for g, _ in GROUPS]
    cl = sorted(cats.values(), key=lambda c: (order.index(c['group']), [r[1] for r in RULES].index(c['id'])))
    groups = [{'id': g, 'name': n, 'cats': [c['id'] for c in cl if c['group'] == g]} for g, n in GROUPS]
    vl = sorted(vcats.values(), key=lambda c: c['name'])
    src = dict(SOURCE, fetched=a.fetched)
    base = {'format': 'sg-places/1', 'note': 'Generated by tools/gen_places.py from GTAVIMap data. Do not edit.', 'source': src,
            'groups': groups + [{'id': VEHICLE_GROUP[0], 'name': VEHICLE_GROUP[1], 'cats': [c['id'] for c in vl], 'file': 'places-vehicles.json'}],
            'cats': cl + vl, 'pts': pts}
    veh = {'format': 'sg-places/1', 'note': base['note'], 'source': src, 'pts': vpts}
    os.makedirs(a.out, exist_ok=True)
    for name, obj in (('places.json', base), ('places-vehicles.json', veh)):
        with open(os.path.join(a.out, name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
            f.write('\n')
    tracked = {c['id']: len(pts[c['id']].get('k', {})) for c in cl if c.get('track')}
    for c in cl:
        if c.get('track') and not tracked[c['id']]:
            del c['track']
    print('places: %d categories, %d places; vehicle spawns: %d classes, %d places; %d hidden left out; tracked %s'
          % (len(cl), sum(c['n'] for c in cl), len(vl), sum(c['n'] for c in vl), hidden, tracked))
    for c in cl:
        print('  %-14s %-20s %5d%s' % (c['group'], c['id'], c['n'], ' (tracked %d)' % tracked[c['id']] if c['id'] in tracked else ''))


def veh_icon(cid):
    for k, v in (('boat', 'boat'), ('heli', 'heli'), ('plane', 'plane'), ('bicycle', 'bike'), ('motorbike', 'bike'),
                 ('quad', 'bike'), ('drone', 'drone'), ('truck', 'truck'), ('trailer', 'truck'), ('industrial', 'truck'),
                 ('bus', 'bus'), ('van', 'truck'), ('law', 'shield'), ('utility', 'truck')):
        if k in cid:
            return v
    return 'car'


if __name__ == '__main__':
    main()

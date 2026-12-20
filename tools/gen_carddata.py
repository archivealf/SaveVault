# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Writes engine/carddata.py, the 480 collectible cards as Save Garage needs them (1.55.0, GitHub #121): for each
InfiniteCollectibles card key, the card item the game gives for it, its team (the set it belongs to), its player and
the game's name for it.

    python3 -I tools/gen_carddata.py --table <card_table.tsv> [--check]

--table  the private research table (one row per card: table_key, key_name, item_id, label, team, prop), built from
         the game's item database (story000 catalog_sp.zmt: the 480 items with card front and back texts, their name
         label and prop model) and the levdes_collectible_cards scenario. It holds prop names from the community hash
         list, so it stays outside the repository; only key, item, team, player and label come out of it.
--check  build and compare with engine/carddata.py; exit 1 when they differ.

WHAT IS CHECKED (the script stops on any failure)
  * every key is joaat('collectiblecards' + team + player + colour), the pattern cracked from the 13 card layouts of
    container_excon_and_collectibles.zmt, with team, player and colour read back from the key name;
  * the 480 keys are exactly collectibles2.CARDS, the 480 items are distinct, and each label is unique per team and
    colour;
  * every team has 12 players (Delights 18), and a player's cards are one per colour;
  * the four pairs the game itself wrote on a pickup (dev_notes/cards_121.md) map as the saves show.
"""
import argparse
import collections
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import collectibles2  # noqa: E402
import featurelib as fl  # noqa: E402

OUT = ROOT / 'engine' / 'carddata.py'
# prop team abbreviation -> the team as the key spells it, and the name the page shows for it
TEAMS = {'by': ('bywrestling', 'BY Wrestling'), 'clbfut': ('clubfutbol', 'Club Futbol'), 'cork': ('corkers', 'Corkers'),
         'delights': ('delights', 'Delights'), 'eduni': ('eduni', 'Eduni'), 'flam': ('flamingos', 'Flamingos'),
         'hero': ('amhero', 'Am Hero'), 'hooker': ('hooker', 'Hooker'), 'joh': ('joh', 'JOH'), 'mana': ('manatees', 'Manatees'),
         'n1n': ('n1n', 'N1N'), 'narcos': ('narcos', 'Narcos'), 'panic': ('panic', 'Panic'), 'pene': ('penetrators', 'Penetrators'),
         'pound': ('pounders', 'Pounders'), 'rtfce': ('ratface', 'Ratface'), 'swing': ('swingers', 'Swingers'), 'wrath': ('wrath', 'Wrath')}
COLOURS = {'ltblue': 'lightblue', 'dypink': 'dustypink', 'brorange': 'brightorange'}   # the rest are spelled alike
GAME_PAIRS = {0xdacfae14: 0xaed8c9f4, 0xe33a6d7a: 0xdc2dcd96, 0x351ae1d5: 0x6eab07b0, 0x31934269: 0x78830409}
# GitHub #403 (PchTraffic, Xbox, 1.60.0, confirmed in game): the card sets pick left these players' cards (the keys are
# right: picking them up completed each set and gave the trophy), but the game's Collections menu shows them as another
# player. Only the player is confirmed, not which colour each key shows, so SHOWN names them "<player> (n of 3)".
# Not swapped back: SARC0001 (game-written) picked up n1nmeghanbronze and got the Meghan - Bronze item, and nothing
# says which player the game shows for luckett, rightwing or meghan keys. The labels in CARDS stay the item's own name.
SHOWN_AS = {('joh', 'kelly'): 'Zaria “RI RI” Luckett', ('eduni', 'effects'): 'Right Wing', ('n1n', 'serena'): 'Meghan'}


def build(table):
    rows = list(csv.DictReader(open(table, encoding='utf-8'), delimiter='\t'))
    out = []
    for r in rows:
        key, item = int(r['table_key'], 16), int(r['item_id'], 16)
        team, _ = TEAMS[r['team']]
        name = r['key_name']
        colour = r['prop'].rsplit('_', 2)[-2]
        colour = COLOURS.get(colour, colour)
        head = 'collectiblecards' + team
        if not (name.startswith(head) and name.endswith(colour)) or fl.joaat(name) != key:
            raise SystemExit('key name does not fit the pattern: %s %s' % (r['table_key'], name))
        player = name[len(head):-len(colour)]
        if not player:
            raise SystemExit('no player in %s' % name)
        out.append((key, item, team, player, colour, r['label']))
    keys = [x[0] for x in out]
    if sorted(keys) != sorted(collectibles2.CARDS) or len(set(keys)) != 480:
        raise SystemExit('the keys are not collectibles2.CARDS')
    if len({x[1] for x in out}) != 480:
        raise SystemExit('two cards share an item')
    by_team = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in out:
        by_team[x[2]][x[3]].append(x[4])
    for team, players in by_team.items():
        if len(players) != (18 if team == 'delights' else 12):
            raise SystemExit('%s has %d players' % (team, len(players)))
        for p, cols in players.items():
            if len(cols) != len(set(cols)):
                raise SystemExit('%s %s has a colour twice' % (team, p))
    got = {x[0]: x[1] for x in out}
    for k, i in GAME_PAIRS.items():
        if got[k] != i:
            raise SystemExit('game-written pair %08x -> %08x not kept' % (k, i))
    order = {k: n for n, k in enumerate(collectibles2.CARDS)}
    out.sort(key=lambda x: order[x[0]])
    shown = {}
    for (team, player), nm in SHOWN_AS.items():
        ks = [x[0] for x in out if x[2] == team and x[3] == player]
        if len(ks) != 3:
            raise SystemExit('%s %s does not have three cards' % (team, player))
        shown.update({k: '%s (%d of 3)' % (nm, n) for n, k in enumerate(ks, 1)})
    lines = [
        '# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
        '"""The 480 collectible cards (GitHub #121, 1.55.0). Generated by tools/gen_carddata.py; do not edit.',
        '',
        'CARDS: (InfiniteCollectibles key, card item id, team, player, label) in collectibles2.CARDS order. The key is',
        "joaat('collectiblecards' + team + player + colour); the item is the one the game puts in the pocket when the card is",
        'picked up (four pairs seen in game-written saves agree); the label is the game\'s name for the card item.',
        'A team is one of the 18 card sets: 12 players each (Delights 18), each player in one to six colours.',
        'TEAM_NAMES: the team as the page shows it.',
        "SHOWN: {key: name} for the cards whose player the game's Collections menu shows differently from the item's",
        'name (GitHub #403, seen in game; the colour per key is not known, so "<player> (n of 3)"). The lists of cards a',
        'player goes to pick up use this name; the label in CARDS stays the card item\'s own.',
        '"""',
        'TEAM_NAMES = {',
    ]
    for _, (team, nm) in sorted(TEAMS.items(), key=lambda t: t[1][0]):
        lines.append('    %r: %r,' % (team, nm))
    lines += ['}', 'CARDS = (']
    for key, item, team, player, _, label in out:
        lines.append('    (0x%08x, 0x%08x, %r, %r, %r),' % (key, item, team, player, label))
    lines += [')', 'SHOWN = {']
    for k in sorted(shown, key=lambda k: order[k]):
        lines.append('    0x%08x: %r,' % (k, shown[k]))
    lines += ['}', '']
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--table', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    text = build(a.table)
    if a.check:
        if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
            print('engine/carddata.py differs from the table')
            sys.exit(1)
        print('engine/carddata.py is up to date')
        return
    OUT.write_text(text, encoding='utf-8')
    print('wrote', OUT)


if __name__ == '__main__':
    main()

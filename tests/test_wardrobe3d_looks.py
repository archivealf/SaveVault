# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The new Wardrobe's Looks rail (lane F, ui/wardrobe/looks.js; CONTRACT.md "looks.js"), run in Node with the real bus,
store and builder and a catalogue made from the engine's own data (engine/garments.py build(), the bundled and story
outfits of engine/outfitdata.py): story looks and the save's outfit slots (from data.js, else the same engine
endpoints), My looks in this browser's storage (save, rename, delete and undo, duplicate, reorder, the 200 cap), favourites
and recents (the bus's item:fav and item:try), Randomise (one undo step, pinned and locked parts kept, one piece per
part, a one-piece never with a top or bottoms, the character's own pieces first, try-on pieces only with Experimental
on, same colour family, only owned), Compare (the store's ui.compare, the diff), and the rail's words in 14 languages."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
NODE = shutil.which('node')
EM = '—'
FAMILIES = {'black', 'white', 'grey', 'red', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'brown', 'beige'}
CAT = {'tops': 'tops', 'bottoms': 'bottoms', 'shoes': 'shoes', 'hats': 'hats', 'glasses': 'glasses', 'jewellery': 'jewellery',
       'piercings': 'jewellery', 'underwear': 'under'}

# the rail's English words (the delta dev_scratch/i18n/delta_158_wdx_f.py adds them in all 14 languages)
STRINGS = (
    'Story looks', 'In this save', 'My looks', 'Favourites', 'Recent', 'Save this look', 'Randomise', 'Randomise options', 'Compare',
    'Everyday', 'Street', 'Smart', 'Night out', 'Beach', 'Sport', 'Work', 'Heist', 'Biker', 'Retro', 'Dark', 'Bright', 'Story',
    'Top', 'Bottoms', 'One-piece', 'Shoes', 'Hat or mask', 'Glasses', 'Jewellery', 'Hair',
    'Roll these', 'Pinned pieces always stay on.', 'Same colour family', 'Only pieces this save owns', 'Include experimental pieces',
    'Turn on Experimental options in the Wardrobe to include pieces from other characters.',
    'Name', 'Style tags', 'Save look', 'Cancel', 'Rename', 'New name', 'Duplicate', 'Delete', 'Favourite', 'Add to favourites',
    'Remove from favourites', 'Compare with what you’re wearing', 'Wear this look', 'Untitled look', 'Look deleted.', 'Undo',
    'Find a look', 'No look matches that.', 'Show more ({0} left)', 'Make pictures', 'Stop making pictures', 'Pieces', 'Looks',
    'Pieces you tried', 'Looks you wore', 'Put it on', '1 piece', '{0} pieces', 'HD {0} MB', 'Look {0}', 'copy',
    'Wearing now', 'Outfit slot {0}', 'Put something on first.',
    'No story looks for this character yet.', 'Open a save to see its outfits here.', 'Nothing saved yet. Dress up, then press Save this look.',
    'Press the heart on a look or a piece to keep it here.', 'Looks and pieces you try show up here.',
    'This browser has no room left for more looks.', 'You have {0} looks saved. Remove one to save another.',
    'Every part is locked or pinned, so there is nothing to roll.', 'Nothing fits these choices. Try fewer limits.',
    'Randomised: 1 piece changed.', 'Randomised: {0} pieces changed.', 'Randomised', 'Saved to My looks.',
    'Making pictures: {0} of {1}', 'Made 1 picture.', 'Made {0} pictures.', 'Pictures need the 3D view, which isn’t ready yet.',
    'Compare looks', 'How to compare', 'Side by side', 'Wipe', 'Close', 'First look', 'Second look', 'Wipe position',
    'From the first look to the second:', 'Put on', 'Taken off', 'Worn another way', 'The two looks have the same pieces.',
    'Wear the first look', 'Wear the second look', 'What you’re wearing here', 'The save’s outfit', 'Making the pictures…',
    'The 3D view isn’t ready, so only the list of differences is shown.', 'More actions',
)


def fixture():
    """the engine's own data, shaped as data.js Items and the endpoints the rail falls back to"""
    sys.path.insert(0, str(ROOT / 'engine'))
    try:
        import garments
        import outfitdata as D
        cat = garments.build()
    finally:
        sys.path.remove(str(ROOT / 'engine'))
    items = {'lucia': [], 'jason': []}
    for n, g in enumerate(cat['garments']):
        fam = (re.search(r'\(([A-Za-z]+)\)', g.get('readable') or '') or [None, ''])[1].lower()
        c = 'full' if 'fullbody' in (g.get('type') or '') else CAT.get(g['cat'], 'other')
        fits = 'own' if g['inCatalogue'] else 'story' if g.get('outfits') else 'kit'
        for w in g['who']:
            items[w].append({'id': g['id'], 'who': w, 'name': g.get('readable'), 'cat': c, 'sub': '', 'slot': g.get('slot'), 'part': '',
                             'model': g['id'], 'colours': [g['id']], 'colour': {'name': fam, 'rgb': None, 'family': fam if fam in FAMILIES else None},
                             'fits': fits, 'owned': n % 3 == 0, 'states': [], 'm3d': {'web': {'url': 'x', 'size': 1}} if n % 5 else None, 'thumb': None, 'isNew': False})
    for w, ids in (('lucia', ('c81a2fcb',)), ('jason', ('6324c736', 'a0fb660a'))):    # hair (outfitdata.NAMES groom_)
        for h in ids:
            items[w].append({'id': h, 'who': w, 'name': D.NAMES[h], 'cat': 'hair', 'sub': '', 'slot': None, 'part': 'hair', 'model': h,
                             'colours': [h], 'colour': {'name': '', 'rgb': None, 'family': None}, 'fits': 'own', 'owned': True, 'states': [],
                             'm3d': {'web': {'url': 'x', 'size': 1}, 'hair': True}, 'thumb': None, 'isNew': False})
    story = [o for o in D.OUTFITS if o.get('story')]
    api_items = {'outfits': {'characters': [{'key': w, 'outfits': [
        {'id': o['id'], 'name': o['name'], 'title': o.get('title'), 'story': bool(o.get('story')), 'gameOutfit': o.get('gameOutfit'),
         'label': o['label'], 'flag': o['flag'], 'slot': o['slot'], 'garments': [{'id': g, 'state': s} for g, s in o['kits']]}
        for o in D.OUTFITS if o['who'] == w]} for w in ('lucia', 'jason')]}}
    lucia = [o for o in D.OUTFITS if o['who'] == 'lucia' and not o.get('story')]
    editor = {'characters': [{'key': 'lucia', 'current': {'slot': lucia[0]['slot'], 'kits': [{'id': g, 'state': s} for g, s in lucia[0]['kits']]},
                              'slots': [{'slot': o['slot'], 'label': o['label'], 'labelName': o['name'], 'flag': o['flag'], 'empty': False,
                                         'kits': [{'id': g, 'state': s} for g, s in o['kits']]} for o in lucia[1:4]]
                              + [{'slot': '00000001', 'empty': True, 'kits': []}]}]}
    looks3d = {'lucia': {o['gameOutfit']: {'src': {'web': {'url': 'u', 'size': 9}, 'hd': {'url': 'u', 'size': 8 * 1048576}}} for o in story[:5]}}
    return {'items': items, 'garmentsApi': {'garments': cat['garments'], 'outfits': cat['outfits']}, 'itemsApi': api_items, 'editor': editor,
            'looks3d': looks3d, 'storyCount': {w: sum(1 for o in story if o['who'] == w) for w in ('lucia', 'jason')},
            'bundled': {w: sum(1 for o in cat['outfits'] if o['who'] == w) for w in ('lucia', 'jason')},
            'listed': {w: sum(1 for o in D.OUTFITS if o['who'] == w and o['kits']) for w in ('lucia', 'jason')}}


HARNESS = r'''
import {readFileSync} from 'node:fs';
const F = JSON.parse(readFileSync(process.argv[1], 'utf8'));
const W = %s;
const B = await import(W + 'bus.js'), S = await import(W + 'store.js'), Bu = await import(W + 'builder.js'), L = await import(W + 'looks.js');
const mem = new Map(), local = {getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: k => mem.delete(k)};
const prefs = new Map();
const calls = [];
function make({file = '', exp = false, story = null, who = 'lucia'} = {}) {
  const bus = B.create(), store = S.create({bus, session: null, initial: {who, file}});
  const byId = {lucia: new Map(F.items.lucia.map(i => [i.id, i])), jason: new Map(F.items.jason.map(i => [i.id, i]))};
  const data = {
    query: ({who}) => ({ids: [...byId[who].keys()], total: byId[who].size, counts: {}}),
    item: (id, who) => byId[who].get(id) || null, thumb: () => null, names: async () => ({}),
    storyLooks: async () => story || [], saveOutfits: async () => [],
  };
  const host = {file: () => file, experimental: () => exp, who: () => who,
    models3d: () => ({manifest: {looks: F.looks3d}}),
    // (the builder, lane E, also reads each worn piece's way of wearing from /api/equip: not the rail's, so not counted)
    api: async p => { if (!p.startsWith('/api/equip?')) calls.push(p); if (p === '/api/garments') return F.garmentsApi; if (p.startsWith('/api/items?file=')) return F.itemsApi; throw new Error('no'); },
    outfitEditor: async () => (file ? F.editor : null)};
  const ctx = {bus, store, data, host, local, t: (s, ...a) => String(s).replace(/\{(\d+)\}/g, (m, i) => a[i] ?? m), esc: s => s,
    prefs: {get: (k, d) => (prefs.has(k) ? prefs.get(k) : d), set: (k, v) => prefs.set(k, v)}};
  ctx.builder = Bu.create(ctx);
  ctx.builder.mount(null);
  ctx.looks = L.create(ctx);
  ctx.looks.mount(null);
  return ctx;
}
const out = {};
'''


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fx = fixture()
        cls.path = Path(cls.tmp.name) / 'fixture.json'
        cls.path.write_text(json.dumps(cls.fx), 'utf-8')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_js(self, body):
        script = HARNESS % json.dumps(WD.as_uri() + '/') + body + '\nconsole.log(JSON.stringify(out));'
        r = nodescript.run([NODE, '--input-type=module', '-e', script, str(self.path)], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise AssertionError(r.stderr[-3000:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_story_and_save_lists(self):
        out = self.run_js('''
const a = make();
const story = await a.looks.list('story', 'lucia');
out.noSave = {n: story.length, calls: [...calls], first: story[0], allPieces: story.every(l => l.outfit.pieces.length && l.source === 'story' && l.game === !!l.name), named: story.filter(l => l.game).length};
calls.length = 0;
const b = make({file: 'SAVE1'});
const s2 = await b.looks.list('story', 'lucia');
out.withSave = {n: s2.length, story: s2.filter(l => l.tags.includes('story')).length, hd: s2.filter(l => l.hd).length, hdOutfit: s2.filter(l => l.hd && l.gameOutfit).length, calls: [...calls]};
await b.looks.list('story', 'lucia');
out.cached = calls.length;
const save = await b.looks.list('save', 'lucia');
out.save = save.map(l => [l.id, l.name, l.game, l.outfit.pieces.length, l.outfit.slot]);
out.saveNoFile = (await a.looks.list('save', 'lucia')).length;
calls.length = 0;
const c = make({story: [{id: 'x1', who: 'lucia', source: 'story', name: 'Given', game: true, tags: ['story', 'bogus'], outfit: {pieces: [{id: '0008a1ae', state: null}]}}]});
const s3 = await c.looks.list('story', 'lucia');
out.fromData = {n: s3.length, tags: s3[0].tags, calls: calls.length};
''')
        self.assertEqual(out['noSave']['n'], self.fx['bundled']['lucia'], 'without a save: the bundled outfits')
        self.assertEqual(out['noSave']['calls'], ['/api/garments'])
        self.assertTrue(out['noSave']['allPieces'])
        self.assertGreater(out['noSave']['named'], out['noSave']['n'] // 2, 'game names, game text')
        first = out['noSave']['first']
        self.assertEqual(set(first), {'id', 'who', 'source', 'name', 'game', 'tags', 'outfit', 'hd', 'thumb', 'gameOutfit'})
        self.assertEqual(set(first['outfit']), {'who', 'slot', 'label', 'flag', 'allowUnwritten', 'pieces'})
        self.assertEqual(set(first['outfit']['pieces'][0]), {'id', 'state', 'hidden', 'pinned'})
        self.assertEqual(out['withSave']['n'], self.fx['listed']['lucia'], "with a save: its outfits listing (story and bundled)")
        self.assertEqual(out['withSave']['story'], out['withSave']['n'])
        self.assertEqual(out['withSave']['hd'], 5, 'the HD whole look sizes from the 3D manifest')
        self.assertEqual(out['withSave']['hdOutfit'], 5, 'a story look keeps its game outfit id (viewer.showLook reads it)')
        self.assertEqual(out['withSave']['calls'], ['/api/items?file=SAVE1'])
        self.assertEqual(out['cached'], 1, 'read once')
        self.assertEqual(out['save'][0][:3], ['save:lucia:now', 'Wearing now', False])
        self.assertEqual(len(out['save']), 4, 'Wearing now and the three slots holding an outfit, not the empty one')
        self.assertTrue(all(x[2] for x in out['save'][1:]), 'slot names are game text')
        self.assertEqual(out['saveNoFile'], 0)
        self.assertEqual(out['fromData'], {'n': 1, 'tags': ['story'], 'calls': 0})

    def test_my_looks(self):
        out = self.run_js('''
const a = make();
a.builder.apply({type: 'wear', id: '0008a1ae'}); a.builder.apply({type: 'wear', id: '11111111'});
const id1 = a.looks.saveLook('  Beach   day ', {tags: ['beach', 'nope']});
const id2 = a.looks.saveLook('', {outfit: {who: 'lucia', pieces: [{id: '22222222'}]}});
const id3 = a.looks.saveLook('Jason one', {outfit: {who: 'jason', pieces: [{id: '33333333'}]}});
out.empty = a.looks.saveLook('none', {outfit: {who: 'lucia', pieces: []}});
let mine = await a.looks.list('mine', 'lucia');
out.mine = mine.map(l => [l.name, l.tags, l.outfit.pieces.map(p => p.id), l.source]);
out.jason = (await a.looks.list('mine', 'jason')).map(l => l.name);
out.rename = [a.looks.renameLook(id1, 'Sunny'), a.looks.renameLook('nope', 'x'), a.looks.renameLook(id1, '   ')];
out.move = a.looks.moveLook(id1, -1);
out.order = (await a.looks.list('mine', 'lucia')).map(l => l.name);
out.dup = !!a.looks.duplicateLook(id1);
out.remove = a.looks.removeLook(id2);
out.afterRemove = (await a.looks.list('mine', 'lucia')).map(l => l.name);
out.undo = a.looks.restoreRemoved();
out.afterUndo = (await a.looks.list('mine', 'lucia')).map(l => l.name);
out.stored = JSON.parse(mem.get('sg-wdx-looks')).v;
const b = make();
out.otherTab = (await b.looks.list('mine', 'lucia')).length;
for (let i = 0; i < 205; i++) b.looks.saveLook('x' + i, {outfit: {who: 'lucia', pieces: [{id: '44444444'}]}});
out.cap = JSON.parse(mem.get('sg-wdx-looks')).looks.length;
''')
        self.assertEqual(out['empty'], '', 'an empty outfit is not saved')
        self.assertEqual(out['mine'][0][:1], ['Look 2'], 'newest first; no name: Look and its number')
        self.assertEqual(out['mine'][1], ['Beach day', ['beach'], ['0008a1ae', '11111111'], 'mine'])
        self.assertEqual(out['jason'], ['Jason one'], 'per character')
        self.assertEqual(out['rename'], [True, False, False])
        self.assertTrue(out['move'])
        self.assertEqual(out['order'], ['Sunny', 'Look 2'])
        self.assertTrue(out['dup'])
        self.assertTrue(out['remove'])
        self.assertEqual(out['afterRemove'], ['Sunny (copy)', 'Sunny'])
        self.assertTrue(out['undo'])
        self.assertEqual(out['afterUndo'], ['Sunny (copy)', 'Sunny', 'Look 2'])
        self.assertEqual(out['stored'], 1)
        self.assertEqual(out['otherTab'], 3, 'kept in localStorage sg-wdx-looks')
        self.assertEqual(out['cap'], 200, 'LOOKS_MAX')

    def test_favourites_and_recents(self):
        out = self.run_js('''
const a = make();
a.bus.emit('item:fav', {id: '0008a1ae', on: true});
a.bus.emit('item:fav', {id: 'bad', on: true});
out.itemFav = [a.looks.isFavourite('item', '0008a1ae'), a.looks.isFavourite('item', 'bad')];
a.bus.emit('item:fav', {id: '0008a1ae', on: false});
out.itemOff = a.looks.isFavourite('item', '0008a1ae');
const story = await a.looks.list('story', 'lucia');
a.looks.favourite('look', story[0], true);
out.lookFav = [a.looks.isFavourite('look', story[0].id), (await a.looks.list('favs', 'lucia')).map(l => l.id)[0] === story[0].id];
for (let i = 0; i < 40; i++) a.bus.emit('item:try', {id: (0x10000000 + i).toString(16), who: 'lucia'});
a.bus.emit('item:try', {id: '10000005', who: 'lucia'});
out.recent = a.looks.recent();
const seen = [];
a.bus.on('look:wear', d => seen.push([d.source, d.look.id, d.look.outfit.pieces.length]));
const steps = a.store.history('lucia').undo.length;
a.looks.wear(story[1]);
a.looks.wear(story[1].id);
await new Promise(r => setTimeout(r, 50));
out.wore = seen;
out.draft = a.store.outfit('lucia').pieces.map(p => p.id);
out.storyPieces = story[1].outfit.pieces.map(p => p.id);
out.recentLooks = (await a.looks.list('recent', 'lucia')).map(l => l.id);
out.undo = a.store.history('lucia').undo.length - steps;
''')
        self.assertEqual(out['itemFav'], [True, False])
        self.assertFalse(out['itemOff'])
        self.assertEqual(out['lookFav'], [True, True])
        self.assertEqual(len(out['recent']), 30, 'RECENT_MAX')
        self.assertEqual(out['recent'][0], '10000005', 'newest first, once')
        self.assertEqual(out['recent'].count('10000005'), 1)
        self.assertEqual(len(out['wore']), 2, 'by Look and by id')
        self.assertEqual(out['wore'][0][0], 'story')
        self.assertEqual(out['draft'], out['storyPieces'], 'the builder loads it')
        self.assertEqual(out['recentLooks'][:1], [out['wore'][0][1]])
        self.assertEqual(out['undo'], 1, 'wearing the same look twice is one step')

    def test_randomise(self):
        out = self.run_js('''
let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const groupOf = (a, id) => L.groupOf(a.data.item(id, a.store.get().who));
const res = {twoInGroup: 0, fullWithSep: 0, kit: 0, notOwn: 0, steps: 0, rolls: 0, sameSlot: 0, notOwned: 0, hair: 0, families: 0, pinned: 0, locked: 0, expKit: 0, keptHair: 0};
for (const who of ['lucia', 'jason']) {
  const a = make({who});
  const items = id => a.data.item(id, who);
  for (let i = 0; i < 60; i++) {
    const before = a.store.history(who).undo.length;
    if (!a.looks.randomise({random: rnd})) continue;
    res.rolls++;
    if (a.store.history(who).undo.length !== before + 1) res.steps++;
    const ps = a.store.outfit(who).pieces, gs = ps.map(p => groupOf(a, p.id)).filter(Boolean);
    if (new Set(gs).size !== gs.length) res.twoInGroup++;
    if (gs.includes('full') && (gs.includes('tops') || gs.includes('bottoms'))) res.fullWithSep++;
    if (ps.some(p => ['kit', 'npc'].includes(items(p.id)?.fits))) res.kit++;
    if (ps.some(p => items(p.id)?.fits !== 'own')) res.notOwn++;
    const slots = ps.map(p => items(p.id)?.slot).filter(Boolean);
    if (new Set(slots).size !== slots.length) res.sameSlot++;
    if (gs.includes('hair')) res.hair++;
  }
  // only owned, same colour family
  for (let i = 0; i < 30; i++) {
    a.builder.apply({type: 'clear'});
    a.looks.randomise({random: rnd, owned: true, sameColour: true});
    const ps = a.store.outfit(who).pieces;
    if (ps.some(p => items(p.id)?.owned !== true)) res.notOwned++;
    const fams = new Set(ps.map(p => items(p.id)?.colour?.family).filter(f => f && !['black', 'white', 'grey'].includes(f)));
    if (fams.size > 1) res.families++;
  }
  // a pinned piece stays; a part left out of slots stays
  a.builder.apply({type: 'clear'});
  a.looks.randomise({random: rnd, slots: ['tops', 'bottoms', 'shoes']});
  const top = a.store.outfit(who).pieces.find(p => groupOf(a, p.id) === 'tops');
  const shoe = a.store.outfit(who).pieces.find(p => groupOf(a, p.id) === 'shoes');
  if (top) a.builder.apply({type: 'pin', id: top.id, pinned: true});
  for (let i = 0; i < 10; i++) {
    a.looks.randomise({random: rnd, slots: ['top', 'bottom']});    // 3D slot words work too
    const ps = a.store.outfit(who).pieces;
    if (top && !ps.some(p => p.id === top.id)) res.pinned++;
    if (shoe && !ps.some(p => p.id === shoe.id)) res.locked++;
  }
  // Experimental: try-on pieces only when the Wardrobe's switch is on
  const e = make({who, exp: true});
  let sawKit = false;
  for (let i = 0; i < 40; i++) { e.builder.apply({type: 'clear'}); e.looks.randomise({random: rnd, experimental: true, slots: ['full']}); if (e.store.outfit(who).pieces.some(p => ['kit', 'npc'].includes(e.data.item(p.id, who)?.fits))) sawKit = true; }
  if (sawKit) res.expKit++;
  // keepHair (the default) keeps the worn hair
  const h = make({who});
  const hairId = F.items[who].find(x => x.cat === 'hair').id;
  h.builder.apply({type: 'wear', id: hairId});
  for (let i = 0; i < 5; i++) { h.looks.randomise({random: rnd}); if (h.store.outfit(who).pieces.some(p => p.id === hairId)) res.keptHair++; }
}
const z = make();
z.builder.apply({type: 'wear', id: F.items.lucia.find(x => x.cat === 'tops').id});
out.nothing = z.looks.randomise({slots: []});
out.res = res;
''')
        r = out['res']
        self.assertGreater(r['rolls'], 100)
        for k in ('steps', 'twoInGroup', 'fullWithSep', 'kit', 'sameSlot', 'hair', 'notOwned', 'families', 'pinned', 'locked'):
            self.assertEqual(r[k], 0, k)
        self.assertEqual(r['notOwn'], 0, "the character's own pieces first (every group has some)")
        self.assertEqual(r['expKit'], 0, 'with a one-piece roll the own pieces still come first')
        self.assertEqual(r['keptHair'], 10)
        self.assertFalse(out['nothing'])

    def test_randomise_never_rolls_a_refused_piece(self):
        """a piece the save would refuse (the builder's status: an untested way of wearing, say) is never rolled; one only
        experimental is rolled when nothing calmer is left"""
        out = self.run_js('''
let seed = 11; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
const a = make();
const tops = F.items.lucia.filter(x => x.cat === 'tops').map(x => x.id);
const bad = new Set(tops.filter((_, i) => i % 2 === 0)), real = a.builder.status;
a.builder.status = (id, w) => (bad.has(id) ? 'refused' : real(id, w));
let refused = 0, rolled = 0;
for (let i = 0; i < 40; i++) {
  a.builder.apply({type: 'clear'});
  a.looks.randomise({random: rnd, slots: ['tops']});
  const ps = a.store.outfit('lucia').pieces;
  rolled += ps.length; refused += ps.filter(p => bad.has(p.id)).length;
}
out.res = {refused, rolled};
''')
        self.assertEqual(out['res']['refused'], 0)
        self.assertGreater(out['res']['rolled'], 20)

    def test_experimental_pool(self):
        """a group with no own piece rolls from story pieces, and from try-on pieces only with Experimental on"""
        out = self.run_js('''
const res = {};
for (const exp of [false, true]) {
  const a = make({exp});
  for (const it of F.items.lucia) if (it.cat === 'glasses') it.fits = 'kit';    // no own glasses
  const b = make({exp});
  let kit = 0;
  for (let i = 0; i < 20; i++) { b.builder.apply({type: 'clear'}); b.looks.randomise({slots: ['glasses'], experimental: true}); kit += b.store.outfit('lucia').pieces.length; }
  res[exp] = kit;
  for (const it of F.items.lucia) if (it.cat === 'glasses') it.fits = 'own';
}
out.res = res;
''')
        self.assertEqual(out['res']['false'], 0, 'Experimental off: never')
        self.assertEqual(out['res']['true'], 20, 'Experimental on (and asked for): yes')

    def test_compare(self):
        out = self.run_js('''
const a = make();
a.looks.compare('split');
out.split = a.store.get().ui.compare;
a.looks.compare('wipe');
out.wipe = a.store.get().ui.compare;
a.looks.compare(null);
out.off = a.store.get().ui.compare;
out.diff = a.looks.diffOf({pieces: [{id: 'aaaaaaaa', state: null}, {id: 'bbbbbbbb', state: '11111111'}]},
                          {pieces: [{id: 'bbbbbbbb', state: '22222222'}, {id: 'cccccccc', state: null}]});
''')
        self.assertEqual([out['split'], out['wipe'], out['off']], ['split', 'wipe', None])
        self.assertEqual(out['diff'], {'added': ['cccccccc'], 'removed': ['aaaaaaaa'], 'changed': [{'id': 'bbbbbbbb', 'from': '11111111', 'to': '22222222'}]})

    def test_rules(self):
        src = (WD / 'looks.js').read_text('utf-8')
        css = (WD / 'looks.css').read_text('utf-8')
        self.assertNotIn(EM, src + css)
        self.assertNotRegex(css, r'(?<![-\w])(margin|padding)-(left|right)\b|(?<![-\w])(left|right)\s*:|text-align:\s*(left|right)')
        for sel in re.findall(r'(?m)^([^@/\s{}][^{]*)\{', css):
            for part in sel.split(','):
                part = part.strip()
                if part and not part.startswith(('from', 'to', '[dir="rtl"] .wdx')):
                    self.assertTrue(part.startswith('.wdx'), part)
        for attr in re.findall(r'\sdata-([a-z0-9-]+)', src):
            self.assertTrue(attr.startswith('wdx-') or attr == 'no-i18n', attr)
        for s in STRINGS:
            self.assertIn(max(re.split(r'\{\d\}', s), key=len).strip(), src, s)    # (numbers are filled in)

    def test_words_in_every_language(self):
        langs = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
        self.assertEqual(len(langs), 15)
        for code, d in langs.items():
            for s in STRINGS:
                with self.subTest(code=code, text=s[:30]):
                    self.assertTrue(d.get(s), 'missing')
                    self.assertNotIn(EM, d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d\}', s)), sorted(re.findall(r'\{\d\}', d[s])))


if __name__ == '__main__':
    unittest.main()

"""Keep Lucia's (or Jason's) own skin on a confirmed look too (1.63.0, lucskintoggle). Discord thread
1582201662431297682 (dari.anis): "allow us to use the lucia skin toggle no matter the npc we pick, its locked out of
the confirmed npcs"; HGM: "yes i will try my best to get that fixed".

Before 1.63.0 the "Keep Lucia's own skin" box ('ownSkin', charlooks.own_skin) was offered only for a look nobody has
proven (skin_unsure); the engine refused it for a confirmed, community or proven look. Now it is offered for any look
that brings another character's skin (own_skin_strips), the four confirmed looks (Mandy, Vicki, Valentina, Sexyy Red /
tal_sr) and the community Nicole among them, AS AN OPT-IN: off by default, so a confirmed look's default output is
byte for byte what it was; on, the look's skin kits stay out and the player's own stay (look_group's confirmed branch
now keeps the player's own skin the way keeps_own does for every other look). Not tested on a console.

Synthetic saves (test_mandysave_157's)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksdata as C
import featurelib as fl
import test_mandysave_157 as MS

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
CONFIRMED = ('mandy', 'vicki', 'valentina', 'tal_sr', 'nicole')   # the four proven working-save looks + community Nicole
EXP_NOTE = ('Experimental: this changes a look confirmed on a console and has not been tested that way. '
            'The skin tone, arms and legs stay yours; the face, hair and body shape still change.')


def go(b, who='lucia', **c):
    return L.apply(b, {'experimental': True, who: c})


def look(b, who='lucia'):
    return MS.kits(b, MS.LOOK, who)


def worn(b):
    return MS.kits(b, MS.WORN)


def skin_of(p):
    """The look's own skin kits (SKIN_ROLES, not the player's)."""
    return {k for g in L.GROUPS for k, _ in p[g] if L.ROLES.get(k) in L.SKIN_ROLES and k not in C.OWN[p['who']]}


class Offered(unittest.TestCase):
    def test_confirmed_looks_now_offer_the_box(self):
        """own_skin_strips is True for the confirmed looks (they bring another character's skin), so the box is
        offered; skin_unsure stays False for them (their skin is from a save, no "may not match" note)."""
        for pid in CONFIRMED:
            p = L.PRESETS[('lucia', pid)]
            self.assertTrue(skin_of(p), pid)
            self.assertTrue(L.own_skin_strips(p), pid)
            self.assertFalse(L.skin_unsure(p), pid)

    def test_read_marks_them(self):
        """read() carries 'ownSkin': True for a look the box is offered on, and only those; the confirmed looks get it
        without 'skinUnsure'."""
        r = L.read(MS.save())
        e = {x['id']: x for x in r['presets']['lucia']}
        for pid in CONFIRMED:
            self.assertTrue(e[pid].get('ownSkin'), pid)
            self.assertNotIn('skinUnsure', e[pid], pid)
        self.assertTrue(e['bailey'].get('ownSkin'))              # an unsure look: offered and flagged unsure
        self.assertTrue(e['bailey'].get('skinUnsure'))
        self.assertNotIn('ownSkin', e['alicia'])                 # a face-and-hair look: no other skin, no box
        self.assertNotIn('ownSkin', e['own'])
        for x in e.values():
            self.assertEqual(bool(x.get('ownSkin')), L.own_skin_strips(L.PRESETS[('lucia', x['id'])]), x['id'])

    def test_still_refused_where_it_does_nothing(self):
        """The own look, a look that brings no other skin (Alicia), a restore and a non-bool stay refused."""
        own = L.read(MS.save())['characters']['lucia']['own']
        for c in ({'preset': 'own', 'ownSkin': True}, {'preset': 'alicia', 'ownSkin': True},
                  {'preset': 'mandy', 'ownSkin': 1}, {'restore': own, 'ownSkin': True}):
            with self.assertRaises(fl.FeatureError) as e:
                L.apply(MS.save(), {'experimental': True, 'lucia': c})
            self.assertEqual(str(e.exception), 'bad_request', c)


class DefaultOff(unittest.TestCase):
    """OFF (or omitted) a confirmed look writes exactly as before: byte for byte, with its own skin kits in."""

    def setUp(self):
        self.b = MS.save()

    def test_byte_identical_off(self):
        for pid in CONFIRMED:
            plain, logp = go(self.b, preset=pid)
            off, logo = go(self.b, preset=pid, ownSkin=False)
            self.assertEqual(plain, off, pid)                    # omitting it and false are the same bytes
            self.assertNotIn('ownSkin', logp[0], pid)
            self.assertNotIn('ownSkin', logo[0], pid)

    def test_default_keeps_the_looks_own_skin(self):
        """The default confirmed look is the untouched one: its own skin kits are written (not the player's)."""
        for pid in CONFIRMED:
            out, _ = go(self.b, preset=pid)
            present = [k for k in skin_of(L.PRESETS[('lucia', pid)]) if k in look(out) or k in worn(out)]
            self.assertTrue(present, pid)                        # the look's own skin is in, as it always was


class On(unittest.TestCase):
    """ON the player's own skin stays and the look's goes out; it round-trips and the same edit again is a no-op."""

    def setUp(self):
        self.b = MS.save()

    def test_own_skin_kept_and_round_trips(self):
        own = L.read(self.b)['characters']['lucia']['own']
        for pid in CONFIRMED:
            p = L.PRESETS[('lucia', pid)]
            out, log = go(self.b, preset=pid, ownSkin=True)
            lk, wn, ca = look(out), worn(out), MS.cache_ids(out)
            for k in skin_of(p):                                 # none of the look's own skin anywhere
                self.assertNotIn(k, lk, (pid, k))
                self.assertNotIn(k, wn, (pid, k))
                self.assertNotIn(k, ca, (pid, k))
            for k in ('c4a50ff5', '492eee75', '07d27af3', '5ba5864b'):   # her upper-body skin, hands and feet stay
                self.assertIn(k, lk, (pid, k))
                self.assertEqual(lk.count(k), 1, (pid, k))
            self.assertTrue(log[0]['ownSkin'], pid)
            self.assertEqual(go(out, preset=pid, ownSkin=True), (out, []), pid)   # same edit again: nothing changes
            back, _ = go(out, restore=own)
            self.assertEqual(back, self.b, pid)                  # her own look back, byte for byte

    def test_over_the_whole_look_then_own(self):
        """Written over the look first (default), then the box on: her own skin comes back, same as straight on. Vicki
        is the one exception (1.63.0 vicki1to1): its default write drops Lucia's own upper-body skin c4a50ff5 (to match
        the full-body Vicki save, which holds none), and the box on afterwards cannot bring back a kit the save no
        longer holds, so the look record is short exactly that one kit versus writing the box on straight away. The
        worn and cache records, and every other look, still match straight-on byte for byte."""
        for pid in CONFIRMED:
            whole, _ = go(self.b, preset=pid)
            mine, _ = go(whole, preset=pid, ownSkin=True)
            direct, _ = go(self.b, preset=pid, ownSkin=True)
            if pid == 'vicki':                               # the only own-keep skin kit any look drops (c4a50ff5)
                self.assertEqual(sorted(set(look(direct)) - set(look(mine))), ['c4a50ff5'], pid)
                self.assertFalse(set(look(mine)) - set(look(direct)), pid)
            else:
                self.assertEqual(sorted(look(mine)), sorted(look(direct)), pid)
            self.assertEqual(worn(mine), worn(direct), pid)
            self.assertEqual(MS.cache_ids(mine), MS.cache_ids(direct), pid)


class Unsure(unittest.TestCase):
    """An unsure look is unchanged by 1.63.0: still offered, off is the same bytes, on keeps her skin and round-trips."""

    def setUp(self):
        self.b = MS.save()

    def test_unsure_unchanged(self):
        own = L.read(self.b)['characters']['lucia']['own']
        for pid in ('kat', 'bailey'):
            p = L.PRESETS[('lucia', pid)]
            self.assertTrue(L.skin_unsure(p), pid)
            plain, _ = go(self.b, preset=pid)
            self.assertEqual(go(self.b, preset=pid, ownSkin=False)[0], plain, pid)
            for k in skin_of(p):                                 # off: the look's own skin is written, as before
                self.assertIn(k, look(plain), (pid, k))
            out, log = go(self.b, preset=pid, ownSkin=True)
            for k in skin_of(p):
                self.assertNotIn(k, look(out), (pid, k))
            self.assertTrue(log[0]['ownSkin'], pid)
            self.assertEqual(go(out, preset=pid, ownSkin=True), (out, []), pid)
            self.assertEqual(go(out, restore=own)[0], self.b, pid)


class Page(unittest.TestCase):
    def test_source(self):
        """The box is offered on any look own_skin_strips flags (clOwnSkinAvail), and its note is the experimental
        caveat for a confirmed look."""
        self.assertIn("const clOwnSkinAvail = p => p?.ownSkin === true;", APP)
        self.assertIn("if (!list.some(clOwnSkinAvail)) return '';", APP)
        self.assertIn(f"const CL_OWNSKIN_SAVE = '{EXP_NOTE}';", APP)
        self.assertIn('clOwnSkinAvail(p) && S.wd.clOwnSkin', APP)

    def test_i18n(self):
        """The experimental note in all 14 languages, translated, without an em or en dash."""
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(EXP_NOTE)
            self.assertTrue(v, (code, 'missing'))
            self.assertNotEqual(v, EXP_NOTE, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)

    def test_no_dashes(self):
        for s in (EXP_NOTE, L.__doc__):
            self.assertNotIn(chr(0x2014), s)
            self.assertNotIn(chr(0x2013), s)


if __name__ == '__main__':
    unittest.main()

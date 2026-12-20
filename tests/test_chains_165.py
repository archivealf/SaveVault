"""Character chains in the NPC clothes catalog (1.65.0, chains-165). Five named necklaces other characters wear,
each made for a player body, that the community asked to browse and wear (Discord thread 1583128788676378624). Two
of them already reach engine/npcclothes.json from mined looks (Roxy's Chain Silver a1f5ca2e from charlooksnpc,
Sexyy Red's Chain feaf853e from a charlooksdata preset); the other three are worn by no mined look, so they are
added to the catalog from the named-chain hand list in tools/gen_npcclothes.py (source tryonpieces:<hash>):
Roxy's Chain Gold 10591fb9 (Lucia), Bae-Luxe Chain d59862c3 (Lucia), Boobie Ike's Chain 9f6df893 (Jason).

This checks the three new hashes are in the catalog as neck jewellery (slot acc) at base state with the right body
and the exact npcpiecedata model name, and that all five resolve to their readable player-facing name through the
same lookup the UI uses (garmentnames.label, which pulls the try-on piece names). Display data only: nothing here
reads or writes a save, and no 3D model or render-cache entry is claimed for these pieces."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import garmentnames as GN
import npcclothes as NC
import npcpiecedata as PD

BASE = '44e21c90'

# hash -> (character, body, model, readable name). The two already in the catalog from looks, then the three new.
CHAINS = {
    'a1f5ca2e': ('lucia', 'female', 'necklacefestoon_fr1_000', "Roxy's Chain (Silver)"),
    'feaf853e': ('lucia', 'female', 'necklacependant_fr1_068', "Sexyy Red's Chain"),
    '10591fb9': ('lucia', 'female', 'necklacependant_fr1_000', "Roxy's Chain (Gold)"),
    'd59862c3': ('lucia', 'female', 'necklacependant_fr1_000', 'Bae-Luxe Chain'),
    '9f6df893': ('jason', 'male', 'necklacechain_mr1_002', "Boobie Ike's Chain"),
}
NEW = ('10591fb9', 'd59862c3', '9f6df893')          # the three added by this change


class Catalog(unittest.TestCase):
    def test_new_chains_present_as_neck_jewellery(self):
        """Each of the three new chains is one catalog entry at base state, slot acc, the right body and the exact
        model name npcpiecedata gives it (nothing invented)."""
        for h in NEW:
            _who, body, model, _name = CHAINS[h]
            with self.subTest(h):
                e = NC.lookup(h, BASE)
                self.assertIsNotNone(e, 'missing %s' % h)
                self.assertEqual(e['hash'], h)
                self.assertEqual(e['state'], BASE)
                self.assertEqual(e['slot'], 'acc')
                self.assertEqual(e['body'], body)
                self.assertEqual(e['name'], model)
                self.assertEqual(e['name'], PD.PIECES[h][0])     # exactly npcpiecedata's model
                self.assertEqual(e['source'], 'tryonpieces:%s' % h)
                # one entry only (not duplicated across states)
                self.assertEqual([x['state'] for x in NC.lookup(h)], [BASE])

    def test_lucia_jason_assignment(self):
        self.assertEqual(NC.lookup('10591fb9', BASE)['body'], 'female')   # Roxy Gold, Lucia
        self.assertEqual(NC.lookup('d59862c3', BASE)['body'], 'female')   # Bae-Luxe, Lucia
        self.assertEqual(NC.lookup('9f6df893', BASE)['body'], 'male')     # Boobie Ike, Jason

    def test_existing_two_untouched(self):
        """The two already mined from looks keep their authoritative look source, not the hand-list one."""
        self.assertEqual(NC.lookup('a1f5ca2e', BASE)['source'], 'charlooksnpc:nastydimez_roxyrashad')
        self.assertEqual(NC.lookup('feaf853e', BASE)['source'], 'charlooksdata:tal_sr')

    def test_all_five_resolve_to_their_name(self):
        """Every chain reads with its player-facing name through the UI's name lookup, never a bare hex code, with
        no em or en dash."""
        for h, (_who, _body, _model, name) in CHAINS.items():
            with self.subTest(h):
                self.assertEqual(GN.label(h), name)
                self.assertNotIn(chr(0x2014), name)
                self.assertNotIn(chr(0x2013), name)

    def test_names_are_distinct(self):
        names = [CHAINS[h][3] for h in CHAINS]
        self.assertEqual(len(names), len(set(names)))


if __name__ == '__main__':
    unittest.main()

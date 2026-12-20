"""1.59.4: every request to GarlicSaves names Save Garage in an X-Client header (GarlicSaves asked for an identifier)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import garlic  # noqa: E402


class ClientHeader(unittest.TestCase):
    def g(self, ua):
        g = garlic.Garlic.__new__(garlic.Garlic)
        g.user_agent = ua
        return g

    def test_version_from_user_agent(self):
        self.assertEqual(self.g(garlic.user_agent('1.59.4')).client_header(), 'X-Client: SaveGarage/1.59.4')

    def test_no_version(self):
        self.assertEqual(self.g(garlic.USER_AGENT).client_header(), 'X-Client: SaveGarage')
        self.assertEqual(self.g('curl/8.0 x').client_header(), 'X-Client: SaveGarage')
        self.assertEqual(self.g(None).client_header(), 'X-Client: SaveGarage')

    def test_sent_by_both_request_builders(self):
        src = open(garlic.__file__, encoding='utf-8').read()
        self.assertEqual(src.count("'-H', self.client_header()"), 2)


if __name__ == '__main__':
    unittest.main()

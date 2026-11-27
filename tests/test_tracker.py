import unittest
from decimal import Decimal
from tracker import fallback

class TrackerTests(unittest.TestCase):
    def test_xbox(self):
        self.assertEqual(fallback({'name':'Xbox'}, '<p>Grand Theft Auto VI Rockstar Games $79.99 Xbox Series X|S</p>'), Decimal('79.99'))
    def test_g2a_region_required(self):
        self.assertIsNone(fallback({'name':'G2A'}, '<p>Xbox Series X/S · GLOBAL · Key · Standard Edition 60.00 USD</p>'))
    def test_g2a_key(self):
        self.assertEqual(fallback({'name':'G2A'}, '<p>Can be activated in United States Xbox Series X/S · GLOBAL · Key · Standard Edition 60.00 USD</p>'), Decimal('60.00'))
    def test_topplayer_account_rejected(self):
        self.assertIsNone(fallback({'name':'TopPlayer'}, '<p>Grand Theft Auto VI Xbox Series X|S Account (US) Edition Standard $20.00</p>'))

if __name__ == '__main__':
    unittest.main()

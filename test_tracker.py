import json
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import tracker

class TrackerTests(unittest.TestCase):
    def test_g2a_requires_us_activation(self):
        s = {'name': 'G2A'}
        offer = 'Xbox Series X/S · GLOBAL · Key · Standard Edition 68.27 USD'
        self.assertIsNone(tracker.fallback(s, offer))
        self.assertEqual(tracker.fallback(s, 'Can be activated in United States ' + offer), Decimal('68.27'))

    def test_ldshop_requires_key(self):
        s = {'name': 'LDShop'}
        offer = 'Can be activated in: United States Standard Edition (No Pre-order Bonus) From $ 60.00'
        self.assertIsNone(tracker.fallback(s, offer))
        self.assertEqual(tracker.fallback(s, 'Type: Digital key ' + offer), Decimal('60.00'))

    def test_initial_sheet_and_drop(self):
        rows = [{'name': str(i), 'url': 'https://example.com/' + str(i), 'price': 70.0 if i < 4 else None} for i in range(7)]
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp)
                Path('sources.json').write_text(json.dumps(rows))
                with patch.object(tracker, 'check', side_effect=lambda s: dict(s)), patch.dict(os.environ, {'DISCORD_WEBHOOK': 'https://example.com/webhook'}), patch.object(tracker.urllib.request, 'urlopen') as send:
                    send.return_value.__enter__.return_value.status = 204
                    tracker.main()
                    self.assertEqual(send.call_count, 0)
                    tracker.main()
                    self.assertEqual(send.call_count, 1)
                    self.assertTrue(json.loads(Path('docs/data.json').read_text())['initial_sheet_sent'])
                    tracker.main()
                    self.assertEqual(send.call_count, 1)
                    rows[0]['price'] = 39.99
                    Path('sources.json').write_text(json.dumps(rows))
                    tracker.main()
                    self.assertEqual(send.call_count, 2)
                    self.assertIn('PRIORITY', send.call_args.args[0].data.decode())
            finally:
                os.chdir(cwd)

if __name__ == '__main__':
    unittest.main()

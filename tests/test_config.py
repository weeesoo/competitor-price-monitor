import json
import os
import tempfile
import unittest

from price_monitor.config import ConfigError, load_watchlist

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WATCHLIST = os.path.join(ROOT, "config", "watchlist.json")


class ConfigTests(unittest.TestCase):
    def test_sample_watchlist_loads(self):
        watchlist = load_watchlist(WATCHLIST)
        self.assertEqual(len(watchlist.products), 3)
        self.assertEqual(watchlist.settings.min_change_percent, 1.0)
        self.assertEqual(len(list(watchlist.listings())), 8)

    def test_duplicate_product_id_is_rejected(self):
        payload = {"products": [
            {"id": "a", "listings": [{"competitor": "noon", "url": "https://x"}]},
            {"id": "a", "listings": [{"competitor": "noon", "url": "https://y"}]},
        ]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            json.dump(payload, handle)
            path = handle.name
        try:
            with self.assertRaises(ConfigError):
                load_watchlist(path)
        finally:
            os.unlink(path)

    def test_listing_needs_a_url(self):
        payload = {"products": [{"id": "a", "listings": [{"competitor": "noon"}]}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            json.dump(payload, handle)
            path = handle.name
        try:
            with self.assertRaises(ConfigError):
                load_watchlist(path)
        finally:
            os.unlink(path)

    def test_empty_watchlist_is_rejected(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            json.dump({"products": []}, handle)
            path = handle.name
        try:
            with self.assertRaises(ConfigError):
                load_watchlist(path)
        finally:
            os.unlink(path)

    def test_currency_defaults_to_the_product_currency(self):
        payload = {"products": [{
            "id": "a", "currency": "SAR",
            "listings": [{"competitor": "noon", "url": "https://x"}],
        }]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            json.dump(payload, handle)
            path = handle.name
        try:
            watchlist = load_watchlist(path)
        finally:
            os.unlink(path)
        self.assertEqual(watchlist.products[0].listings[0].currency, "SAR")


if __name__ == "__main__":
    unittest.main()

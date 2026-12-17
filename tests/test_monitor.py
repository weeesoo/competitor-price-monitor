import os
import tempfile
import unittest
from datetime import datetime

from price_monitor.config import load_watchlist
from price_monitor.fetcher import FetchError, FixtureFetcher
from price_monitor.models import Listing, Product
from price_monitor.monitor import run_round
from price_monitor.storage import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
WATCHLIST = os.path.join(ROOT, "config", "watchlist.json")


class RecordingSink:
    def __init__(self):
        self.alerts = []

    def send(self, alert):
        self.alerts.append(alert)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "prices.db"))
        self.watchlist = load_watchlist(WATCHLIST)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def round_one(self, when=datetime(2026, 12, 16, 9, 0)):
        return run_round(
            self.watchlist, FixtureFetcher(os.path.join(SAMPLES, "round-1")),
            self.store, "round-1", now=when,
        )

    def round_two(self, when=datetime(2026, 12, 17, 9, 0)):
        return run_round(
            self.watchlist,
            FixtureFetcher(os.path.join(SAMPLES, "round-2"), fallback=os.path.join(SAMPLES, "round-1")),
            self.store, "round-2", now=when,
        )

    def test_first_round_records_every_listing(self):
        result = self.round_one()
        self.assertEqual(result.offer_count, 8)
        self.assertEqual(len(result.errors), 0)
        self.assertTrue(all(alert.kind == "new_listing" for alert in result.alerts))

    def test_second_round_finds_the_four_real_changes(self):
        self.round_one()
        result = self.round_two()
        kinds = sorted(alert.kind for alert in result.alerts)
        self.assertEqual(kinds, ["back_in_stock", "out_of_stock", "price_down", "price_up"])
        messages = " ".join(alert.message_ar for alert in result.alerts)
        self.assertIn("جوميا", messages)
        self.assertIn("إكسترا", messages)

    def test_repeating_the_same_round_is_silent(self):
        self.round_one()
        self.round_two()
        again = self.round_two(when=datetime(2026, 12, 17, 10, 0))
        self.assertEqual(again.alerts, [])

    def test_a_new_change_after_the_cooldown_alerts_again(self):
        self.round_one()
        self.round_two()
        # The shop puts its prices back up two days later: a new change, so the
        # cooldown has expired and the alerts must fire again.
        back = run_round(
            self.watchlist, FixtureFetcher(os.path.join(SAMPLES, "round-1")),
            self.store, "round-3", now=datetime(2026, 12, 19, 9, 0),
        )
        self.assertEqual(len(back.alerts), 4)

    def test_missing_page_is_reported_not_crashed(self):
        product = Product("p", "منتج", "Product", 10.0, "EGP", (Listing("ghost", "https://x/y", "EGP"),))
        watchlist = type(self.watchlist)(settings=self.watchlist.settings, products=[product])
        result = run_round(watchlist, FixtureFetcher(os.path.join(SAMPLES, "round-1")), self.store, "bad")
        self.assertEqual(result.offer_count, 0)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.alerts[0].kind, "parse_failure")

    def test_dispatcher_receives_the_alerts(self):
        from price_monitor.alerts import Dispatcher

        sink = RecordingSink()
        self.round_one()
        result = run_round(
            self.watchlist,
            FixtureFetcher(os.path.join(SAMPLES, "round-2"), fallback=os.path.join(SAMPLES, "round-1")),
            self.store, "round-2", now=datetime(2026, 12, 17, 9, 0),
            dispatcher=Dispatcher([sink]),
        )
        self.assertEqual(len(sink.alerts), len(result.alerts))
        self.assertEqual(len(sink.alerts), 4)

    def test_history_is_kept_for_every_listing(self):
        self.round_one()
        self.round_two()
        history = self.store.history("stand-3in1", "jumia")
        self.assertEqual([h.price for h in history], [119.0, 149.0])


class FetcherTests(unittest.TestCase):
    def test_fixture_fallback(self):
        product = Product("stand-3in1", "x", "x", 1.0, "EGP", ())
        listing = Listing("noon", "https://noon/x", "EGP")
        fetcher = FixtureFetcher(os.path.join(SAMPLES, "round-2"), fallback=os.path.join(SAMPLES, "round-1"))
        html = fetcher.fetch(product, listing)
        self.assertIn("129.00", html)

    def test_missing_fixture_raises(self):
        product = Product("nope", "x", "x", 1.0, "EGP", ())
        listing = Listing("noon", "https://noon/x", "EGP")
        with self.assertRaises(FetchError):
            FixtureFetcher(os.path.join(SAMPLES, "round-1")).fetch(product, listing)


if __name__ == "__main__":
    unittest.main()

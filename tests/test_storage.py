import os
import tempfile
import unittest

from price_monitor.models import Alert, Snapshot
from price_monitor.storage import Store


def snapshot(price=129.0, competitor="noon", product_id="stand-3in1"):
    return Snapshot(
        product_id=product_id, competitor=competitor, price=price, currency="EGP",
        in_stock=True, title="x", method="jsonld", captured_at="2026-12-17T09:00:00",
    )


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "prices.db"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_snapshot_round_trip(self):
        saved = self.store.add_snapshot(snapshot(), "run-1")
        self.assertIsNotNone(saved.id)
        latest = self.store.latest("stand-3in1", "noon")
        self.assertEqual(latest.price, 129.0)
        self.assertTrue(latest.in_stock)

    def test_previous_snapshot_by_id(self):
        first = self.store.add_snapshot(snapshot(149.0), "run-1")
        second = self.store.add_snapshot(snapshot(119.0), "run-2")
        previous = self.store.latest("stand-3in1", "noon", before_id=second.id)
        self.assertEqual(previous.id, first.id)
        self.assertEqual(previous.price, 149.0)

    def test_unknown_stock_is_stored_as_null(self):
        self.store.add_snapshot(Snapshot("p", "c", 10.0, "EGP", None, "x", "text", "2026-12-17T09:00:00"))
        self.assertIsNone(self.store.latest("p", "c").in_stock)

    def test_alerts_and_cooldown(self):
        alert = Alert(
            kind="price_down", product_id="stand-3in1", competitor="noon",
            message_ar="نزل", created_at="2026-12-17T09:00:00",
        )
        self.store.add_alert(alert, "run-1")
        self.assertTrue(
            self.store.has_recent_alert("stand-3in1", "noon", "price_down", "2026-12-17T00:00:00")
        )
        self.assertFalse(
            self.store.has_recent_alert("stand-3in1", "noon", "price_down", "2026-12-18T00:00:00")
        )
        self.assertFalse(
            self.store.has_recent_alert("stand-3in1", "noon", "price_up", "2026-12-17T00:00:00")
        )

    def test_alerts_for_run(self):
        self.store.add_alert(
            Alert(kind="out_of_stock", product_id="p", competitor="c", message_ar="خلص",
                  created_at="2026-12-17T09:00:00"), "run-7"
        )
        alerts = self.store.alerts_for_run("run-7")
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].kind, "out_of_stock")

    def test_history_is_newest_first(self):
        self.store.add_snapshot(snapshot(129.0), "run-1")
        self.store.add_snapshot(snapshot(119.0), "run-2")
        history = self.store.history("stand-3in1", "noon")
        self.assertEqual([h.price for h in history], [119.0, 129.0])


if __name__ == "__main__":
    unittest.main()

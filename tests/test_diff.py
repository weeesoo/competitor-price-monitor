import unittest

from price_monitor.diff import (
    BACK_IN_STOCK, NEW_LISTING, OUT_OF_STOCK, PRICE_DOWN, PRICE_UP, detect, percent_change,
)
from price_monitor.models import Product, Settings, Snapshot

PRODUCT = Product(
    id="stand-3in1", name_ar="ستاند", name_en="Stand", my_price=135.0, currency="EGP", listings=(),
)
SETTINGS = Settings(min_change_percent=1.0, min_change_absolute=1.0)


def snapshot(price, in_stock=True, competitor="jumia"):
    return Snapshot(
        product_id=PRODUCT.id, competitor=competitor, price=price, currency="EGP",
        in_stock=in_stock, title="x", method="jsonld", captured_at="2026-12-17T09:00:00",
    )


class PriceDiffTests(unittest.TestCase):
    def test_first_snapshot_is_a_new_listing(self):
        alerts = detect(None, snapshot(129.0), PRODUCT, SETTINGS)
        self.assertEqual([a.kind for a in alerts], [NEW_LISTING])
        self.assertEqual(alerts[0].severity, "info")

    def test_price_drop_undercutting_us_is_critical(self):
        alerts = detect(snapshot(149.0), snapshot(119.0), PRODUCT, SETTINGS)
        self.assertEqual([a.kind for a in alerts], [PRICE_DOWN])
        self.assertEqual(alerts[0].severity, "critical")
        self.assertIn("أقل من سعرنا", alerts[0].message_ar)
        self.assertIn("جوميا", alerts[0].message_ar)

    def test_price_drop_above_our_price_is_only_a_warning(self):
        alerts = detect(snapshot(200.0), snapshot(160.0), PRODUCT, SETTINGS)
        self.assertEqual(alerts[0].severity, "warning")

    def test_price_increase(self):
        alerts = detect(snapshot(189.0), snapshot(205.0), PRODUCT, SETTINGS)
        self.assertEqual([a.kind for a in alerts], [PRICE_UP])

    def test_tiny_change_is_ignored(self):
        alerts = detect(snapshot(129.0), snapshot(129.2), PRODUCT, SETTINGS)
        self.assertEqual(alerts, [])

    def test_percentage_threshold_alone_is_not_enough(self):
        settings = Settings(min_change_percent=1.0, min_change_absolute=50.0)
        alerts = detect(snapshot(129.0), snapshot(100.0), PRODUCT, settings)
        self.assertEqual(alerts, [])

    def test_percent_change_helper(self):
        self.assertAlmostEqual(percent_change(149.0, 119.0), -20.13, places=2)


class StockDiffTests(unittest.TestCase):
    def test_out_of_stock(self):
        alerts = detect(snapshot(129.0, True), snapshot(129.0, False), PRODUCT, SETTINGS)
        self.assertEqual([a.kind for a in alerts], [OUT_OF_STOCK])

    def test_back_in_stock(self):
        alerts = detect(snapshot(129.0, False), snapshot(129.0, True), PRODUCT, SETTINGS)
        self.assertEqual([a.kind for a in alerts], [BACK_IN_STOCK])

    def test_unknown_stock_does_not_alert(self):
        alerts = detect(snapshot(129.0, None), snapshot(129.0, False), PRODUCT, SETTINGS)
        self.assertEqual(alerts, [])

    def test_price_and_stock_can_alert_together(self):
        alerts = detect(snapshot(149.0, True), snapshot(119.0, False), PRODUCT, SETTINGS)
        self.assertEqual(sorted(a.kind for a in alerts), sorted([PRICE_DOWN, OUT_OF_STOCK]))


if __name__ == "__main__":
    unittest.main()

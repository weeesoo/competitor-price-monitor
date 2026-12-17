import os
import unittest

from price_monitor.parsers import (
    detect_currency, extract_offer, from_jsonld, from_microdata, from_text, parse_price,
)
from price_monitor.sites import rules_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")


def page(round_name, competitor, product):
    path = os.path.join(SAMPLES, round_name, competitor, f"{product}.html")
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class PriceTests(unittest.TestCase):
    def test_plain_and_thousands(self):
        self.assertEqual(parse_price("129.00"), 129.0)
        self.assertEqual(parse_price("1,299.50"), 1299.5)
        self.assertEqual(parse_price("1.299,50"), 1299.5)

    def test_arabic_indic_digits(self):
        self.assertEqual(parse_price("١٤٩"), 149.0)
        self.assertEqual(parse_price("٨٥ جنيه"), 85.0)

    def test_thousands_with_dot(self):
        self.assertEqual(parse_price("1.299"), 1299.0)

    def test_rubbish_returns_none(self):
        self.assertIsNone(parse_price("غير متوفر"))
        self.assertIsNone(parse_price(""))
        self.assertIsNone(parse_price(None))

    def test_currency_detection(self):
        self.assertEqual(detect_currency("129 ج.م"), "EGP")
        self.assertEqual(detect_currency("189 ر.س"), "SAR")
        self.assertEqual(detect_currency("AED 45"), "AED")
        self.assertIsNone(detect_currency("45"))


class StrategyTests(unittest.TestCase):
    def test_jsonld_is_preferred(self):
        offer = extract_offer(page("round-1", "noon", "stand-3in1"), rules_for("https://www.noon.com/x"))
        self.assertEqual(offer.price, 129.0)
        self.assertEqual(offer.method, "jsonld")
        self.assertTrue(offer.in_stock)

    def test_jsonld_reports_out_of_stock(self):
        offer = extract_offer(page("round-1", "noon", "cable-usbc"))
        self.assertFalse(offer.in_stock)
        self.assertEqual(offer.price, 79.0)

    def test_microdata(self):
        offer = extract_offer(page("round-1", "jumia", "stand-3in1"))
        self.assertEqual(offer.price, 149.0)
        self.assertEqual(offer.currency, "EGP")
        self.assertEqual(offer.method, "microdata")

    def test_meta_tags(self):
        offer = extract_offer(page("round-1", "amazon_eg", "stand-3in1"))
        self.assertEqual(offer.price, 119.99)
        self.assertEqual(offer.method, "meta")

    def test_site_rules_when_there_is_no_structured_data(self):
        offer = extract_offer(
            page("round-1", "extra_sa", "powerbank-20k"), rules_for("https://www.extra.com/en-sa/x")
        )
        self.assertEqual(offer.price, 189.0)
        self.assertEqual(offer.currency, "SAR")
        self.assertEqual(offer.method, "rules")

    def test_text_fallback_reads_arabic_price(self):
        offer = extract_offer(page("round-1", "jumia", "cable-usbc"))
        self.assertEqual(offer.price, 85.0)
        self.assertEqual(offer.method, "text")
        self.assertTrue(offer.in_stock)

    def test_broken_jsonld_falls_through_to_microdata(self):
        html = """
        <html><body>
        <script type="application/ld+json">{ this is not json }</script>
        <div itemscope itemtype="https://schema.org/Offer">
          <span itemprop="price" content="250.00">٢٥٠</span>
          <meta itemprop="priceCurrency" content="EGP">
        </div>
        </body></html>
        """
        offer = extract_offer(html)
        self.assertEqual(offer.price, 250.0)
        self.assertEqual(offer.method, "microdata")

    def test_page_without_any_price(self):
        offer = extract_offer("<html><body><h1>منتج</h1><p>قريباً</p></body></html>")
        self.assertIsNone(offer.price)
        self.assertFalse(offer.ok)

    def test_every_sample_page_yields_a_price(self):
        expected = {
            ("round-1", "noon", "stand-3in1"): 129.0,
            ("round-1", "noon", "cable-usbc"): 79.0,
            ("round-1", "noon", "powerbank-20k"): 179.0,
            ("round-1", "jumia", "stand-3in1"): 149.0,
            ("round-1", "jumia", "cable-usbc"): 85.0,
            ("round-1", "amazon_eg", "stand-3in1"): 119.99,
            ("round-1", "amazon_eg", "cable-usbc"): 69.0,
            ("round-1", "extra_sa", "powerbank-20k"): 189.0,
        }
        for (round_name, competitor, product), price in expected.items():
            offer = extract_offer(page(round_name, competitor, product))
            self.assertAlmostEqual(offer.price, price, places=2, msg=f"{competitor}/{product}")


class StockTests(unittest.TestCase):
    def test_arabic_out_of_stock_marker(self):
        offer = extract_offer("<html><body><p>غير متوفر حالياً</p><p>129 ج.م</p></body></html>")
        self.assertFalse(offer.in_stock)

    def test_add_to_cart_means_in_stock(self):
        offer = extract_offer("<html><body><button>أضف إلى السلة</button><p>129 ج.م</p></body></html>")
        self.assertTrue(offer.in_stock)


if __name__ == "__main__":
    unittest.main()

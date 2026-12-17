import json
import os
import tempfile
import unittest
from datetime import datetime

from price_monitor.config import load_watchlist
from price_monitor.fetcher import FixtureFetcher
from price_monitor.monitor import run_round
from price_monitor.report import render_markdown, write_alerts_jsonl
from price_monitor.storage import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
WATCHLIST = os.path.join(ROOT, "config", "watchlist.json")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "prices.db"))
        self.watchlist = load_watchlist(WATCHLIST)
        run_round(
            self.watchlist, FixtureFetcher(os.path.join(SAMPLES, "round-1")),
            self.store, "round-1", now=datetime(2026, 12, 16, 9, 0),
        )
        self.result = run_round(
            self.watchlist,
            FixtureFetcher(os.path.join(SAMPLES, "round-2"), fallback=os.path.join(SAMPLES, "round-1")),
            self.store, "round-2", now=datetime(2026, 12, 17, 9, 0),
        )
        self.markdown = render_markdown(self.watchlist, self.result, self.store, generated_at=datetime(2026, 12, 17, 9, 5))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_header_and_summary(self):
        self.assertIn("# تقرير أسعار المنافسين", self.markdown)
        self.assertIn("## الملخص", self.markdown)
        self.assertIn("ستاند موبايل قابل للطي 3 في 1", self.markdown)

    def test_cheapest_competitor_is_named(self):
        self.assertIn("جوميا", self.markdown)
        self.assertIn("أرخص بـ", self.markdown)

    def test_alerts_section_lists_all_four(self):
        self.assertIn("## التنبيهات", self.markdown)
        self.assertIn("انخفاض سعر", self.markdown)
        self.assertIn("نفاد مخزون", self.markdown)
        self.assertIn("رجوع للمخزون", self.markdown)
        self.assertIn("ارتفاع سعر", self.markdown)

    def test_parse_method_is_shown(self):
        self.assertIn("jsonld", self.markdown)
        self.assertIn("microdata", self.markdown)

    def test_arabic_digits_in_tables(self):
        self.assertIn("١٣٥", self.markdown)

    def test_jsonl_export(self):
        path = write_alerts_jsonl(os.path.join(self.tmp.name, "alerts.jsonl"), self.result)
        rows = [json.loads(line) for line in open(path, encoding="utf-8")]
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["severity"], "critical")
        self.assertTrue(rows[0]["message"])


if __name__ == "__main__":
    unittest.main()

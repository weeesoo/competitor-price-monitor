import unittest

from price_monitor.dom import parse_html


HTML = """
<html><body>
  <div id="main" class="page wide">
    <h1 class="title">ستاند</h1>
    <div class="price"><span class="now">129</span><span class="cur">ج.م</span></div>
    <script type="application/ld+json">{"a": 1}</script>
  </div>
</body></html>
"""


class DomTests(unittest.TestCase):
    def setUp(self):
        self.dom = parse_html(HTML)

    def test_find_by_class(self):
        node = self.dom.find("span", **{"class": "now"})
        self.assertEqual(node.text(), "129")

    def test_find_by_id(self):
        self.assertEqual(self.dom.find(id="main").get("class"), "page wide")

    def test_find_all(self):
        self.assertEqual(len(self.dom.find_all("span")), 2)

    def test_text_skips_script(self):
        self.assertNotIn('"a"', self.dom.find(id="main").text())

    def test_raw_text_keeps_script_for_jsonld(self):
        self.assertIn('"a": 1', self.dom.find(id="main").raw_text())

    def test_missing_node_returns_none(self):
        self.assertIsNone(self.dom.find("table", **{"class": "nope"}))

    def test_unclosed_tags_do_not_crash(self):
        dom = parse_html("<div><span>1<div>2")
        self.assertTrue(dom.find_all("div"))


if __name__ == "__main__":
    unittest.main()

"""Turn a product page into a price, a currency and a stock state.

Four extraction strategies run in order, cheapest and most reliable first:

1. **JSON-LD** - the ``schema.org/Product`` block most Gulf stores already ship
   for Google Shopping.  It is the only source that is unambiguous.
2. **Meta tags** - ``product:price:amount`` and friends, used by Amazon.
3. **Microdata** - ``itemprop="price"`` attributes, used by Jumia and older
   Magento shops.
4. **Site rules** - a class or id from ``sites.py`` for shops that publish
   neither.
5. **Text fallback** - the last resort: a number next to "جنيه" / "ر.س" / "SAR"
   in the visible text.

Each strategy also reports which one produced the value, so a broken selector is
visible in the report instead of silently returning the wrong number.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .dom import Node, parse_html

CURRENCY_PATTERNS = {
    "EGP": ("egp", "ج.م", "ج م", "جنيه", "جنية", "جنيهًا", "le"),
    "SAR": ("sar", "ر.س", "رس", "ريال", "ريالًا"),
    "AED": ("aed", "د.إ", "درهم", "دراهم"),
    "USD": ("usd", "$"),
}

OUT_OF_STOCK_MARKERS = (
    "غير متوفر", "غير متاح", "نفدت الكمية", "نفد المخزون", "انتهى من المخزن",
    "out of stock", "sold out", "unavailable", "currently unavailable",
)
IN_STOCK_MARKERS = (
    "أضف إلى السلة", "أضف للسلة", "متوفر في المخزون", "متوفر", "in stock",
    "add to cart", "add to basket",
)

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


@dataclass
class Offer:
    price: float | None = None
    currency: str | None = None
    in_stock: bool | None = None
    title: str | None = None
    method: str = "none"
    evidence: str = ""
    strategies: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.price is not None or self.in_stock is not None


def parse_price(raw: str | None) -> float | None:
    """Read a price written the way Gulf and Egyptian shops write it."""
    if raw is None:
        return None
    text = str(raw).translate(_DIGITS)
    text = text.replace("\u00a0", " ").replace("\u202f", " ").strip()
    match = re.search(r"\d[\d.,\s]*\d|\d", text)
    if not match:
        return None
    number = match.group().replace(" ", "")
    if "," in number and "." in number:
        if number.rfind(",") > number.rfind("."):
            number = number.replace(".", "").replace(",", ".")
        else:
            number = number.replace(",", "")
    elif "," in number:
        head, _, tail = number.rpartition(",")
        number = number.replace(",", "") if len(tail) == 3 and len(head) >= 1 else number.replace(",", ".")
    elif "." in number:
        head, _, tail = number.rpartition(".")
        if len(tail) == 3 and len(head) >= 1 and head.isdigit():
            number = number.replace(".", "")
    try:
        value = float(number)
    except ValueError:
        return None
    return value if value > 0 else None


def detect_currency(text: str | None) -> str | None:
    if not text:
        return None
    lowered = str(text).translate(_DIGITS).lower()
    for code, patterns in CURRENCY_PATTERNS.items():
        for pattern in patterns:
            if pattern.isascii():
                if re.search(rf"(?<![a-z]){re.escape(pattern)}(?![a-z])", lowered):
                    return code
            elif pattern in lowered:
                return code
    return None


def _stock_from_text(text: str) -> bool | None:
    lowered = text.translate(_DIGITS).lower()
    for marker in OUT_OF_STOCK_MARKERS:
        if marker in lowered:
            return False
    for marker in IN_STOCK_MARKERS:
        if marker in lowered:
            return True
    return None


def _availability_value(value: str | None) -> bool | None:
    if not value:
        return None
    lowered = value.lower()
    if any(word in lowered for word in ("outofstock", "out of stock", "soldout", "sold out", "discontinued")):
        return False
    if any(word in lowered for word in ("instock", "in stock", "onlineonly", "limitedavailability")):
        return True
    return None


# --------------------------------------------------------------- strategies --

def _walk_json(node, depth: int = 0):
    if depth > 8:
        return
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk_json(value, depth + 1)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_json(item, depth + 1)


def from_jsonld(dom: Node) -> Offer | None:
    for script in dom.find_all("script"):
        if "ld+json" not in (script.get("type") or "").lower():
            continue
        raw = script.raw_text().strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for node in _walk_json(data):
            types = node.get("@type")
            types = types if isinstance(types, list) else [types]
            if not any(t in ("Product", "ProductGroup", "Offer", "AggregateOffer") for t in types if t):
                continue
            offer: dict = node
            if node.get("@type") in ("Product", "ProductGroup"):
                nested = node.get("offers") or node.get("offers", {})
                if isinstance(nested, list) and nested:
                    offer = nested[0]
                elif isinstance(nested, dict):
                    offer = nested
            price = offer.get("price") or offer.get("lowPrice")
            if price is None and isinstance(offer.get("priceSpecification"), dict):
                price = offer["priceSpecification"].get("price")
            if price is None:
                continue
            return Offer(
                price=parse_price(price),
                currency=(offer.get("priceCurrency") or "").upper() or None,
                in_stock=_availability_value(offer.get("availability")),
                title=node.get("name") if isinstance(node.get("name"), str) else None,
                method="jsonld",
                evidence=f'"price": "{price}"',
            )
    return None


def from_meta(dom: Node) -> Offer | None:
    meta: dict[str, str] = {}
    for node in dom.find_all("meta"):
        key = (node.get("property") or node.get("name") or "").lower()
        if key:
            meta[key] = node.get("content")
    price = None
    for key in ("product:price:amount", "og:price:amount", "twitter:data1", "price"):
        if meta.get(key):
            price = meta[key]
            break
    if price is None:
        return None
    currency = None
    for key in ("product:price:currency", "og:price:currency", "price:currency"):
        if meta.get(key):
            currency = meta[key].upper()
            break
    stock = None
    for key in ("product:availability", "og:availability"):
        if meta.get(key):
            stock = _availability_value(meta[key])
            if stock is not None:
                break
    title = meta.get("og:title")
    return Offer(
        price=parse_price(price), currency=currency, in_stock=stock, title=title,
        method="meta", evidence=f"{key}={price}",
    )


def from_microdata(dom: Node) -> Offer | None:
    price_node = dom.find(**{"itemprop": "price"})
    if price_node is None:
        return None
    raw = price_node.get("content") or price_node.text()
    if not raw:
        return None
    currency_node = dom.find(**{"itemprop": "priceCurrency"})
    currency = None
    if currency_node is not None:
        currency = (currency_node.get("content") or currency_node.text()).upper() or None
    stock = None
    availability_node = dom.find(**{"itemprop": "availability"})
    if availability_node is not None:
        stock = _availability_value(availability_node.get("href") or availability_node.get("content") or "")
    title_node = dom.find(**{"itemprop": "name"})
    return Offer(
        price=parse_price(raw),
        currency=currency,
        in_stock=stock,
        title=title_node.text() if title_node else None,
        method="microdata",
        evidence=f'itemprop="price" content="{price_node.get("content") or raw}"',
    )


def from_rules(dom: Node, rules: dict) -> Offer | None:
    if not rules:
        return None
    price_text = _first_match(dom, rules.get("price", []))
    if not price_text:
        return None
    currency_text = _first_match(dom, rules.get("currency", [])) or price_text
    stock_text = _first_match(dom, rules.get("stock", []))
    return Offer(
        price=parse_price(price_text),
        currency=detect_currency(currency_text),
        in_stock=_stock_from_text(stock_text) if stock_text else None,
        title=_first_match(dom, rules.get("title", [])),
        method="rules",
        evidence=price_text[:80],
    )


def _first_match(dom: Node, selectors: list[dict]) -> str | None:
    for selector in selectors:
        node = dom.find(**selector)
        if node is None:
            continue
        text = node.get("content") or node.text()
        if text:
            return text
    return None


def from_text(dom: Node) -> Offer | None:
    body = dom.find("body") or dom
    text = body.text()
    if not text:
        return None
    currency_re = "|".join(
        re.escape(pattern) for patterns in CURRENCY_PATTERNS.values() for pattern in patterns
    )
    patterns = [
        rf"(\d[\d.,]*)\s*(?:{currency_re})",
        rf"(?:{currency_re})\s*(\d[\d.,]*)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            snippet = text[max(0, match.start() - 40): match.end() + 40].strip()
            return Offer(
                price=parse_price(match.group(1)),
                currency=detect_currency(match.group()),
                in_stock=_stock_from_text(text),
                method="text",
                evidence=snippet[:120],
            )
    return None


STRATEGIES = (from_jsonld, from_meta, from_microdata)


def extract_offer(html: str, rules: dict | None = None) -> Offer:
    """Run every strategy and merge what each one found."""
    dom = parse_html(html)
    offer = Offer()

    candidates: list[Offer] = []
    for strategy in STRATEGIES:
        found = strategy(dom)
        if found:
            candidates.append(found)
    rule_offer = from_rules(dom, rules or {})
    if rule_offer:
        candidates.append(rule_offer)
    text_offer = from_text(dom)
    if text_offer:
        candidates.append(text_offer)

    for candidate in candidates:
        offer.strategies.append(candidate.method)
        if offer.price is None and candidate.price is not None:
            offer.price = candidate.price
            offer.method = candidate.method
            offer.evidence = candidate.evidence
        if offer.currency is None and candidate.currency:
            offer.currency = candidate.currency
        if offer.in_stock is None and candidate.in_stock is not None:
            offer.in_stock = candidate.in_stock
        if offer.title is None and candidate.title:
            offer.title = candidate.title

    if offer.price is not None and offer.currency is None:
        # Last chance: a currency word anywhere on the page.
        offer.currency = detect_currency(dom.text())
    return offer

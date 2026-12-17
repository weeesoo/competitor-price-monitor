"""Per-shop extraction rules.

Most shops publish structured data and never reach this file.  These rules cover
the ones that do not, and they are deliberately data, not code: adding a shop is
one entry, and a client can keep their own file.
"""
from __future__ import annotations

from urllib.parse import urlparse

SITE_RULES: dict[str, dict] = {
    "extra.com": {
        "price": [{"class": "priceNow"}, {"class": "product-price"}],
        "currency": [{"class": "currency"}],
        "stock": [{"class": "availability"}],
        "title": [{"class": "product-name"}],
    },
    "noon.com": {
        "price": [{"class": "priceNow"}],
        "currency": [{"class": "currency"}],
        "stock": [{"class": "stockStatus"}],
        "title": [{"class": "productTitle"}],
    },
    "jumia.com.eg": {
        "price": [{"class": "price"}],
        "stock": [{"class": "stock"}],
        "title": [{"class": "name"}],
    },
    "amazon.eg": {
        "price": [{"class": "a-offscreen"}],
        "stock": [{"id": "availability"}],
        "title": [{"id": "productTitle"}],
    },
}


def domain_of(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def rules_for(url: str) -> dict:
    host = domain_of(url)
    for pattern, rules in SITE_RULES.items():
        if host == pattern or host.endswith("." + pattern):
            return rules
    return {}

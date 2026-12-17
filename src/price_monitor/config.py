"""Load and validate the watchlist."""
from __future__ import annotations

import json
from pathlib import Path

from .models import Listing, Product, Settings, Watchlist


class ConfigError(ValueError):
    pass


def load_watchlist(path: str | Path) -> Watchlist:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    settings_raw = raw.get("settings", {})
    settings = Settings(
        currency_default=settings_raw.get("currency_default", "EGP"),
        min_change_percent=float(settings_raw.get("min_change_percent", 1.0)),
        min_change_absolute=float(settings_raw.get("min_change_absolute", 1.0)),
        alert_cooldown_hours=int(settings_raw.get("alert_cooldown_hours", 12)),
        timezone=settings_raw.get("timezone", "Africa/Cairo"),
    )

    products: list[Product] = []
    seen: set[str] = set()
    for entry in raw.get("products", []):
        product_id = entry.get("id")
        if not product_id:
            raise ConfigError("كل منتج لازم يكون له id")
        if product_id in seen:
            raise ConfigError(f"id مكرر: {product_id}")
        seen.add(product_id)
        listings = []
        for listing in entry.get("listings", []):
            competitor = listing.get("competitor")
            url = listing.get("url")
            if not competitor or not url:
                raise ConfigError(f"{product_id}: كل متجر لازم يكون له اسم ورابط")
            listings.append(
                Listing(
                    competitor=competitor,
                    url=url,
                    currency=listing.get("currency", entry.get("currency", settings.currency_default)),
                )
            )
        if not listings:
            raise ConfigError(f"{product_id}: مفيش متاجر للمتابعة")
        products.append(
            Product(
                id=product_id,
                name_ar=entry.get("name_ar", product_id),
                name_en=entry.get("name_en", product_id),
                my_price=float(entry.get("my_price", 0)),
                currency=entry.get("currency", settings.currency_default),
                listings=tuple(listings),
            )
        )
    if not products:
        raise ConfigError("ملف المتابعة فاضي: ضيف منتج واحد على الأقل")
    return Watchlist(settings=settings, products=products)

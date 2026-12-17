"""The data the monitor moves around."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Listing:
    competitor: str
    url: str
    currency: str


@dataclass(frozen=True)
class Product:
    id: str
    name_ar: str
    name_en: str
    my_price: float
    currency: str
    listings: tuple[Listing, ...]

    @property
    def label(self) -> str:
        return self.name_ar


@dataclass(frozen=True)
class Settings:
    currency_default: str = "EGP"
    min_change_percent: float = 1.0
    min_change_absolute: float = 1.0
    alert_cooldown_hours: int = 12
    timezone: str = "Africa/Cairo"


@dataclass
class Watchlist:
    settings: Settings
    products: list[Product] = field(default_factory=list)

    def product(self, product_id: str) -> Product:
        for product in self.products:
            if product.id == product_id:
                return product
        raise KeyError(product_id)

    def listings(self):
        for product in self.products:
            for listing in product.listings:
                yield product, listing


@dataclass
class Snapshot:
    product_id: str
    competitor: str
    price: float | None
    currency: str | None
    in_stock: bool | None
    title: str | None
    method: str
    captured_at: str
    source: str = ""
    id: int | None = None


@dataclass
class Alert:
    kind: str
    product_id: str
    competitor: str
    message_ar: str
    old_value: str = ""
    new_value: str = ""
    severity: str = "warning"     # info | warning | critical
    created_at: str = ""


@dataclass
class RunResult:
    run_id: str
    label: str
    snapshots: list[Snapshot] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def offer_count(self) -> int:
        return len(self.snapshots)

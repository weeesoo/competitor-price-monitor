"""Decide what changed enough to tell a person about.

A monitor that alerts on every scrape is a monitor nobody reads.  Three rules
keep the noise down: a change must clear both an absolute and a percentage
threshold, a stock alert needs a real transition, and the same alert for the
same listing is suppressed for a cooldown window (handled in the engine, which
owns the history).
"""
from __future__ import annotations

from .formatting import competitor_name, money, percent
from .models import Alert, Product, Settings, Snapshot

PRICE_DOWN = "price_down"
PRICE_UP = "price_up"
OUT_OF_STOCK = "out_of_stock"
BACK_IN_STOCK = "back_in_stock"
NEW_LISTING = "new_listing"
PARSE_FAILURE = "parse_failure"

KIND_LABELS = {
    PRICE_DOWN: "انخفاض سعر",
    PRICE_UP: "ارتفاع سعر",
    OUT_OF_STOCK: "نفاد مخزون",
    BACK_IN_STOCK: "رجوع للمخزون",
    NEW_LISTING: "أول رصد",
    PARSE_FAILURE: "تعذّر القراءة",
}


def percent_change(old: float, new: float) -> float:
    if not old:
        return 0.0
    return (new - old) / old * 100


def detect(
    previous: Snapshot | None,
    current: Snapshot,
    product: Product,
    settings: Settings,
    created_at: str = "",
) -> list[Alert]:
    alerts: list[Alert] = []
    name = product.label
    currency = current.currency or (previous.currency if previous else None)

    if previous is None:
        if current.price is not None:
            alerts.append(
                Alert(
                    kind=NEW_LISTING,
                    product_id=product.id,
                    competitor=current.competitor,
                    message_ar=(
                        f"أول رصد لسعر «{name}» عند {competitor_name(current.competitor)}: "
                        f"{money(current.price, currency)}"
                    ),
                    new_value=f"{current.price}",
                    severity="info",
                    created_at=created_at,
                )
            )
        return alerts

    if previous.price is not None and current.price is not None:
        delta = current.price - previous.price
        change = percent_change(previous.price, current.price)
        if abs(delta) >= settings.min_change_absolute and abs(change) >= settings.min_change_percent:
            kind = PRICE_DOWN if delta < 0 else PRICE_UP
            direction = "نزل" if delta < 0 else "طلع"
            undercuts = current.price < product.my_price
            alerts.append(
                Alert(
                    kind=kind,
                    product_id=product.id,
                    competitor=current.competitor,
                    message_ar=(
                        f"{direction} سعر «{name}» عند {competitor_name(current.competitor)} من "
                        f"{money(previous.price, currency)} إلى {money(current.price, currency)} "
                        f"({percent(change)})"
                        + (" — أقل من سعرنا" if kind == PRICE_DOWN and undercuts else "")
                    ),
                    old_value=f"{previous.price}",
                    new_value=f"{current.price}",
                    severity="critical" if kind == PRICE_DOWN and undercuts else "warning",
                    created_at=created_at,
                )
            )

    if previous.in_stock is not None and current.in_stock is not None:
        if previous.in_stock and not current.in_stock:
            alerts.append(
                Alert(
                    kind=OUT_OF_STOCK,
                    product_id=product.id,
                    competitor=current.competitor,
                    message_ar=f"خلص من المخزون: «{name}» عند {competitor_name(current.competitor)}",
                    old_value="in_stock",
                    new_value="out_of_stock",
                    severity="info",
                    created_at=created_at,
                )
            )
        elif not previous.in_stock and current.in_stock:
            alerts.append(
                Alert(
                    kind=BACK_IN_STOCK,
                    product_id=product.id,
                    competitor=current.competitor,
                    message_ar=f"رجع للمخزون: «{name}» عند {competitor_name(current.competitor)}",
                    old_value="out_of_stock",
                    new_value="in_stock",
                    severity="warning",
                    created_at=created_at,
                )
            )
    return alerts

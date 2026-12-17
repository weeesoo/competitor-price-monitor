"""One round of checking: fetch, parse, store, compare, alert."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from .alerts import Dispatcher
from .diff import PARSE_FAILURE, detect
from .fetcher import FetchError, Fetcher
from .models import Alert, RunResult, Snapshot, Watchlist
from .formatting import competitor_name
from .parsers import extract_offer
from .sites import rules_for
from .storage import Store


def new_run_id(now: datetime) -> str:
    return f"{now:%Y%m%dT%H%M%S}-{secrets.token_hex(2)}"


def run_round(
    watchlist: Watchlist,
    fetcher: Fetcher,
    store: Store,
    label: str = "manual",
    now: datetime | None = None,
    dispatcher: Dispatcher | None = None,
) -> RunResult:
    now = now or datetime.now()
    stamp = now.isoformat(timespec="seconds")
    run_id = new_run_id(now)
    store.start_run(run_id, label, stamp)
    result = RunResult(run_id=run_id, label=label)
    settings = watchlist.settings
    cooldown_from = (now - timedelta(hours=settings.alert_cooldown_hours)).isoformat(timespec="seconds")

    for product, listing in watchlist.listings():
        try:
            html = fetcher.fetch(product, listing)
        except FetchError as exc:
            result.errors.append(str(exc))
            result.alerts.extend(
                _record(
                    store,
                    Alert(
                        kind=PARSE_FAILURE,
                        product_id=product.id,
                        competitor=listing.competitor,
                        message_ar=f"تعذّر تحميل صفحة «{product.label}» عند {competitor_name(listing.competitor)}",
                        severity="warning",
                        created_at=stamp,
                    ),
                    run_id,
                    cooldown_from,
                )
            )
            continue

        offer = extract_offer(html, rules_for(listing.url))
        if offer.price is None and offer.in_stock is None:
            result.errors.append(
                f"{product.id}/{listing.competitor}: الصفحة اتقرأت لكن مفيش سعر ولا حالة مخزون "
                f"(الاستراتيجيات: {', '.join(offer.strategies) or 'لا شيء'})"
            )
            result.alerts.extend(
                _record(
                    store,
                    Alert(
                        kind=PARSE_FAILURE,
                        product_id=product.id,
                        competitor=listing.competitor,
                        message_ar=f"تعذّر قراءة سعر «{product.label}» عند {competitor_name(listing.competitor)}",
                        severity="warning",
                        created_at=stamp,
                    ),
                    run_id,
                    cooldown_from,
                )
            )
            continue

        previous = store.latest(product.id, listing.competitor)
        snapshot = store.add_snapshot(
            Snapshot(
                product_id=product.id,
                competitor=listing.competitor,
                price=offer.price,
                currency=offer.currency or listing.currency,
                in_stock=offer.in_stock,
                title=offer.title,
                method=offer.method,
                captured_at=stamp,
                source=listing.url,
            ),
            run_id,
        )
        result.snapshots.append(snapshot)
        for alert in detect(previous, snapshot, product, settings, created_at=stamp):
            result.alerts.extend(_record(store, alert, run_id, cooldown_from))

    store.finish_run(run_id, datetime.now().isoformat(timespec="seconds"), len(result.snapshots), len(result.alerts))
    if dispatcher:
        dispatcher.dispatch(result.alerts)
    return result


def _record(store: Store, alert: Alert, run_id: str, cooldown_from: str) -> list[Alert]:
    """Store the alert unless the same one fired inside the cooldown window."""
    if store.has_recent_alert(alert.product_id, alert.competitor, alert.kind, cooldown_from):
        return []
    store.add_alert(alert, run_id)
    return [alert]

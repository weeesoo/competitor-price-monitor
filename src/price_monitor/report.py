"""The daily report a shop owner actually reads."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .diff import KIND_LABELS, percent_change
from .formatting import arabic_digits, competitor_name, money, percent
from .models import RunResult, Snapshot, Watchlist
from .storage import Store


def _cheapest(snapshots: list[Snapshot], currency: str) -> Snapshot | None:
    candidates = [
        s for s in snapshots
        if s.price is not None and (s.currency or currency) == currency and s.in_stock is not False
    ]
    return min(candidates, key=lambda s: s.price) if candidates else None


def render_markdown(
    watchlist: Watchlist,
    result: RunResult,
    store: Store,
    generated_at: datetime | None = None,
) -> str:
    generated_at = generated_at or datetime.now()
    by_product: dict[str, list[Snapshot]] = {}
    for snapshot in result.snapshots:
        by_product.setdefault(snapshot.product_id, []).append(snapshot)

    lines: list[str] = []
    add = lines.append
    add("# تقرير أسعار المنافسين")
    add("")
    add(
        f"**آخر تشغيل:** {result.label} · {generated_at:%Y-%m-%d %H:%M} · "
        f"**منتجات:** {arabic_digits(len(watchlist.products))} · "
        f"**عروض مقروءة:** {arabic_digits(result.offer_count)} · "
        f"**تنبيهات:** {arabic_digits(len(result.alerts))}"
    )
    add("")

    add("## الملخص")
    add("")
    add("| المنتج | سعرنا | أرخص منافس | سعره | الفرق عن سعرنا | متاح عند |")
    add("|---|---|---|---|---|---|")
    for product in watchlist.products:
        snapshots = by_product.get(product.id, [])
        cheapest = _cheapest(snapshots, product.currency)
        in_stock = sum(1 for s in snapshots if s.in_stock)
        if cheapest is None:
            add(
                f"| {product.name_ar} | {money(product.my_price, product.currency)} | "
                f"— | — | — | {arabic_digits(in_stock)} من {arabic_digits(len(product.listings))} |"
            )
            continue
        change = percent_change(product.my_price, cheapest.price) if product.my_price else 0.0
        if product.my_price:
            delta = cheapest.price - product.my_price
            direction = "أرخص بـ" if delta < 0 else ("أغلى بـ" if delta > 0 else "نفس")
            gap = f"{direction} {money(abs(delta), product.currency)}".strip()
        else:
            gap = "—"
        add(
            f"| {product.name_ar} | {money(product.my_price, product.currency)} | "
            f"{competitor_name(cheapest.competitor)} | {money(cheapest.price, cheapest.currency)} | "
            f"{gap} ({percent(change)}) | {arabic_digits(in_stock)} من {arabic_digits(len(product.listings))} |"
        )
    add("")

    add("## التفاصيل")
    add("")
    for product in watchlist.products:
        snapshots = by_product.get(product.id, [])
        if not snapshots:
            continue
        add(f"### {product.name_ar}")
        add("")
        add(f"سعرنا: {money(product.my_price, product.currency)}")
        add("")
        add("| المنافس | السعر | التغيير | المخزون | طريقة القراءة |")
        add("|---|---|---|---|---|")
        for snapshot in sorted(snapshots, key=lambda s: (s.price is None, s.price or 0)):
            previous = store.latest(snapshot.product_id, snapshot.competitor, before_id=snapshot.id)
            if previous and previous.price and snapshot.price is not None:
                move = percent_change(previous.price, snapshot.price)
                change_text = "ثابت" if abs(move) < 0.05 else percent(move)
            else:
                change_text = "جديد"
            stock = "متوفر" if snapshot.in_stock else ("غير متوفر" if snapshot.in_stock is False else "غير معروف")
            add(
                f"| {competitor_name(snapshot.competitor)} | {money(snapshot.price, snapshot.currency)} | "
                f"{change_text} | {stock} | {snapshot.method} |"
            )
        add("")

    add("## التنبيهات")
    add("")
    if result.alerts:
        add("| النوع | الأهمية | الرسالة |")
        add("|---|---|---|")
        for alert in result.alerts:
            add(f"| {KIND_LABELS.get(alert.kind, alert.kind)} | {alert.severity} | {alert.message_ar} |")
    else:
        add("مفيش تغييرات تستاهل تنبيه في التشغيل ده.")
    add("")

    if result.errors:
        add("## جودة البيانات")
        add("")
        add("العروض دي اتخطت ومحتاجة ضبط في القواعد:")
        add("")
        for error in result.errors:
            add(f"- {error}")
        add("")

    add("## ملاحظة")
    add("")
    add(
        "الأرقام دي مرصودة من الصفحات العامة للمتاجر. راجع السعر قبل أي قرار تسعير، "
        "لأن المتاجر بتغير العروض والكوبونات على مدار اليوم."
    )
    add("")
    return "\n".join(lines)


def write_alerts_jsonl(path: str | Path, result: RunResult) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for alert in result.alerts:
            handle.write(
                json.dumps(
                    {
                        "created_at": alert.created_at,
                        "kind": alert.kind,
                        "severity": alert.severity,
                        "product_id": alert.product_id,
                        "competitor": alert.competitor,
                        "message": alert.message_ar,
                        "old_value": alert.old_value,
                        "new_value": alert.new_value,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return path

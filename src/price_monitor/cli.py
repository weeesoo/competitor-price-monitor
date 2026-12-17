"""Command line: demo (offline), check (offline or live), test."""
from __future__ import annotations

import argparse
import json
import os
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from .alerts import ConsoleSink, Dispatcher, JsonlSink
from .config import ConfigError, load_watchlist
from .diff import KIND_LABELS
from .fetcher import FixtureFetcher, HttpFetcher
from .formatting import competitor_name, money
from .monitor import run_round
from .report import render_markdown, write_alerts_jsonl
from .storage import Store

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WATCHLIST = ROOT / "config" / "watchlist.json"
SAMPLES = ROOT / "samples"
OUT = ROOT / "out"


def _print_table(watchlist, result, store) -> None:
    for product in watchlist.products:
        print(f"\n{product.name_ar}  (سعرنا: {money(product.my_price, product.currency)})")
        print(f"  {'المنافس':<16} {'السعر':>12}  {'المخزون':<10} {'القراءة':<10}")
        for snapshot in [s for s in result.snapshots if s.product_id == product.id]:
            stock = "متوفر" if snapshot.in_stock else ("غير متوفر" if snapshot.in_stock is False else "غير معروف")
            price = money(snapshot.price, snapshot.currency)
            print(f"  {competitor_name(snapshot.competitor):<16} {price:>12}  {stock:<10} {snapshot.method:<10}")


def _reset(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()


def cmd_demo(args: argparse.Namespace) -> int:
    watchlist = load_watchlist(args.watchlist or DEFAULT_WATCHLIST)
    OUT.mkdir(exist_ok=True)
    db_path = OUT / "prices.db"
    if not args.keep:
        _reset(db_path)
    store = Store(db_path)

    now = datetime.now().replace(microsecond=0)
    yesterday = now - timedelta(days=1)
    # The demo prints alerts itself, after the table, so the output reads in order.
    dispatcher = Dispatcher([JsonlSink(OUT / "alerts.jsonl")])
    if (OUT / "alerts.jsonl").exists() and not args.keep:
        (OUT / "alerts.jsonl").unlink()

    print("=== الجولة الأولى: أساس الأسعار (بدون تنبيهات متوقعة) ===")
    first = run_round(
        watchlist, FixtureFetcher(SAMPLES / "round-1"), store,
        label="round-1 baseline", now=yesterday, dispatcher=dispatcher,
    )
    _print_table(watchlist, first, store)
    print(f"\nعروض: {first.offer_count} · تنبيهات أول رصد: {len(first.alerts)}")

    print("\n=== الجولة الثانية: نفس الصفحات بعد يوم (تغييرات حقيقية) ===")
    second = run_round(
        watchlist,
        FixtureFetcher(SAMPLES / "round-2", fallback=SAMPLES / "round-1"),
        store,
        label="round-2 changes",
        now=now,
        dispatcher=dispatcher,
    )
    _print_table(watchlist, second, store)

    print("\n=== التنبيهات ===")
    if second.alerts:
        for alert in second.alerts:
            print(f"  [{KIND_LABELS.get(alert.kind, alert.kind)}] {alert.message_ar}")
    else:
        print("  مفيش تغييرات.")

    report_path = OUT / "report.md"
    report_path.write_text(render_markdown(watchlist, second, store, generated_at=now), encoding="utf-8")
    jsonl_path = OUT / "alerts.jsonl"
    if not jsonl_path.exists():
        write_alerts_jsonl(jsonl_path, second)

    print(f"\nالتقرير: {report_path}")
    print(f"التنبيهات: {jsonl_path}")
    print(f"قاعدة البيانات: {db_path}")
    if second.errors:
        print("\nمشاكل قراءة:")
        for error in second.errors:
            print("  -", error)
    store.close()
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    watchlist = load_watchlist(args.watchlist or DEFAULT_WATCHLIST)
    store = Store(args.db or OUT / "prices.db")
    if args.offline:
        fetcher = FixtureFetcher(args.fixtures or SAMPLES / "round-2", fallback=args.fallback or SAMPLES / "round-1")
    else:
        fetcher = HttpFetcher(timeout=args.timeout, cache_dir=args.cache)
    dispatcher = Dispatcher([ConsoleSink(), JsonlSink(args.alerts or OUT / "alerts.jsonl")])
    if args.webhook:
        from .alerts import WebhookSink

        dispatcher.sinks.append(WebhookSink(args.webhook))

    result = run_round(watchlist, fetcher, store, label=args.label or "manual", dispatcher=dispatcher)
    _print_table(watchlist, result, store)

    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(
            render_markdown(watchlist, result, store), encoding="utf-8"
        )
    if args.json:
        print(
            json.dumps(
                {
                    "run_id": result.run_id,
                    "offers": result.offer_count,
                    "alerts": [
                        {"kind": a.kind, "severity": a.severity, "message": a.message_ar}
                        for a in result.alerts
                    ],
                    "errors": result.errors,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    store.close()
    return 0 if not result.errors else 1


def cmd_test(_: argparse.Namespace) -> int:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="price-monitor",
        description="متابعة أسعار المنافسين والمخزون، وتشتغل أوفلاين على صفحات محفوظة.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="جولتين على صفحات محفوظة: أساس ثم تغييرات")
    demo.add_argument("--watchlist")
    demo.add_argument("--keep", action="store_true", help="لا تحذف قاعدة البيانات قبل التشغيل")
    demo.set_defaults(func=cmd_demo)

    check = sub.add_parser("check", help="جولة فحص واحدة")
    check.add_argument("--watchlist")
    check.add_argument("--db")
    check.add_argument("--offline", action="store_true", help="اقرأ صفحات محفوظة بدل الشبكة")
    check.add_argument("--fixtures", help="مجلد الصفحات المحفوظة (مع --offline)")
    check.add_argument("--fallback", help="مجلد احتياطي لصفحات مش متغيرة")
    check.add_argument("--cache", help="مجلد كاش للصفحات الحية")
    check.add_argument("--timeout", type=float, default=20.0)
    check.add_argument("--report", help="اكتب تقرير Markdown في المسار ده")
    check.add_argument("--alerts", help="مسار ملف JSONL للتنبيهات")
    check.add_argument("--webhook", help="رابط لإرسال التنبيهات عليه")
    check.add_argument("--label", help="اسم الجولة")
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)

    test = sub.add_parser("test", help="شغّل الاختبارات")
    test.set_defaults(func=cmd_test)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"خطأ في ملف المتابعة: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

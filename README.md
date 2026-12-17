# Competitor price monitor

Watches a product list across Gulf and Egyptian online shops, records every price, and alerts on price moves and stock-outs. Runs offline against saved pages, so it can be shown working in one command.

## The problem

An online seller in Cairo or Riyadh competes on a shelf of 40-200 SKUs against shops that change prices several times a week, and hourly during White Friday and Ramadan campaigns. Watching 40 products across 4 shops by hand is 160 pages a day, so nobody does it, and the seller finds out about a 20% undercut when sales drop. Existing price tools start at $99-500 a month, mostly cover US and EU retailers, and read Arabic product pages badly.

## What it does

* Reads a watchlist of products, each with the competitor pages to watch and your own selling price.
* Fetches the pages, or replays saved ones in offline mode.
* Extracts price, currency and stock state from each page through five strategies: JSON-LD, meta tags, microdata, per-shop CSS rules, and an Arabic text fallback.
* Stores every reading in SQLite, so the history is there when someone asks what the price was last Tuesday.
* Alerts on: price down (critical when it goes under your price), price up, out of stock, back in stock, first sighting, and pages that stopped parsing.
* Suppresses noise: a change has to clear both an absolute and a percentage threshold, and the same alert on the same listing is not repeated inside a cooldown window.
* Writes a daily Arabic Markdown report: cheapest competitor per product, the gap to your price, per-shop changes, alerts, and any page that needs a rule fixed.
* Sends alerts to the console, a JSONL file, or a webhook (Slack, Telegram, a client's own system).

## How it works

```
config/watchlist.json ─┐
                       ├─► fetcher (fixtures | http+cache) ─► parsers ─► diff ─► alerts
samples/round-N/*.html ┘                                        │
                                                            SQLite history
                                                                │
                                                          out/report.md
```

* `src/price_monitor/dom.py` — a small DOM on the standard library HTML parser: find by class or id, read text, read the JSON inside `<script type="application/ld+json">`. No browser engine needed.
* `src/price_monitor/parsers.py` — the five strategies, price parsing for Arabic and Latin formats, currency and stock detection.
* `src/price_monitor/sites.py` — per-shop selector rules as data, so adding a shop is one entry.
* `src/price_monitor/diff.py` — what counts as a change worth an alert.
* `src/price_monitor/storage.py` — SQLite snapshots, runs and alerts.
* `src/price_monitor/monitor.py` — one round: fetch, parse, store, compare, alert, with the cooldown check.
* `src/price_monitor/report.py` — the Arabic daily report.

`docs/parsers.md` covers the strategy order, how to add a shop, and how to fetch live pages politely.

## Quickstart

```bash
cd competitor-price-monitor
python3 -m venv .venv && source .venv/bin/activate
python run.py demo
```

The demo runs two rounds over the saved pages in `samples/`: a baseline round that records 8 offers, then the same shops a day later, where four things changed. It prints both tables, the alerts, and writes `out/report.md`, `out/alerts.jsonl` and `out/prices.db`. `python run.py check --offline` runs one round, and `python run.py test` runs the suite.

Alerts from the second round:

```
[انخفاض سعر] نزل سعر «ستاند موبايل قابل للطي 3 في 1» عند جوميا من ١٤٩ جنيه إلى ١١٩ جنيه (-٢٠٫١٪) — أقل من سعرنا
[نفاد مخزون] خلص من المخزون: «ستاند موبايل قابل للطي 3 في 1» عند أمازون مصر
[رجوع للمخزون] رجع للمخزون: «كابل شحن USB-C طول 1 متر» عند نون
[ارتفاع سعر] طلع سعر «باور بانك 20000 مللي أمبير» عند إكسترا السعودية من ١٨٩ ريال إلى ٢٠٥ ريال (+٨٫٥٪)
```

## Runs without keys

Offline is the default path and needs nothing: no scraping account, no proxy, no API key, no network. `FixtureFetcher` reads `samples/round-N/<shop>/<product>.html`, falls back to the earlier round for pages that did not change, and the whole pipeline (parse, store, diff, alert, report) runs exactly as it does in production. The saved pages are synthetic copies shaped like noon, Jumia, Amazon Egypt and eXtra markup, including one page with no structured data at all, so the text fallback is exercised too. Switch to live with `python run.py check` (drop `--offline`); `HttpFetcher` then sends one polite request per URL with a cache, and `.env.example` lists the optional webhook and email settings.

## Business value

Who pays: an e-commerce seller or brand with 20-500 SKUs in Egypt, Saudi Arabia or the UAE, or an agency running pricing for several clients.

What it saves: the hours a week spent checking competitor pages by hand, and the margin lost to a silent undercut. It also answers the question every seller asks before a campaign ("where do we stand today?") in one page instead of a spreadsheet.

What to charge: EGP 10,000-20,000 (SAR 2,000-4,000) setup with the client's product list and shops, then EGP 2,500-5,000 a month per 50 products, or a per-product monthly fee. Adding a shop that needs a custom rule is billable work, which is why the rules are data.

## بالعربي

المشروع بيراقب أسعار منتجاتك عند المنافسين في متاجر مصر والخليج، وبيسجل كل قراءة، وبيتنبهك على أي تغيير في السعر أو نفاد في المخزون، وبيشتغل أوفلاين على صفحات محفوظة.

* **المشكلة:** تاجر عنده ٤٠ منتج بيتنافس مع متاجر بتغير السعر أكتر من مرة في الأسبوع، وفي المواسم كل ساعة. متابعة ٤٠ منتج على ٤ متاجر يدوياً معناها ١٦٠ صفحة في اليوم، فمحدش بيعملها، والتاجر بيعرف إن حد نزل تحته لما المبيعات تقل.
* **بيعمل إيه:** بيقرا السعر والعملة وحالة المخزون من خمس طرق (بيانات منظمة JSON-LD، ثم meta، ثم microdata، ثم قواعد لكل متجر، وأخيراً قراءة النص العربي)، ويحفظ التاريخ في SQLite، وبيتنبه على نزول السعر (خطير لو نزل تحت سعرك)، وطلوعه، والنفاد، والرجوع للمخزون، والصفحات اللي بقت مش مقروءة.
* **بيقلل الزن:** التغيير لازم يعدي حد أدنى بالنسبة والمبلغ، ونفس التنبيه مش بيتكرر خلال فترة تهدئة.
* **بيشتغل من غير مفاتيح:** `python run.py demo` بيشغّل جولتين على ٨ صفحات محفوظة: جولة أساس، وبعدها جولة فيها ٤ تغييرات حقيقية، ويكتب التقرير في `out/`.
* **القيمة:** بيوفر ساعات المتابعة اليدوية، وبيمنع خسارة هامش من تخفيض مش ملحوظ، وبيدي صورة واضحة قبل أي حملة. التركيب من ١٠ لـ ٢٠ ألف جنيه، والاشتراك من ٢٥٠٠ لـ ٥٠٠٠ جنيه شهرياً لكل ٥٠ منتج.

## License

MIT. See `LICENSE`.

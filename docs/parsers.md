# How a page becomes a price

Every listing goes through the same pipeline:

```
fetch (network or saved page) → parse_html → strategies → Offer(price, currency, in_stock) → diff → alert
```

## The strategies, in order

| # | Strategy | What it reads | Why it is tried here |
|---|---|---|---|
| 1 | `jsonld` | `<script type="application/ld+json">` with `schema.org/Product` or `Offer` | Most Gulf stores ship it for Google Shopping. Unambiguous price and availability. |
| 2 | `meta` | `product:price:amount`, `og:price:amount`, `product:availability` | Amazon and Shopify-style shops. |
| 3 | `microdata` | `itemprop="price"`, `itemprop="priceCurrency"`, `itemprop="availability"` | Jumia and older Magento shops. |
| 4 | `rules` | class or id from `src/price_monitor/sites.py` | Shops that publish no structured data. |
| 5 | `text` | a number next to "جنيه" / "ر.س" / "SAR" in the visible text | Last resort. It is reported as `text` so you know it is the weakest signal. |

A strategy that finds a price wins the price; a later strategy can still fill in
the currency or the stock state if the first one did not carry it. The `method`
column in the report is the strategy that produced the number.

## Adding a shop

If the shop publishes JSON-LD or microdata, add the URL to
`config/watchlist.json` and stop. If it does not, add one entry to
`SITE_RULES` in `src/price_monitor/sites.py`:

```python
"example.com": {
    "price":    [{"class": "price-now"}, {"id": "finalPrice"}],
    "currency": [{"class": "currency"}],
    "stock":    [{"class": "stock-status"}],
    "title":    [{"class": "product-title"}],
},
```

Each selector list is tried in order and the first node with text wins. A
selector is `{"class": ...}` or `{"id": ...}` (or any attribute pair the DOM
supports). The rules are data on purpose: a client can keep their own file
without touching the engine.

## Numbers as shops write them

`parse_price` handles `129.00`, `1,299.50`, `1.299,50`, `١٤٩`, `٨٥ جنيه`, and
`SAR 1,299`. The rule is the usual one: with both separators the last one is the
decimal; a lone separator followed by exactly three digits is a thousands
separator.

## Stock

Out of stock if the page says any of "غير متوفر", "نفدت الكمية", "نفد المخزون",
"out of stock", "sold out", or the structured `availability` says
`OutOfStock`. In stock if it says "متوفر", "أضف إلى السلة", "in stock", or
`availability` says `InStock`. Anything else is stored as unknown, and an
unknown never produces an alert.

## When it breaks, it says so

A page that yields neither a price nor a stock state is not silently skipped: the
run records a `parse_failure` alert and lists the page under "جودة البيانات" in
the report, with the strategies that were tried. That is the signal that a shop
changed its markup.

## Fetching live pages politely

`HttpFetcher` sends one request per URL, with a descriptive User-Agent, two
retries with backoff, a 20 second timeout and an optional on-disk cache. For a
real deployment:

* run a round every 2-6 hours, not every few minutes;
* respect the shop's robots.txt and terms, and keep the request rate low;
* keep the cache on so a re-run does not re-hit every page;
* expect bot protection on some shops: if a page starts returning a challenge,
  the `parse_failure` alert tells you, and the fix is that shop's API or a
  manual check, not a bypass.

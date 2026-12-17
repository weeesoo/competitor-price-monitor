"""Where a page comes from: the network in production, saved files in the demo.

Both fetchers return HTML and raise ``FetchError`` with a message a person can
act on.  The fixture fetcher is what makes the whole monitor runnable with no
network: it reads ``samples/round-N/<competitor>/<product>.html`` and falls back
to an earlier round for pages that did not change.
"""
from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from .models import Listing, Product


class FetchError(RuntimeError):
    pass


class Fetcher(Protocol):
    def fetch(self, product: Product, listing: Listing) -> str:  # pragma: no cover
        ...


class FixtureFetcher:
    """Replay saved pages, newest round first, then the fallback round."""

    def __init__(self, primary: str | Path, fallback: str | Path | None = None) -> None:
        self.primary = Path(primary)
        self.fallback = Path(fallback) if fallback else None

    def _candidates(self, product: Product, listing: Listing) -> list[Path]:
        paths = [self.primary / listing.competitor / f"{product.id}.html"]
        if self.fallback:
            paths.append(self.fallback / listing.competitor / f"{product.id}.html")
        return paths

    def fetch(self, product: Product, listing: Listing) -> str:
        for path in self._candidates(product, listing):
            if path.exists():
                return path.read_text(encoding="utf-8")
        raise FetchError(f"مفيش صفحة محفوظة لـ {product.id} عند {listing.competitor}")


class HttpFetcher:
    """Fetch a live page politely: one request, retries with backoff, on-disk cache."""

    def __init__(
        self,
        timeout: float = 20.0,
        retries: int = 2,
        cache_dir: str | Path | None = None,
        user_agent: str = "PriceMonitor/1.0 (+contact: ops@example.com)",
        sleep=time.sleep,
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.user_agent = user_agent
        self._sleep = sleep

    def _cache_path(self, url: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{digest}.html"

    def fetch(self, product: Product, listing: Listing) -> str:
        cached = self._cache_path(listing.url)
        if cached and cached.exists():
            return cached.read_text(encoding="utf-8")

        request = urllib.request.Request(
            listing.url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "ar,en;q=0.8",
            },
        )
        last_error = ""
        for attempt in range(self.retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                    charset = response.headers.get_content_charset() or "utf-8"
                    html = body.decode(charset, errors="replace")
                if cached:
                    cached.parent.mkdir(parents=True, exist_ok=True)
                    cached.write_text(html, encoding="utf-8")
                return html
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = str(exc)
                if attempt < self.retries:
                    self._sleep(2 ** attempt)
        raise FetchError(f"تعذّر تحميل {listing.url}: {last_error}")

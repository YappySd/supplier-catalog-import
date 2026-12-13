"""Источник для обычных HTML-сайтов: категории → страницы списка → карточки товаров."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable

from ..build import build_product
from ..extract import extract_links, extract_product_fields
from ..http import Fetcher, FetchError
from ..models import Product

log = logging.getLogger(__name__)

PageLoader = Callable[[str], Awaitable[str]]


class HtmlSource:
    def __init__(self, source: dict, fetcher: Fetcher, errors: list[dict], load_page: PageLoader | None = None):
        self.source = source
        self.fetcher = fetcher
        self.errors = errors
        self.load_page = load_page or fetcher.get_text
        self.pages_seen = 0
        self.duplicate_links = 0  # товар встретился в нескольких категориях

    async def _load(self, url: str) -> str | None:
        try:
            return await self.load_page(url)
        except FetchError as exc:
            self.errors.append({"url": url, "error": exc.reason})
            return None

    async def listing_urls(self) -> list[str]:
        """Стартовые страницы плюс категории, найденные на них."""
        starts = list(self.source["start_urls"])
        cat_selector = self.source.get("category_links")
        if not cat_selector:
            return starts
        result: list[str] = []
        for url in starts:
            html = await self._load(url)
            if html is None:
                continue
            found = extract_links(html, url, cat_selector)
            result.extend(u for u in found if u not in result)
        return result or starts

    async def product_urls(self) -> list[str]:
        listing = self.source["listing"]
        max_pages = int(self.source.get("max_pages", 100))
        limit = int(self.source.get("max_products", 0))
        found: list[str] = []
        for start in await self.listing_urls():
            url: str | None = start
            visited: set[str] = set()
            while url and url not in visited and len(visited) < max_pages:
                visited.add(url)
                html = await self._load(url)
                if html is None:
                    break
                self.pages_seen += 1
                for link in extract_links(html, url, listing["item_link"]):
                    if link in found:
                        self.duplicate_links += 1
                    else:
                        found.append(link)
                if limit and len(found) >= limit:
                    return found[:limit]
                nxt = extract_links(html, url, listing["next_page"]) if listing.get("next_page") else []
                url = nxt[0] if nxt else None
        return found

    async def _product(self, url: str) -> Product | None:
        html = await self._load(url)
        if html is None:
            return None
        try:
            raw, specs = extract_product_fields(html, url, self.source["product"])
        except Exception as exc:  # битая разметка не должна ронять весь прогон
            self.errors.append({"url": url, "error": f"разбор: {exc}"})
            return None
        return build_product(url, raw, specs, self.source)

    async def products(self) -> AsyncIterator[Product]:
        urls = await self.product_urls()
        log.info("найдено ссылок на товары: %d", len(urls))
        tasks = [asyncio.create_task(self._product(u)) for u in urls]
        for task in asyncio.as_completed(tasks):
            product = await task
            if product is not None:
                yield product

"""Источник для сайтов, где каталог рисует JavaScript и JSON-API найти не удалось.

Страницы открываются в Chromium через Playwright, дальше работают те же селекторы,
что и для HTML-источника. Нужен `pip install playwright` и `playwright install chromium`.
"""

from __future__ import annotations

import asyncio

from ..http import Fetcher, FetchError
from .html_source import HtmlSource


class BrowserSource(HtmlSource):
    def __init__(self, source: dict, fetcher: Fetcher, errors: list[dict]):
        super().__init__(source, fetcher, errors, load_page=self._render)
        self.browser_cfg = source.get("browser", {})
        self._pw = None
        self._browser = None
        self._lock = asyncio.Lock()
        self._pages = asyncio.Semaphore(int(self.browser_cfg.get("pages", 2)))

    async def _ensure_browser(self):
        async with self._lock:
            if self._browser is None:
                try:
                    from playwright.async_api import async_playwright
                except ImportError as exc:  # pragma: no cover - зависит от окружения
                    raise RuntimeError("для type = 'browser' установите playwright") from exc
                self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(headless=True)
        return self._browser

    async def _render(self, url: str) -> str:
        if not await self.fetcher.allowed(url):
            raise FetchError(url, "запрещено robots.txt")
        browser = await self._ensure_browser()
        wait_for = self.browser_cfg.get("wait_for")
        timeout = float(self.browser_cfg.get("timeout", 20)) * 1000
        async with self._pages:
            page = await browser.new_page(user_agent=self.fetcher.settings.user_agent)
            try:
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
                if resp is not None and resp.status >= 400:
                    raise FetchError(url, f"HTTP {resp.status}")
                if wait_for:
                    try:
                        await page.wait_for_selector(wait_for, timeout=timeout)
                    except Exception:
                        pass  # на странице товара может не быть элемента из списка
                else:
                    await page.wait_for_load_state("networkidle", timeout=timeout)
                return await page.content()
            except FetchError:
                raise
            except Exception as exc:
                raise FetchError(url, type(exc).__name__) from exc
            finally:
                await page.close()

    async def close(self) -> None:
        if self._browser is not None:
            await self._browser.close()
        if self._pw is not None:
            await self._pw.stop()

"""Вежливый асинхронный загрузчик: ограничение параллельности, паузы, повторы, robots.txt, кэш."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import HttpSettings

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class FetchError(Exception):
    def __init__(self, url: str, reason: str):
        super().__init__(f"{url}: {reason}")
        self.url = url
        self.reason = reason


class Fetcher:
    def __init__(self, settings: HttpSettings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self._sem = asyncio.Semaphore(settings.concurrency)
        self._robots: dict[str, RobotFileParser | None] = {}
        self._robots_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent, **settings.headers},
            timeout=settings.timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._cache = Path(settings.cache_dir) if settings.cache_dir else None
        self.stats = {"requests": 0, "retries": 0, "cached": 0, "blocked_by_robots": 0}

    async def __aenter__(self) -> Fetcher:
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()

    # --- robots.txt -------------------------------------------------------
    async def allowed(self, url: str) -> bool:
        if not self.settings.respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        async with self._robots_lock:
            if origin not in self._robots:
                parser: RobotFileParser | None = RobotFileParser()
                try:
                    resp = await self._client.get(urljoin(origin, "/robots.txt"))
                    if resp.status_code == 200:
                        parser.parse(resp.text.splitlines())
                    else:
                        parser = None  # robots.txt нет — ограничений нет
                except httpx.HTTPError:
                    parser = None
                self._robots[origin] = parser
        parser = self._robots[origin]
        if parser is None:
            return True
        return parser.can_fetch(self.settings.user_agent, url)

    # --- кэш ----------------------------------------------------------------
    def _cache_path(self, url: str) -> Path | None:
        if not self._cache:
            return None
        return self._cache / hashlib.sha1(url.encode()).hexdigest()

    # --- загрузка -----------------------------------------------------------
    async def get_bytes(self, url: str, use_cache: bool = True) -> bytes:
        cache_file = self._cache_path(url) if use_cache else None
        if cache_file and cache_file.exists():
            self.stats["cached"] += 1
            return cache_file.read_bytes()
        if not await self.allowed(url):
            self.stats["blocked_by_robots"] += 1
            raise FetchError(url, "запрещено robots.txt")

        attempt = 0
        while True:
            attempt += 1
            async with self._sem:
                if self.settings.delay:
                    await asyncio.sleep(self.settings.delay * random.uniform(0.7, 1.3))
                self.stats["requests"] += 1
                try:
                    resp = await self._client.get(url)
                    status = resp.status_code
                    error = None if status < 400 else f"HTTP {status}"
                except httpx.HTTPError as exc:
                    resp, status, error = None, None, f"{type(exc).__name__}"
            if error is None:
                content = resp.content
                if cache_file:
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    cache_file.write_bytes(content)
                return content
            retryable = status is None or status in RETRY_STATUSES
            if not retryable or attempt > self.settings.retries:
                raise FetchError(url, error)
            self.stats["retries"] += 1
            wait = 2 ** (attempt - 1) * 0.5
            if resp is not None and resp.headers.get("Retry-After", "").isdigit():
                wait = min(float(resp.headers["Retry-After"]), 30.0)
            log.debug("повтор %s через %.1f с (%s)", url, wait, error)
            await asyncio.sleep(wait)

    async def get_text(self, url: str) -> str:
        data = await self.get_bytes(url)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("cp1251", errors="replace")  # старые сайты поставщиков

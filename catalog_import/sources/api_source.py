"""Источник для сайтов, которые отдают каталог JSON-ом (многие сайты на React/Vue так и работают).

Путь к значению пишется через точку: "price.amount", "images[].url", "attributes".
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from urllib.parse import urljoin

from ..build import build_product
from ..http import Fetcher, FetchError
from ..models import Product
from ..normalize import make_spec


def get_path(data, path: str):
    """Достаёт значение по пути; `[]` разворачивает список."""
    if not path:
        return data
    current = [data]
    many = False
    for part in path.split("."):
        expand = part.endswith("[]")
        key = part[:-2] if expand else part
        nxt = []
        for item in current:
            value = item.get(key) if isinstance(item, dict) else None
            if value is None:
                continue
            if expand and isinstance(value, list):
                nxt.extend(value)
                many = True
            else:
                nxt.append(value)
        current = nxt
    if many:
        return current
    return current[0] if current else None


class ApiSource:
    def __init__(self, source: dict, fetcher: Fetcher, errors: list[dict]):
        self.source = source
        self.api = source["api"]
        self.fetcher = fetcher
        self.errors = errors
        self.pages_seen = 0

    def _to_product(self, item: dict, page_url: str) -> Product:
        fields = self.api["fields"]
        raw = {}
        for key, path in fields.items():
            if key in {"specs", "url"}:
                continue
            raw[key] = get_path(item, path)
        url_value = get_path(item, fields["url"]) if "url" in fields else None
        url = urljoin(page_url, url_value) if url_value else page_url
        specs = []
        spec_cfg = self.api.get("specs", {})
        entries = (get_path(item, fields["specs"]) or []) if "specs" in fields else []
        for entry in entries:
            spec = make_spec(
                str(entry.get(spec_cfg.get("name", "name"), "")),
                f"{entry.get(spec_cfg.get('value', 'value'), '')} {entry.get(spec_cfg.get('unit', 'unit'), '') or ''}",
            )
            if spec:
                specs.append(spec)
        if isinstance(raw.get("images"), list):
            raw["images"] = [urljoin(page_url, str(u)) for u in raw["images"]]
        return build_product(url, raw, specs, self.source)

    async def products(self) -> AsyncIterator[Product]:
        limit = int(self.source.get("max_products", 0))
        max_pages = int(self.source.get("max_pages", 100))
        count = 0
        for start in self.source["start_urls"]:
            url: str | None = start
            pages = 0
            while url and pages < max_pages:
                pages += 1
                try:
                    data = json.loads(await self.fetcher.get_text(url))
                except (FetchError, json.JSONDecodeError) as exc:
                    self.errors.append({"url": url, "error": getattr(exc, "reason", str(exc))})
                    break
                self.pages_seen += 1
                for item in get_path(data, self.api["items"]) or []:
                    yield self._to_product(item, url)
                    count += 1
                    if limit and count >= limit:
                        return
                nxt = get_path(data, self.api["next"]) if self.api.get("next") else None
                url = urljoin(url, nxt) if nxt else None

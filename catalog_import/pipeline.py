"""Полный прогон: сбор → нормализация → цены → фото → файлы импорта → отчёт."""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .config import Config
from .diff import Changes, compare, load_state, save_state, write_changes_csv
from .exporters.opencart import export_opencart
from .exporters.prom import export_prom
from .http import Fetcher
from .images import download_images
from .models import Product, Stock
from .pricing import PricingError, apply_pricing
from .report import write_report
from .sources.api_source import ApiSource
from .sources.browser_source import BrowserSource
from .sources.html_source import HtmlSource

log = logging.getLogger(__name__)


@dataclass
class RunResult:
    products: list[Product]
    errors: list[dict]
    duplicates: int
    pages: int
    changes: Changes
    files: dict[str, Path]
    http_stats: dict
    image_stats: dict = field(default_factory=dict)
    seconds: float = 0.0
    started: datetime = field(default_factory=datetime.now)

    @property
    def problems(self) -> Counter:
        return Counter(problem for p in self.products for problem in p.problems)

    @property
    def stock_counts(self) -> Counter:
        return Counter(p.stock for p in self.products)


def make_source(cfg: Config, fetcher: Fetcher, errors: list[dict]):
    if cfg.source_type == "api":
        return ApiSource(cfg.source, fetcher, errors)
    if cfg.source_type == "browser":
        return BrowserSource(cfg.source, fetcher, errors)
    return HtmlSource(cfg.source, fetcher, errors)


async def run(
    cfg: Config,
    out_dir: Path | None = None,
    limit: int | None = None,
    download: bool | None = None,
    transport=None,
) -> RunResult:
    started = time.monotonic()
    started_at = datetime.now()
    out = Path(out_dir or cfg.output.dir)
    out.mkdir(parents=True, exist_ok=True)
    if limit:
        cfg.source["max_products"] = limit
    errors: list[dict] = []
    products: list[Product] = []
    seen: dict[str, Product] = {}
    duplicates = 0

    async with Fetcher(cfg.http, transport=transport) as fetcher:
        source = make_source(cfg, fetcher, errors)
        try:
            async for product in source.products():
                if product.key in seen:
                    duplicates += 1  # тот же товар в двух категориях — оставляем первый
                    continue
                seen[product.key] = product
                products.append(product)
        finally:
            if isinstance(source, BrowserSource):
                await source.close()

        if cfg.output.skip_out_of_stock:
            products = [p for p in products if p.stock != Stock.OUT]

        for product in products:
            try:
                apply_pricing(product, cfg.pricing)
            except PricingError as exc:
                product.problems.append(str(exc))

        products.sort(key=lambda p: (p.category, p.name))

        image_stats: dict = {}
        if download if download is not None else cfg.images.download:
            image_stats = await download_images(products, fetcher, cfg.images, out / "images", errors)
        http_stats = dict(fetcher.stats)

    files: dict[str, Path] = {}
    if "prom" in cfg.output.formats:
        files["prom"] = export_prom(products, out / "prom_import.xlsx", cfg.output.prom)
    if "opencart" in cfg.output.formats:
        files["opencart"] = export_opencart(products, out / "opencart_products.csv", cfg.output.opencart)

    json_path = out / "products.json"
    json_path.write_text(json.dumps([p.to_dict() for p in products], ensure_ascii=False, indent=1), encoding="utf-8")
    files["json"] = json_path

    state_path = out / "state.json"
    changes = compare(load_state(state_path), products)
    save_state(state_path, products)
    if not changes.first_run:
        files["changes"] = out / "changes.csv"
        write_changes_csv(changes, files["changes"])

    result = RunResult(
        products=products,
        errors=errors,
        duplicates=duplicates + getattr(source, "duplicate_links", 0),
        pages=getattr(source, "pages_seen", 0),
        changes=changes,
        files=files,
        http_stats=http_stats,
        image_stats=image_stats,
        seconds=time.monotonic() - started,
        started=started_at,
    )
    files["report"] = write_report(cfg, result, out / "report.md")
    return result

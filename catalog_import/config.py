"""Загрузка и проверка конфига в TOML. Всё, что зависит от сайта поставщика, живёт в конфиге."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_TYPES = {"html", "api", "browser"}
ROUNDING = {"none", "integer", "up_to_9", "up_to_10"}
FORMATS = {"prom", "opencart"}


class ConfigError(ValueError):
    pass


@dataclass
class HttpSettings:
    concurrency: int = 4
    delay: float = 0.3
    timeout: float = 20.0
    retries: int = 3
    user_agent: str = "Mozilla/5.0 (compatible; catalog-import/1.0)"
    respect_robots: bool = True
    cache_dir: str = ""
    headers: dict = field(default_factory=dict)


@dataclass
class PricingSettings:
    supplier_currency: str = "auto"  # auto — определить по знаку валюты в цене
    rates: dict = field(default_factory=lambda: {"UAH": 1.0})
    markup_percent: float = 0.0
    category_markup: dict = field(default_factory=dict)
    rounding: str = "integer"
    min_price: float = 0.0


@dataclass
class ImageSettings:
    download: bool = True
    max_side: int = 1200
    quality: int = 88
    max_per_product: int = 10


@dataclass
class OutputSettings:
    dir: str = "output"
    formats: list = field(default_factory=lambda: ["prom", "opencart"])
    prom: dict = field(default_factory=dict)
    opencart: dict = field(default_factory=dict)
    skip_out_of_stock: bool = False


@dataclass
class Config:
    name: str
    source: dict
    http: HttpSettings
    pricing: PricingSettings
    images: ImageSettings
    output: OutputSettings
    path: Path | None = None

    @property
    def source_type(self) -> str:
        return self.source.get("type", "html")


def _section(raw: dict, key: str, cls):
    data = raw.get(key, {})
    known = set(cls.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"[{key}]: неизвестные ключи {sorted(unknown)}")
    return cls(**data)


def parse_config(raw: dict, path: Path | None = None) -> Config:
    source = raw.get("source")
    if not isinstance(source, dict):
        raise ConfigError("нет секции [source]")
    stype = source.get("type", "html")
    if stype not in SOURCE_TYPES:
        raise ConfigError(f"source.type должен быть одним из {sorted(SOURCE_TYPES)}")
    if not source.get("start_urls"):
        raise ConfigError("source.start_urls пуст")
    if stype in {"html", "browser"}:
        if "product" not in source or "name" not in source["product"]:
            raise ConfigError("нужна секция [source.product] хотя бы с полем name")
        if "listing" not in source or "item_link" not in source["listing"]:
            raise ConfigError("нужен source.listing.item_link — ссылка на товар в списке")
    if stype == "api":
        api = source.get("api", {})
        if "items" not in api or "fields" not in api:
            raise ConfigError("для type = 'api' нужны source.api.items и [source.api.fields]")

    cfg = Config(
        name=raw.get("name", "Поставщик"),
        source=source,
        http=_section(raw, "http", HttpSettings),
        pricing=_section(raw, "pricing", PricingSettings),
        images=_section(raw, "images", ImageSettings),
        output=_section(raw, "output", OutputSettings),
        path=path,
    )
    if cfg.pricing.rounding not in ROUNDING:
        raise ConfigError(f"pricing.rounding: одно из {sorted(ROUNDING)}")
    bad = set(cfg.output.formats) - FORMATS
    if bad:
        raise ConfigError(f"output.formats: неизвестные форматы {sorted(bad)}")
    if cfg.http.concurrency < 1:
        raise ConfigError("http.concurrency должен быть >= 1")
    return cfg


def load_config(path: str | Path) -> Config:
    path = Path(path)
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    return parse_config(raw, path)

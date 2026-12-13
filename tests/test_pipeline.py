import asyncio
import csv
import json

import pytest
from openpyxl import load_workbook

from catalog_import.config import ConfigError, HttpSettings, parse_config
from catalog_import.http import Fetcher, FetchError
from catalog_import.models import Stock
from catalog_import.pipeline import run
from demo_site.data import build_catalog

EXPECTED = len(build_catalog())


def test_full_html_run(demo_server, make_config, tmp_path):
    cfg = make_config("demo.toml", demo_server)
    result = asyncio.run(run(cfg, out_dir=tmp_path))

    assert len(result.products) == EXPECTED
    assert result.duplicates == 1  # павербанк лежит и в «Бездротові»
    assert result.http_stats["retries"] >= 1  # страница с 503 подтянулась со второго раза
    assert {e["error"] for e in result.errors} == {"фото: HTTP 404"}
    assert result.problems == {
        "нет артикула, сгенерирован из URL": 1,
        "не удалось разобрать цену": 1,
        "ни одно фото не скачалось": 1,
    }
    skus = [p.sku for p in result.products]
    assert len(skus) == len(set(skus))
    assert all(p.price is None or p.price % 10 == 9 for p in result.products)
    assert all(p.currency in {"UAH", "USD"} for p in result.products)

    # фото скачаны и переведены в JPEG
    images = list((tmp_path / "images").glob("*.jpg"))
    assert len(images) == sum(len(p.local_images) for p in result.products) > 50
    assert images[0].read_bytes()[:3] == b"\xff\xd8\xff"

    rows = list(load_workbook(result.files["prom"])["Export Products Sheet"].iter_rows(values_only=True))
    assert len(rows) == EXPECTED + 1
    with result.files["opencart"].open(encoding="utf-8-sig") as fh:
        assert len(list(csv.DictReader(fh, delimiter=";"))) == EXPECTED
    report = result.files["report"].read_text()
    assert "Первый прогон" in report and "фото: HTTP 404" in report


def test_robots_txt_is_respected(demo_server):
    async def go():
        async with Fetcher(HttpSettings(delay=0)) as f:
            with pytest.raises(FetchError, match="robots"):
                await f.get_text(f"{demo_server}/cart/")
            return f.stats["blocked_by_robots"]

    assert asyncio.run(go()) == 1


def test_api_source_gives_same_catalog(demo_server, make_config, tmp_path):
    html_cfg = make_config("demo.toml", demo_server)
    html_cfg.images.download = False
    api_cfg = make_config("demo_api.toml", demo_server)
    html = asyncio.run(run(html_cfg, out_dir=tmp_path / "html"))
    api = asyncio.run(run(api_cfg, out_dir=tmp_path / "api"))

    def key(p):
        return p.name

    h = {key(p): p for p in html.products}
    a = {key(p): p for p in api.products}
    assert h.keys() == a.keys()
    for name, p in h.items():
        q = a[name]
        assert (p.price, p.stock, p.quantity, p.category) == (q.price, q.stock, q.quantity, q.category), name
        assert [(s.name, s.value, s.unit) for s in p.specs if s.name != "Гарантія"] == [
            (s.name, s.value, s.unit) for s in q.specs if s.name != "Гарантія"
        ]


def test_second_run_reports_changes(demo_server, demo_server_update, make_config, tmp_path):
    cfg = make_config("demo.toml", demo_server)
    cfg.images.download = False
    asyncio.run(run(cfg, out_dir=tmp_path))

    cfg2 = make_config("demo.toml", demo_server_update)
    cfg2.images.download = False
    result = asyncio.run(run(cfg2, out_dir=tmp_path))
    ch = result.changes
    assert not ch.first_run
    assert (len(ch.new), len(ch.gone)) == (2, 2)
    assert 4 <= len(ch.price) <= 6  # у товара с «ціну уточнюйте» цены нет
    assert len(ch.stock) >= 1
    assert (tmp_path / "changes.csv").exists()
    state = json.loads((tmp_path / "state.json").read_text())
    assert len(state) == len(result.products)


def test_limit_and_skip_out_of_stock(demo_server, make_config, tmp_path):
    cfg = make_config("demo.toml", demo_server)
    cfg.images.download = False
    cfg.output.skip_out_of_stock = True
    result = asyncio.run(run(cfg, out_dir=tmp_path, limit=10))
    assert 0 < len(result.products) <= 10
    assert all(p.stock != Stock.OUT for p in result.products)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ({}, "нет секции"),
        ({"source": {"type": "ftp", "start_urls": ["x"]}}, "source.type"),
        ({"source": {"start_urls": []}}, "start_urls"),
        ({"source": {"start_urls": ["x"], "product": {"name": "h1"}}}, "item_link"),
        ({"source": {"type": "api", "start_urls": ["x"]}}, "source.api"),
        (
            {
                "source": {"start_urls": ["x"], "product": {"name": "h1"}, "listing": {"item_link": "a"}},
                "pricing": {"rounding": "magic"},
            },
            "rounding",
        ),
        (
            {
                "source": {"start_urls": ["x"], "product": {"name": "h1"}, "listing": {"item_link": "a"}},
                "http": {"speed": 1},
            },
            "неизвестные ключи",
        ),
    ],
)
def test_config_errors(raw, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(raw)

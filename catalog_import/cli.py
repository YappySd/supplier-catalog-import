"""Командная строка.

python -m catalog_import run -c configs/demo.toml
python -m catalog_import run -c configs/books_toscrape.toml --limit 50
python -m catalog_import demo            # поднять демо-поставщика и сразу собрать его каталог
python -m catalog_import check -c configs/my_supplier.toml URL   # проверить селекторы на одной карточке
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from .config import ConfigError, load_config
from .report import summary_lines


def _print_result(result) -> None:
    print()
    for line in summary_lines(result):
        print("  " + line)
    ch = result.changes
    if not ch.first_run:
        print(f"  Изменения: новых {len(ch.new)}, пропало {len(ch.gone)}, цен {len(ch.price)}, наличия {len(ch.stock)}")
    print()
    for kind, path in result.files.items():
        print(f"  {kind:<9} {path}")


async def _run(args) -> int:
    from .pipeline import run

    cfg = load_config(args.config)
    result = await run(cfg, out_dir=args.out, limit=args.limit, download=False if args.no_images else None)
    _print_result(result)
    return 0 if result.products else 2


async def _check(args) -> int:
    from .build import build_product
    from .extract import extract_product_fields
    from .http import Fetcher
    from .pricing import apply_pricing

    cfg = load_config(args.config)
    async with Fetcher(cfg.http) as fetcher:
        html = await fetcher.get_text(args.url)
    raw, specs = extract_product_fields(html, args.url, cfg.source["product"])
    product = build_product(args.url, raw, specs, cfg.source)
    apply_pricing(product, cfg.pricing)
    data = product.to_dict()
    data["description"] = (data["description"][:300] + "…") if len(data["description"]) > 300 else data["description"]
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0 if not product.problems else 1


async def _demo(args) -> int:
    from demo_site.server import serve_in_thread

    from .pipeline import run

    server, base = serve_in_thread(port=args.port, scenario=args.scenario)
    print(f"Демо-поставщик запущен: {base}/catalog/")
    try:
        cfg = load_config(Path(__file__).parent.parent / "configs" / "demo.toml")
        cfg.source["start_urls"] = [f"{base}/catalog/"]
        result = await run(cfg, out_dir=args.out or "output/demo")
        _print_result(result)
    finally:
        server.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="catalog_import", description="Каталог поставщика → импорт в Prom и OpenCart")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="собрать каталог по конфигу")
    p_run.add_argument("-c", "--config", required=True)
    p_run.add_argument("-o", "--out", help="папка результата (по умолчанию из конфига)")
    p_run.add_argument("--limit", type=int, help="не больше N товаров (для пробы)")
    p_run.add_argument("--no-images", action="store_true", help="не скачивать фото")

    p_check = sub.add_parser("check", help="разобрать одну карточку и показать, что получилось")
    p_check.add_argument("-c", "--config", required=True)
    p_check.add_argument("url")

    p_demo = sub.add_parser("demo", help="демо на встроенном сайте поставщика")
    p_demo.add_argument("--port", type=int, default=8765)
    p_demo.add_argument("--scenario", choices=["base", "update"], default="base")
    p_demo.add_argument("-o", "--out")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    handler = {"run": _run, "check": _check, "demo": _demo}[args.cmd]
    try:
        return asyncio.run(handler(args))
    except ConfigError as exc:
        print(f"Ошибка в конфиге: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())

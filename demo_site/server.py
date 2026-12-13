"""Демо-сайт поставщика на стандартной библиотеке: HTML-каталог, JSON-API и картинки.

python -m demo_site.server --port 8765 [--scenario update]
"""

from __future__ import annotations

import argparse
import html
import io
import json
import math
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageDraw

from .data import CATEGORIES, DemoProduct, build_catalog

PER_PAGE = 12
ROBOTS = "User-agent: *\nDisallow: /cart/\nDisallow: /dealers/\n"

CSS = """body{font-family:sans-serif;margin:0;background:#f4f4f1;color:#222}
header{background:#1d3557;color:#fff;padding:14px 24px}main{padding:20px 24px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.product-card{background:#fff;padding:12px;border-radius:6px}.product-card img{width:100%}
.price-old{text-decoration:line-through;color:#888;margin-right:8px}.price-current{font-weight:bold}
table.specs th{text-align:left;padding-right:20px}"""


def money(value: float, currency: str) -> str:
    if currency == "USD":
        return f"${value:,.2f}"
    return f"{int(value):,}".replace(",", " ") + " грн"


def page(title: str, body: str) -> str:
    cats = "".join(
        f"<li>{html.escape(c[1])}<ul>"
        + "".join(f'<li><a href="/catalog/{c[0]}/{s[0]}/">{html.escape(s[1])}</a></li>' for s in c[2])
        + "</ul></li>"
        for c in CATEGORIES
    )
    return (
        f"<!doctype html><html lang=uk><head><meta charset=utf-8><title>{html.escape(title)} — ТехноОпт</title>"
        f"<style>{CSS}</style></head><body><header><b>ТехноОпт</b> · оптові поставки аксесуарів"
        f' · <a href="/cart/" style="color:#fff">Кошик</a></header><main>'
        f'<nav class="categories"><ul>{cats}</ul></nav>{body}</main></body></html>'
    )


@lru_cache(maxsize=512)
def product_image(sku: str, index: int, category: str) -> bytes:
    """Простая «фотография» товара: фон, предмет по типу категории, без текста."""
    seed = sum(map(ord, sku)) + index * 31
    size = 900
    img = Image.new("RGB", (size, size), (238, 238, 232))
    draw = ImageDraw.Draw(img)
    tone = [(30, 30, 34), (245, 245, 245), (120, 124, 130), (40, 70, 140)][seed % 4]
    edge = tuple(max(0, c - 40) for c in tone)
    draw.ellipse((170, 700, 730, 780), fill=(215, 215, 208))
    if category == "chargers":
        draw.rounded_rectangle((300, 260, 600, 680), 50, fill=tone, outline=edge, width=6)
        draw.rectangle((380, 180, 405, 260), fill=(190, 190, 190))
        draw.rectangle((495, 180, 520, 260), fill=(190, 190, 190))
        draw.rounded_rectangle((420, 560, 480, 590), 8, fill=edge)
    elif category == "cables":
        pts = [(200 + i * 5, 450 + 160 * math.sin(i / 14 + index)) for i in range(100)]
        draw.line(pts, fill=tone, width=26, joint="curve")
        draw.rounded_rectangle((150, 400, 230, 520), 14, fill=edge)
        draw.rounded_rectangle((680, 390, 760, 510), 14, fill=edge)
    elif category == "powerbanks":
        draw.rounded_rectangle((260, 190, 640, 700), 60, fill=tone, outline=edge, width=6)
        for i in range(4):
            draw.ellipse((395 + i * 32, 600, 415 + i * 32, 620), fill=(80, 200, 120) if i < 3 else edge)
    else:
        for dx in (-130, 130):
            cx = 450 + dx
            draw.ellipse((cx - 110, 300, cx + 110, 520), fill=tone, outline=edge, width=6)
            draw.rounded_rectangle((cx - 35, 470, cx + 35, 690), 30, fill=tone, outline=edge, width=6)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class Catalog:
    def __init__(self, scenario: str):
        self.products = build_catalog(scenario)
        self.by_slug = {p.slug: p for p in self.products}
        self.flaky_seen: set[str] = set()
        self.lock = threading.Lock()

    def in_listing(self, cat: str, sub: str) -> list[DemoProduct]:
        key = f"{cat}/{sub}"
        return [p for p in self.products if (p.cat, p.sub) == (cat, sub) or key in [e[0] for e in p.extra_categories]]


def listing_html(cat: Catalog, cat_slug: str, sub_slug: str, page_no: int) -> str | None:
    meta = next((c for c in CATEGORIES if c[0] == cat_slug), None)
    sub = next((s for s in meta[2] if s[0] == sub_slug), None) if meta else None
    if not sub:
        return None
    items = cat.in_listing(cat_slug, sub_slug)
    pages = max(1, math.ceil(len(items) / PER_PAGE))
    chunk = items[(page_no - 1) * PER_PAGE : page_no * PER_PAGE]
    cards = []
    for p in chunk:
        price = "Ціну уточнюйте" if p.price_on_request else money(p.price, p.currency)
        cards.append(
            f'<div class="product-card"><a class="product-card__link" href="/product/{p.slug}/">'
            f'<img src="/img/{p.sku}-1.png" alt=""><div>{html.escape(p.name)}</div></a>'
            f'<div class="price-current">{price}</div></div>'
        )
    nav = ""
    if page_no < pages:
        nav = f'<a class="pagination__next" href="?page={page_no + 1}">Далі →</a>'
    sort = '<a href="?sort=price">за ціною</a>'
    return page(
        sub[1],
        f"<h1>{html.escape(meta[1])} / {html.escape(sub[1])}</h1><p>Сортувати: {sort}</p>"
        f'<div class="grid">{"".join(cards)}</div><div class="pagination">{nav} сторінка {page_no} з {pages}</div>',
    )


def product_html(p: DemoProduct) -> str:
    crumbs = (
        '<nav class="breadcrumbs"><a href="/">Головна</a> / <a href="/catalog/">Каталог</a> / '
        f'<a href="/catalog/{p.cat}/{p.sub}/">{html.escape(p.cat_name)}</a> / '
        f'<a href="/catalog/{p.cat}/{p.sub}/">{html.escape(p.sub_name)}</a></nav>'
    )
    if p.cat == "powerbanks":  # у павербанков одна вложенность
        crumbs = (
            '<nav class="breadcrumbs"><a href="/">Головна</a> / <a href="/catalog/">Каталог</a> / '
            f'<a href="/catalog/{p.cat}/{p.sub}/">{html.escape(p.cat_name)}</a></nav>'
        )
    if p.price_on_request:
        price = '<span class="price-current">Ціну уточнюйте</span>'
    else:
        old = f'<span class="price-old">{money(p.old_price, p.currency)}</span>' if p.old_price else ""
        price = f'{old}<span class="price-current">{money(p.price, p.currency)}</span>'
    sku = "" if p.hide_sku else f'<div class="product__sku">Артикул: {p.sku}</div>'
    gallery = "".join(
        f'<img class="gallery__item" src="/img/{p.sku}-{i}.png?w=200" data-full="/img/{p.sku}-{i}.png" alt="">'
        for i in range(1, p.images + 1)
    )
    specs = "".join(f"<tr><th>{html.escape(k)}:</th><td>{html.escape(v)}</td></tr>" for k, v in p.specs)
    return page(
        p.name,
        f'{crumbs}<h1 class="product__title">{html.escape(p.name)}</h1>{sku}'
        f'<div class="product__price">{price}</div><div class="product__stock">{p.stock_text}</div>'
        f'<div class="gallery">{gallery}</div><div class="product__description">{p.description}</div>'
        f'<h2>Характеристики</h2><table class="specs">{specs}</table>',
    )


def product_json(p: DemoProduct, base: str = "") -> dict:
    path = [p.cat_name] + ([] if p.cat == "powerbanks" else [p.sub_name])
    return {
        "id": p.sku if not p.hide_sku else None,
        "title": p.name,
        "url": f"/product/{p.slug}/",
        "price": None if p.price_on_request else {"amount": p.price, "currency": p.currency},
        "old_price": p.old_price,
        "availability": {"text": p.stock_text},
        "brand": p.brand,
        "category_path": path,
        "description_html": p.description,
        "media": [{"url": f"/img/{p.sku}-{i}.png", "type": "image"} for i in range(1, p.images + 1)],
        "attributes": [{"name": k, "value": v} for k, v in p.specs if k != "Бренд"],
    }


def make_handler(catalog: Catalog):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # тихий сервер
            pass

        def send(self, status: int, body: bytes, ctype: str = "text/html; charset=utf-8") -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            parts = urlsplit(self.path)
            path, query = parts.path, parse_qs(parts.query)
            seg = [s for s in path.split("/") if s]
            try:
                page_no = max(1, int(query.get("page", ["1"])[0]))
            except ValueError:
                page_no = 1

            if path == "/robots.txt":
                return self.send(200, ROBOTS.encode(), "text/plain; charset=utf-8")
            if path in ("/", "/catalog/"):
                return self.send(200, page("Каталог", "<h1>Каталог</h1>").encode())
            if len(seg) == 3 and seg[0] == "catalog":
                body = listing_html(catalog, seg[1], seg[2], page_no)
                return self.send(200, body.encode()) if body else self.send(404, b"not found")
            if len(seg) == 2 and seg[0] == "product":
                p = catalog.by_slug.get(seg[1])
                if not p:
                    return self.send(404, b"not found")
                with catalog.lock:
                    first = p.flaky and p.slug not in catalog.flaky_seen
                    catalog.flaky_seen.add(p.slug)
                if first:
                    return self.send(503, b"temporarily unavailable")
                return self.send(200, product_html(p).encode())
            if len(seg) == 2 and seg[0] == "img":
                name = seg[1].removesuffix(".png")
                sku, _, idx = name.rpartition("-")
                p = next((x for x in catalog.products if x.sku == sku), None)
                if not p or not idx.isdigit() or int(idx) > p.images or (p.broken_image and idx == "1"):
                    return self.send(404, b"no image", "text/plain")
                return self.send(200, product_image(sku, int(idx), p.cat), "image/png")
            if path == "/api/products":
                pages = max(1, math.ceil(len(catalog.products) / 20))
                chunk = catalog.products[(page_no - 1) * 20 : page_no * 20]
                data = {
                    "items": [product_json(p) for p in chunk],
                    "page": page_no,
                    "next": f"/api/products?page={page_no + 1}" if page_no < pages else None,
                }
                return self.send(200, json.dumps(data, ensure_ascii=False).encode(), "application/json")
            return self.send(404, b"not found")

    return Handler


def serve_in_thread(port: int = 0, scenario: str = "base") -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(Catalog(scenario)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Демо-сайт поставщика ТехноОпт")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--scenario", choices=["base", "update"], default="base")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(Catalog(args.scenario)))
    print(f"ТехноОпт: http://127.0.0.1:{args.port}/catalog/")
    server.serve_forever()


if __name__ == "__main__":
    main()

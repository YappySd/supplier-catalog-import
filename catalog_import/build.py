"""Сборка Product из сырых полей, которые вернул источник."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlsplit

from .models import Product, Spec
from .normalize import clean_html, clean_text, detect_currency, parse_price, parse_stock


def _as_list(value) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [clean_text(str(v)) for v in value if clean_text(str(v))]
    text = clean_text(str(value))
    for sep in (" > ", " / ", " » ", "|"):
        if sep in text:
            return [p.strip() for p in text.split(sep) if p.strip()]
    return [text]


def build_product(url: str, raw: dict, specs: list[Spec], source: dict) -> Product:
    product = Product(url=url, specs=specs)
    product.name = clean_text(raw.get("name"))
    if not product.name:
        product.problems.append("нет названия")

    sku = clean_text(str(raw.get("sku") or ""))
    if not sku:
        # от пути, а не от домена: артикул не меняется, если у поставщика сменится зеркало
        parts = urlsplit(url)
        sku = "U" + hashlib.sha1(f"{parts.path}?{parts.query}".encode()).hexdigest()[:8].upper()
        product.problems.append("нет артикула, сгенерирован из URL")
    product.sku = f"{source.get('sku_prefix', '')}{sku}"

    price_raw = raw.get("price")
    product.supplier_price = price_raw if isinstance(price_raw, (int, float)) else parse_price(price_raw)
    old_raw = raw.get("old_price")
    product.supplier_old_price = old_raw if isinstance(old_raw, (int, float)) else parse_price(old_raw)
    if product.supplier_price is None:
        product.problems.append("не удалось разобрать цену")
    product.currency = clean_text(raw.get("currency")) or detect_currency(
        str(price_raw or ""), source.get("currency", "UAH")
    )

    stock_raw = raw.get("stock")
    product.stock, product.quantity, product.lead_days = parse_stock(str(stock_raw or ""))
    if raw.get("quantity") not in (None, ""):
        try:
            product.quantity = int(float(str(raw["quantity"]).replace(",", ".")))
        except ValueError:
            pass

    product.description = clean_html(raw.get("description"))
    if product.description and not re.search(r"<(p|ul|ol|br|table|h3|h4)\b", product.description):
        # простой текст → абзацы, чтобы магазин показал описание с переносами
        paragraphs = [line.strip() for line in product.description.split("\n") if line.strip()]
        product.description = "".join(f"<p>{line}</p>" for line in paragraphs)
    product.brand = clean_text(raw.get("brand"))
    product.category = _as_list(raw.get("category")) or _as_list(source.get("default_category"))
    product.images = [u for u in _as_list(raw.get("images")) if u.startswith(("http://", "https://"))]
    if not product.images:
        product.problems.append("нет фото")
    return product

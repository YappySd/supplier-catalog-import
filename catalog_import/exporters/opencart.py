"""CSV для OpenCart / ocStore.

В самом OpenCart нет импорта из CSV, его делают модули (CSV Price Pro, Import/Export и т.п.),
и у каждого свои названия колонок. Поэтому колонки переименовываются в конфиге
(`[output.opencart] rename = {...}`), а набор и порядок можно задать `columns = [...]`.
Фото раскладываются в папку, которую нужно загрузить в `image/<image_dir>/` на сервере.
"""

from __future__ import annotations

import csv
from pathlib import Path

from ..models import Product, Stock

DEFAULT_COLUMNS = [
    "sku",
    "model",
    "name",
    "description",
    "price",
    "special",
    "quantity",
    "stock_status",
    "status",
    "manufacturer",
    "categories",
    "image",
    "additional_images",
    "attributes",
    "supplier_url",
]

STOCK_STATUS = {
    Stock.IN_STOCK: "В наявності",
    Stock.LOW: "В наявності",
    Stock.PREORDER: "Під замовлення",
    Stock.OUT: "Немає в наявності",
    Stock.UNKNOWN: "Уточнюйте",
}


def opencart_row(product: Product, settings: dict) -> dict:
    image_dir = settings.get("image_dir", "catalog/import").strip("/")
    paths = [f"{image_dir}/{name}" for name in product.local_images]
    price, special = product.price, ""
    if product.old_price and product.price:
        price, special = product.old_price, product.price  # старая цена + акционная
    quantity = product.quantity
    if quantity is None:
        quantity = settings.get("default_quantity", 10) if product.stock in (Stock.IN_STOCK, Stock.LOW) else 0
    attrs = settings.get("attribute_group", "Характеристики")
    return {
        "sku": product.sku,
        "model": product.sku,
        "name": product.name,
        "description": product.description,
        "price": price,
        "special": special,
        "quantity": quantity,
        "stock_status": STOCK_STATUS[product.stock],
        "status": 1 if product.stock != Stock.OUT or settings.get("keep_out_of_stock", True) else 0,
        "manufacturer": product.brand,
        "categories": " > ".join(product.category),
        "image": paths[0] if paths else "",
        "additional_images": "|".join(paths[1:]),
        "attributes": "|".join(f"{attrs}:{s.name}:{s.value}{(' ' + s.unit) if s.unit else ''}" for s in product.specs),
        "supplier_url": product.url,
    }


def export_opencart(products: list[Product], path: Path, settings: dict | None = None) -> Path:
    settings = settings or {}
    columns = settings.get("columns", DEFAULT_COLUMNS)
    rename = settings.get("rename", {})
    path.parent.mkdir(parents=True, exist_ok=True)
    # BOM — чтобы Excel открыл кириллицу без «кракозябр»
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=settings.get("delimiter", ";"), quoting=csv.QUOTE_MINIMAL)
        writer.writerow([rename.get(c, c) for c in columns])
        for product in products:
            row = opencart_row(product, settings)
            writer.writerow([row.get(c, "") for c in columns])
    return path

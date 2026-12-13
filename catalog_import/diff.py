"""Сравнение с прошлым прогоном: новые товары, пропавшие, изменения цен и наличия."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from .models import Product


@dataclass
class Changes:
    first_run: bool = False
    new: list[dict] = field(default_factory=list)
    gone: list[dict] = field(default_factory=list)
    price: list[dict] = field(default_factory=list)
    stock: list[dict] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.new) + len(self.gone) + len(self.price) + len(self.stock)


def snapshot(products: list[Product]) -> dict:
    return {
        p.key: {"name": p.name, "price": p.price, "supplier_price": p.supplier_price, "stock": p.stock.value}
        for p in products
    }


def compare(previous: dict | None, products: list[Product]) -> Changes:
    current = snapshot(products)
    if previous is None:
        return Changes(first_run=True)
    changes = Changes()
    for key, item in current.items():
        old = previous.get(key)
        if old is None:
            changes.new.append({"sku": key, "name": item["name"], "price": item["price"]})
            continue
        if old.get("price") != item["price"]:
            changes.price.append({"sku": key, "name": item["name"], "was": old.get("price"), "now": item["price"]})
        if old.get("stock") != item["stock"]:
            changes.stock.append({"sku": key, "name": item["name"], "was": old.get("stock"), "now": item["stock"]})
    for key, old in previous.items():
        if key not in current:
            changes.gone.append({"sku": key, "name": old.get("name"), "price": old.get("price")})
    return changes


def load_state(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, products: list[Product]) -> None:
    path.write_text(json.dumps(snapshot(products), ensure_ascii=False, indent=1), encoding="utf-8")


STOCK_LABELS = {
    "in_stock": "в наличии",
    "low": "заканчивается",
    "preorder": "под заказ",
    "out": "нет в наличии",
    "unknown": "не определено",
}


def _num(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def write_changes_csv(changes: Changes, path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["изменение", "артикул", "название", "было", "стало"])
        for item in changes.new:
            writer.writerow(["новый товар", item["sku"], item["name"], "", _num(item["price"])])
        for item in changes.gone:
            writer.writerow(["пропал у поставщика", item["sku"], item["name"], _num(item["price"]), ""])
        for item in changes.price:
            writer.writerow(["цена", item["sku"], item["name"], _num(item["was"]), _num(item["now"])])
        for item in changes.stock:
            writer.writerow(
                ["наличие", item["sku"], item["name"], STOCK_LABELS.get(item["was"]), STOCK_LABELS.get(item["now"])]
            )

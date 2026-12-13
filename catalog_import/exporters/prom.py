"""Файл импорта для Prom.ua: xlsx с листами «Export Products Sheet» и «Export Groups Sheet».

Названия колонок и значения — по справке Prom/EVO об импорте через Excel:
наличие «+», «-», «&» (ожидается) или число дней поставки; несколько фото через «, »;
характеристики тройками Название/Измерение/Значение.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..models import Product, Stock

PRODUCT_COLUMNS = [
    "Код_товара",
    "Название_позиции",
    "Название_позиции_укр",
    "Поисковые_запросы",
    "Описание",
    "Описание_укр",
    "Тип_товара",
    "Цена",
    "Валюта",
    "Единица_измерения",
    "Скидка",
    "Ссылка_изображения",
    "Наличие",
    "Количество",
    "Номер_группы",
    "Название_группы",
    "Производитель",
    "Срок_поставки",
    "Идентификатор_товара",
    "Личные_заметки",
]
SPEC_COLUMNS = ["Название_Характеристики", "Измерение_Характеристики", "Значение_Характеристики"]
GROUP_COLUMNS = ["Номер_группы", "Название_группы", "Идентификатор_группы", "Номер_родителя", "Идентификатор_родителя"]


def prom_stock(product: Product, unknown: str = "-") -> str:
    if product.stock in (Stock.IN_STOCK, Stock.LOW):
        return "+"
    if product.stock == Stock.PREORDER:
        return str(product.lead_days) if product.lead_days else "&"
    if product.stock == Stock.OUT:
        return "-"
    return unknown


def build_groups(products: list[Product], root: str = "") -> tuple[dict[tuple, int], list[list]]:
    """Номера групп по пути категорий. Возвращает {путь: номер} и строки листа групп."""
    numbers: dict[tuple, int] = {}
    rows: list[list] = []
    for product in products:
        path = ([root] if root else []) + product.category
        for depth in range(1, len(path) + 1):
            key = tuple(path[:depth])
            if key in numbers:
                continue
            number = len(numbers) + 1
            numbers[key] = number
            parent = numbers.get(key[:-1], "") if depth > 1 else ""
            rows.append([number, key[-1], f"grp-{number}", parent, f"grp-{parent}" if parent else ""])
    return numbers, rows


def image_links(product: Product, base_url: str) -> str:
    if base_url and product.local_images:
        links = [base_url.rstrip("/") + "/" + name for name in product.local_images]
    else:
        links = product.images
    return ", ".join(links)


def product_row(product: Product, groups: dict[tuple, int], settings: dict) -> list:
    root = settings.get("group_root", "")
    path = tuple(([root] if root else []) + product.category)
    group = groups.get(path, "")
    price, discount = product.price, ""
    if settings.get("show_discount") and product.old_price and product.price:
        price = product.old_price
        discount = f"{round((1 - product.price / product.old_price) * 100)}%"
    language = settings.get("language", "uk")
    name_uk = product.name if language == "uk" else ""
    desc_uk = product.description if language == "uk" else ""
    notes = product.url if settings.get("supplier_url_in_notes", True) else ""
    return [
        product.sku,
        product.name,
        name_uk,
        ", ".join(dict.fromkeys(filter(None, [product.brand, *product.category[-1:]]))),
        product.description,
        desc_uk,
        settings.get("product_type", "r"),
        price,
        "UAH",
        settings.get("unit", "шт."),
        discount,
        image_links(product, settings.get("image_base_url", "")),
        prom_stock(product, settings.get("unknown_stock", "-")),
        product.quantity if product.quantity is not None else "",
        group,
        path[-1] if path else "",
        product.brand,
        product.lead_days or "",
        product.sku,
        notes,
    ]


def _style_sheet(ws, header_len: int) -> None:
    head_fill = PatternFill("solid", fgColor="FFE8D9")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = head_fill
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "C2"
    for idx in range(1, header_len + 1):
        letter = get_column_letter(idx)
        width = max(len(str(c.value or "")) for c in ws[letter][:200])
        ws.column_dimensions[letter].width = min(max(width + 2, 10), 60)


def export_prom(products: list[Product], path: Path, settings: dict | None = None) -> Path:
    settings = settings or {}
    groups, group_rows = build_groups(products, settings.get("group_root", ""))
    max_specs = max((len(p.specs) for p in products), default=0)

    wb = Workbook()
    ws = wb.active
    ws.title = "Export Products Sheet"
    header = PRODUCT_COLUMNS + SPEC_COLUMNS * max_specs
    ws.append(header)
    for product in products:
        row = product_row(product, groups, settings)
        for spec in product.specs:
            row += [spec.name, spec.unit, spec.value]
        row += [""] * (len(header) - len(row))
        ws.append(row)
    _style_sheet(ws, len(header))

    gs = wb.create_sheet("Export Groups Sheet")
    gs.append(GROUP_COLUMNS)
    for row in group_rows:
        gs.append(row)
    _style_sheet(gs, len(GROUP_COLUMNS))

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path

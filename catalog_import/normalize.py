"""Разбор «грязных» строк с сайтов поставщиков: цены, наличие, характеристики."""

from __future__ import annotations

import html
import re

from .models import Spec, Stock

_SPACES = re.compile(r"[\s   ]+")
_NUMBER = re.compile(r"\d[\d\s   .,']*")

CURRENCY_SIGNS = {
    "₴": "UAH",
    "грн": "UAH",
    "uah": "UAH",
    "$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "zł": "PLN",
    "pln": "PLN",
}


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    return _SPACES.sub(" ", html.unescape(text)).strip()


def parse_price(text: str | None) -> float | None:
    """«1 299 грн» → 1299.0, «£51.77» → 51.77, «1.299,50 €» → 1299.5."""
    if not text:
        return None
    match = _NUMBER.search(text)
    if not match:
        return None
    raw = re.sub(r"[\s   ']", "", match.group(0)).rstrip(".,")
    if "," in raw and "." in raw:
        # десятичный разделитель — тот, что стоит последним
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        head, _, tail = raw.rpartition(",")
        raw = f"{head.replace(',', '')}.{tail}" if len(tail) in (1, 2) else raw.replace(",", "")
    elif raw.count(".") > 1 or (raw.count(".") == 1 and len(raw.rpartition(".")[2]) == 3):
        raw = raw.replace(".", "")  # 1.299 — тысячи
    try:
        return float(raw)
    except ValueError:
        return None


def detect_currency(text: str | None, default: str = "UAH") -> str:
    if not text:
        return default
    low = text.lower()
    for sign, code in CURRENCY_SIGNS.items():
        if sign in low:
            return code
    return default


_QTY = re.compile(r"(\d+)\s*(?:шт|pcs|available|в наявності|в наличии|од)", re.I)
_DAYS = re.compile(r"(\d+)\s*(?:дн|днів|дня|день|days?|роб)", re.I)

DEFAULT_STOCK_RULES: list[tuple[str, Stock]] = [
    (r"немає|нет в наличии|відсутн|отсутств|out of stock|sold out|закінчився|закончился", Stock.OUT),
    (r"під замовлення|под заказ|очіку|ожида|pre-?order|на замовлення", Stock.PREORDER),
    (r"закінчується|заканчивается|мало|low stock|last items|залишилось|осталось", Stock.LOW),
    (r"в наявності|в наличии|є на складі|есть на складе|in stock|available|на складі", Stock.IN_STOCK),
]


def parse_stock(
    text: str | None,
    rules: list[tuple[str, Stock]] | None = None,
) -> tuple[Stock, int | None, int | None]:
    """Возвращает (статус, количество, срок поставки в днях)."""
    text = clean_text(text)
    if not text:
        return Stock.UNKNOWN, None, None
    status = Stock.UNKNOWN
    for pattern, value in rules or DEFAULT_STOCK_RULES:
        if re.search(pattern, text, re.I):
            status = value
            break
    qty_match = _QTY.search(text)
    qty = int(qty_match.group(1)) if qty_match else None
    days_match = _DAYS.search(text)
    days = int(days_match.group(1)) if days_match and status == Stock.PREORDER else None
    if status == Stock.UNKNOWN and qty is not None:
        status = Stock.IN_STOCK if qty > 0 else Stock.OUT
    if status == Stock.OUT:
        qty = 0
    return status, qty, days


# «20 Вт», «1.5 м», «10000 мА·год», «250 г»
_VALUE_UNIT = re.compile(r"^(?P<num>-?\d+(?:[.,]\d+)?)\s*(?P<unit>[A-Za-zА-Яа-яІіЇїЄєҐґ°%·./²³]{1,12})$")


def split_unit(value: str) -> tuple[str, str]:
    value = clean_text(value)
    match = _VALUE_UNIT.match(value)
    if not match:
        return value, ""
    return match.group("num").replace(",", "."), match.group("unit")


def make_spec(name: str, value: str, split_units: bool = True) -> Spec | None:
    name = clean_text(name).rstrip(":").strip()
    value = clean_text(value)
    if not name or not value or value in {"-", "—", "–"}:
        return None
    if split_units:
        num, unit = split_unit(value)
        return Spec(name=name, value=num, unit=unit)
    return Spec(name=name, value=value)


_ALLOWED_TAGS = {"p", "br", "ul", "ol", "li", "b", "strong", "i", "em", "h3", "h4", "table", "tr", "td", "th"}
_TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z0-9]+)[^>]*?(/?)>")
_DROP_BLOCKS = re.compile(r"<(script|style|iframe|noscript)[^>]*>.*?</\1>", re.I | re.S)


def clean_html(fragment: str | None) -> str:
    """Оставляет простую разметку описания и выкидывает скрипты, стили, атрибуты и ссылки."""
    if not fragment:
        return ""
    fragment = _DROP_BLOCKS.sub("", fragment)

    def repl(match: re.Match) -> str:
        closing, tag, selfclose = match.groups()
        tag = tag.lower()
        if tag not in _ALLOWED_TAGS:
            return ""
        if tag == "br":
            return "<br>"
        return f"<{closing}{tag}>"

    out = _TAG.sub(repl, fragment)
    out = re.sub(r"[ \t ]+", " ", out)
    out = re.sub(r"\s*\n\s*", "\n", out)
    out = re.sub(r"<p>\s*</p>", "", out)
    return out.strip()

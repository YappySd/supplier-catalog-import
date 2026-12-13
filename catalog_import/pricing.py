"""Цена для магазина: перевод в гривну, наценка по категориям, округление."""

from __future__ import annotations

import math

from .config import PricingSettings
from .models import Product


class PricingError(ValueError):
    pass


def round_price(value: float, mode: str) -> float:
    if mode == "none":
        return round(value, 2)
    if mode == "integer":
        return float(math.ceil(value - 1e-9))
    if mode == "up_to_10":
        return float(math.ceil(value / 10 - 1e-9) * 10)
    if mode == "up_to_9":
        # 1234 → 1239, 1240 → 1249; маленькие цены тоже заканчиваются на 9
        base = math.ceil(value - 1e-9)
        return float(base + (9 - base % 10) % 10)
    raise PricingError(f"неизвестное округление {mode}")


def markup_for(product: Product, settings: PricingSettings) -> float:
    # самое точное совпадение: сначала подкатегория, потом родитель
    for name in reversed(product.category):
        if name in settings.category_markup:
            return float(settings.category_markup[name])
    return float(settings.markup_percent)


def apply_pricing(product: Product, settings: PricingSettings) -> None:
    if product.supplier_price is None:
        product.price = None
        return
    currency = product.currency.upper()
    if currency not in settings.rates:
        raise PricingError(f"нет курса для {currency}: добавьте его в pricing.rates")
    rate = float(settings.rates[currency])
    k = 1 + markup_for(product, settings) / 100
    price = max(product.supplier_price * rate * k, settings.min_price)
    product.price = round_price(price, settings.rounding)
    if product.supplier_old_price and product.supplier_old_price > product.supplier_price:
        old = round_price(product.supplier_old_price * rate * k, settings.rounding)
        product.old_price = old if old > product.price else None
    else:
        product.old_price = None

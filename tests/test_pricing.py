import pytest

from catalog_import.config import PricingSettings
from catalog_import.models import Product
from catalog_import.pricing import PricingError, apply_pricing, round_price


@pytest.mark.parametrize(
    ("value", "mode", "expected"),
    [
        (1234.2, "up_to_9", 1239),
        (1239.0, "up_to_9", 1239),
        (1240.0, "up_to_9", 1249),
        (5.2, "up_to_9", 9),
        (1231.0, "up_to_10", 1240),
        (99.01, "integer", 100),
        (99.456, "none", 99.46),
    ],
)
def test_round_price(value, mode, expected):
    assert round_price(value, mode) == expected


def settings(**kw):
    base = dict(rates={"UAH": 1.0, "USD": 40.0}, markup_percent=20, category_markup={"Кабелі": 50}, rounding="integer")
    base.update(kw)
    return PricingSettings(**base)


def test_markup_by_most_specific_category():
    p = Product(url="u", supplier_price=100, category=["Кабелі", "USB-C"])
    apply_pricing(p, settings(category_markup={"Кабелі": 50, "USB-C": 10}))
    assert p.price == 110


def test_currency_conversion_and_old_price():
    p = Product(url="u", supplier_price=10, supplier_old_price=12, currency="USD")
    apply_pricing(p, settings())
    assert (p.price, p.old_price) == (480, 576)


def test_old_price_not_higher_is_dropped():
    p = Product(url="u", supplier_price=100, supplier_old_price=100)
    apply_pricing(p, settings())
    assert p.old_price is None


def test_missing_rate_is_error():
    with pytest.raises(PricingError):
        apply_pricing(Product(url="u", supplier_price=1, currency="GBP"), settings())


def test_min_price():
    p = Product(url="u", supplier_price=1)
    apply_pricing(p, settings(min_price=50))
    assert p.price == 50

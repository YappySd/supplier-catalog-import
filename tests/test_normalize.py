import pytest

from catalog_import.models import Stock
from catalog_import.normalize import (
    clean_html,
    detect_currency,
    make_spec,
    parse_price,
    parse_stock,
    split_unit,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1 299 грн", 1299.0),
        ("1 299,50 ₴", 1299.5),
        ("£51.77", 51.77),
        ("$1,299.00", 1299.0),
        ("1.299,50 €", 1299.5),
        ("1.299 грн", 1299.0),
        ("Ціна: 85 грн/шт", 85.0),
        ("Ціну уточнюйте", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_price(text, expected):
    assert parse_price(text) == expected


def test_detect_currency():
    assert detect_currency("£51.77") == "GBP"
    assert detect_currency("$12") == "USD"
    assert detect_currency("1 299 грн") == "UAH"
    assert detect_currency("1299", default="EUR") == "EUR"


@pytest.mark.parametrize(
    ("text", "status", "qty", "days"),
    [
        ("В наявності (24 шт.)", Stock.IN_STOCK, 24, None),
        ("Закінчується, залишилось 3 шт.", Stock.LOW, 3, None),
        ("Під замовлення, 5 днів", Stock.PREORDER, None, 5),
        ("Немає в наявності", Stock.OUT, 0, None),
        ("In stock (22 available)", Stock.IN_STOCK, 22, None),
        ("Нет в наличии", Stock.OUT, 0, None),
        ("Остаток: 7 шт", Stock.IN_STOCK, 7, None),
        ("", Stock.UNKNOWN, None, None),
    ],
)
def test_parse_stock(text, status, qty, days):
    assert parse_stock(text) == (status, qty, days)


def test_split_unit_and_spec():
    assert split_unit("20 Вт") == ("20", "Вт")
    assert split_unit("1,5 м") == ("1.5", "м")
    assert split_unit("10000 мА·год") == ("10000", "мА·год")
    assert split_unit("USB-C + USB-A") == ("USB-C + USB-A", "")
    spec = make_spec("Потужність:", " 65 Вт ")
    assert (spec.name, spec.value, spec.unit) == ("Потужність", "65", "Вт")
    assert make_spec("Bluetooth", "—") is None


def test_clean_html_drops_scripts_links_and_attributes():
    raw = '<p style="color:red">Текст <a href="/x">посилання</a></p><script>alert(1)</script><ul><li class="a">Пункт</li></ul>'
    assert clean_html(raw) == "<p>Текст посилання</p><ul><li>Пункт</li></ul>"

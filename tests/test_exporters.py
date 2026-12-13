import csv

from openpyxl import load_workbook

from catalog_import.exporters.opencart import export_opencart
from catalog_import.exporters.prom import GROUP_COLUMNS, PRODUCT_COLUMNS, export_prom, prom_stock
from catalog_import.models import Product, Spec, Stock


def sample():
    a = Product(
        url="http://s/p/1",
        sku="A1",
        name="Кабель 1 м",
        category=["Кабелі", "USB-C"],
        brand="Kordo",
        price=199.0,
        old_price=249.0,
        stock=Stock.IN_STOCK,
        quantity=12,
        images=["http://s/1.png", "http://s/2.png"],
        local_images=["A1-1.jpg", "A1-2.jpg"],
        specs=[Spec("Довжина", "1", "м"), Spec("Колір", "чорний")],
    )
    b = Product(
        url="http://s/p/2",
        sku="B2",
        name="Павербанк",
        category=["Павербанки"],
        price=999.0,
        stock=Stock.PREORDER,
        lead_days=7,
        images=["http://s/3.png"],
    )
    return [a, b]


def test_prom_stock_symbols():
    assert prom_stock(Product(url="u", stock=Stock.IN_STOCK)) == "+"
    assert prom_stock(Product(url="u", stock=Stock.LOW)) == "+"
    assert prom_stock(Product(url="u", stock=Stock.OUT)) == "-"
    assert prom_stock(Product(url="u", stock=Stock.PREORDER, lead_days=5)) == "5"
    assert prom_stock(Product(url="u", stock=Stock.PREORDER)) == "&"
    assert prom_stock(Product(url="u"), unknown="&") == "&"


def test_prom_xlsx(tmp_path):
    path = export_prom(sample(), tmp_path / "prom.xlsx", {"image_base_url": "https://shop.example/img/"})
    wb = load_workbook(path)
    assert wb.sheetnames == ["Export Products Sheet", "Export Groups Sheet"]
    rows = list(wb["Export Products Sheet"].iter_rows(values_only=True))
    header = rows[0]
    assert list(header[: len(PRODUCT_COLUMNS)]) == PRODUCT_COLUMNS
    assert (
        header[len(PRODUCT_COLUMNS) :]
        == ("Название_Характеристики", "Измерение_Характеристики", "Значение_Характеристики") * 2
    )
    a = dict(zip(header, rows[1]))
    assert a["Цена"] == 199 and a["Наличие"] == "+" and a["Количество"] == 12
    assert a["Ссылка_изображения"] == "https://shop.example/img/A1-1.jpg, https://shop.example/img/A1-2.jpg"
    assert rows[1][len(PRODUCT_COLUMNS) :] == ("Довжина", "м", "1", "Колір", None, "чорний")
    b = dict(zip(header, rows[2]))
    assert b["Наличие"] == "7" and b["Ссылка_изображения"] == "http://s/3.png"

    groups = list(wb["Export Groups Sheet"].iter_rows(values_only=True))
    assert groups[0] == tuple(GROUP_COLUMNS)
    assert groups[1:] == (
        [(1, "Кабелі", "grp-1", None, None), (2, "USB-C", "grp-2", 1, "grp-1"), (3, "Павербанки", "grp-3", None, None)]
    )
    assert a["Номер_группы"] == 2 and b["Номер_группы"] == 3


def test_prom_discount_mode(tmp_path):
    path = export_prom(sample()[:1], tmp_path / "p.xlsx", {"show_discount": True})
    rows = list(load_workbook(path).active.iter_rows(values_only=True))
    row = dict(zip(rows[0], rows[1]))
    assert (row["Цена"], row["Скидка"]) == (249, "20%")


def test_opencart_csv(tmp_path):
    path = export_opencart(sample(), tmp_path / "oc.csv", {"image_dir": "catalog/sup", "rename": {"sku": "SKU"}})
    with path.open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    a, b = rows
    assert a["SKU"] == "A1"
    assert (a["price"], a["special"]) == ("249.0", "199.0")
    assert a["categories"] == "Кабелі > USB-C"
    assert a["image"] == "catalog/sup/A1-1.jpg" and a["additional_images"] == "catalog/sup/A1-2.jpg"
    assert a["attributes"] == "Характеристики:Довжина:1 м|Характеристики:Колір:чорний"
    assert b["stock_status"] == "Під замовлення" and b["quantity"] == "0" and b["image"] == ""


def test_opencart_custom_columns(tmp_path):
    path = export_opencart(sample(), tmp_path / "oc.csv", {"columns": ["model", "price", "quantity"], "delimiter": ","})
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "model,price,quantity"
    assert lines[1] == "A1,249.0,12"

from pathlib import Path

from catalog_import.build import build_product
from catalog_import.config import load_config
from catalog_import.extract import extract_product_fields
from catalog_import.models import Stock
from catalog_import.pricing import apply_pricing

ROOT = Path(__file__).resolve().parent.parent
URL = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"


def test_books_toscrape_product_page():
    cfg = load_config(ROOT / "configs" / "books_toscrape.toml")
    html = (ROOT / "tests" / "fixtures" / "books_product.html").read_text()
    raw, specs = extract_product_fields(html, URL, cfg.source["product"])
    product = build_product(URL, raw, specs, cfg.source)
    apply_pricing(product, cfg.pricing)

    assert product.name == "A Light in the Attic"
    assert product.sku == "a897fe39b1053632"
    assert product.currency == "GBP"
    assert product.supplier_price == 51.77
    assert product.price == 3239.0  # 51.77 * 52 * 1.2 = 3230.4 → 3239
    assert (product.stock, product.quantity) == (Stock.IN_STOCK, 22)
    assert product.category == ["Poetry"]
    assert product.images == ["https://books.toscrape.com/media/cache/fe/72/fe72f0532301ec28892ae79a629a293c.jpg"]
    assert product.description.startswith("<p>It's hard to imagine")
    assert [(s.name, s.value) for s in product.specs] == [("Product Type", "Books"), ("Number of reviews", "0")]
    assert product.problems == []


def test_missing_fields_are_reported_not_fatal():
    cfg = load_config(ROOT / "configs" / "demo.toml")
    raw, specs = extract_product_fields(
        "<html><h1 class='product__title'>Без нічого</h1></html>", "http://x/p/1", cfg.source["product"]
    )
    product = build_product("http://x/p/1", raw, specs, cfg.source)
    assert product.name == "Без нічого"
    assert product.sku.startswith("U")
    assert set(product.problems) == {"нет артикула, сгенерирован из URL", "не удалось разобрать цену", "нет фото"}

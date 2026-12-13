"""Каталог выдуманного оптового поставщика аксессуаров «ТехноОпт».

Данные генерируются детерминированно, со «шероховатостями» настоящих сайтов:
цены в гривнах и долларах, разные формулировки наличия, товар в двух категориях,
карточка без артикула, цена «уточнюйте», битое фото, страница, отвечающая 503 с первого раза.
Бренды выдуманные.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

CATEGORIES = [
    ("chargers", "Зарядні пристрої", [("wall", "Мережеві"), ("car", "Автомобільні"), ("wireless", "Бездротові")]),
    ("cables", "Кабелі", [("usb-c", "USB-C"), ("lightning", "Lightning")]),
    ("powerbanks", "Павербанки", [("all", "Усі павербанки")]),
    ("audio", "Навушники", [("tws", "Бездротові TWS"), ("wired", "Дротові")]),
]

BRANDS = ["Voltix", "Kordo", "Nexwave", "Ardi", "Pulsar Lab"]
COLORS = ["чорний", "білий", "сірий", "синій"]


@dataclass
class DemoProduct:
    slug: str
    sku: str
    name: str
    cat: str
    cat_name: str
    sub: str
    sub_name: str
    brand: str
    price: float
    currency: str
    old_price: float | None
    stock_text: str
    specs: list[tuple[str, str]]
    description: str
    images: int
    extra_categories: list[tuple[str, str]] = field(default_factory=list)
    hide_sku: bool = False
    price_on_request: bool = False
    broken_image: bool = False
    flaky: bool = False


def _stock(rng: random.Random) -> str:
    roll = rng.random()
    if roll < 0.55:
        return f"В наявності ({rng.randint(6, 140)} шт.)"
    if roll < 0.70:
        return f"Закінчується, залишилось {rng.randint(1, 4)} шт."
    if roll < 0.85:
        return f"Під замовлення, {rng.choice([3, 5, 7, 14])} днів"
    return "Немає в наявності"


def _product(rng: random.Random, n: int, cat, sub) -> DemoProduct:
    cat_slug, cat_name, _ = cat
    sub_slug, sub_name = sub
    brand = rng.choice(BRANDS)
    color = rng.choice(COLORS)
    currency = "UAH"
    if cat_slug == "chargers":
        watts = rng.choice([20, 25, 33, 45, 65, 100]) if sub_slug != "wireless" else rng.choice([10, 15])
        kind = {
            "wall": "Мережевий зарядний пристрій",
            "car": "Автомобільний зарядний пристрій",
            "wireless": "Бездротова зарядка",
        }[sub_slug]
        ports = rng.choice(["1×USB-C", "USB-C + USB-A", "2×USB-C + USB-A"]) if sub_slug != "wireless" else "Qi"
        name = f"{kind} {brand} {watts} Вт {ports}, {color}"
        specs = [
            ("Бренд", brand),
            ("Потужність", f"{watts} Вт"),
            ("Роз'єми", ports),
            ("Колір", color),
            ("Вага", f"{rng.randint(40, 180)} г"),
            ("Гарантія", "12 міс."),
        ]
        price = watts * rng.uniform(9, 14)
    elif cat_slug == "cables":
        length = rng.choice(["0.25", "1", "1.5", "2"])
        plug = "USB-C — USB-C" if sub_slug == "usb-c" else "USB-C — Lightning"
        power = rng.choice([60, 100, 240]) if sub_slug == "usb-c" else 27
        name = f"Кабель {brand} {plug} {length} м {power} Вт, {color}"
        specs = [
            ("Бренд", brand),
            ("Тип", plug),
            ("Довжина", f"{length} м"),
            ("Потужність", f"{power} Вт"),
            ("Оплітка", rng.choice(["нейлон", "силікон", "TPE"])),
            ("Колір", color),
        ]
        price = rng.uniform(90, 420)
    elif cat_slug == "powerbanks":
        cap = rng.choice([5000, 10000, 20000, 30000])
        watts = rng.choice([20, 22.5, 65])
        name = f"Павербанк {brand} {cap} мА·год {watts:g} Вт, {color}"
        specs = [
            ("Бренд", brand),
            ("Ємність", f"{cap} мА·год"),
            ("Потужність", f"{watts:g} Вт"),
            ("Вага", f"{int(cap / 50 + rng.randint(40, 90))} г"),
            ("Колір", color),
            ("Гарантія", "12 міс."),
        ]
        price = cap / 1000 * rng.uniform(70, 95)
    else:
        tws = sub_slug == "tws"
        model = f"{rng.choice(['Air', 'Pods', 'Buds', 'Beat', 'Echo'])} {rng.randint(2, 9)}"
        name = f"Навушники {brand} {model} {'TWS' if tws else '3.5 мм'}, {color}"
        specs = [
            ("Бренд", brand),
            ("Тип", "TWS" if tws else "дротові"),
            ("Колір", color),
            ("Час роботи", f"{rng.randint(5, 9)} год") if tws else ("Довжина кабелю", "1.2 м"),
            ("Шумозаглушення", rng.choice(["так", "ні"])),
            ("Bluetooth", "5.3" if tws else "—"),
        ]
        # навушники поставщик продаёт в долларах
        currency = "USD"
        price = rng.uniform(9, 39) if tws else rng.uniform(3, 9)
    price = round(price, 2) if currency == "USD" else float(round(price))
    old = None
    if rng.random() < 0.2:
        old = round(price * rng.uniform(1.12, 1.3), 2 if currency == "USD" else 0)
    sku = f"TO-{10000 + n * 37}"
    desc = (
        f"<p>{name.split(',')[0]} — оптова поставка зі складу в Києві.</p>"
        "<script>window.dataLayer = window.dataLayer || [];</script>"
        f"<ul><li>Гарантія виробника</li><li>Відвантаження в день замовлення до 15:00</li>"
        f"<li>Мінімальне замовлення — {rng.choice([1, 5, 10])} шт.</li></ul>"
        f'<p style="color:red">Ціни для дилерів — <a href="/dealers/">у кабінеті</a>.</p>'
    )
    return DemoProduct(
        slug=f"{cat_slug}-{n}",
        sku=sku,
        name=name,
        cat=cat_slug,
        cat_name=cat_name,
        sub=sub_slug,
        sub_name=sub_name,
        brand=brand,
        price=price,
        currency=currency,
        old_price=old,
        stock_text=_stock(rng),
        specs=specs,
        description=desc,
        images=rng.choice([1, 2, 3]),
    )


def build_catalog(scenario: str = "base") -> list[DemoProduct]:
    rng = random.Random(42)
    items: list[DemoProduct] = []
    n = 0
    for cat in CATEGORIES:
        for sub in cat[2]:
            count = 14 if cat[0] == "powerbanks" else rng.randint(5, 9)
            for _ in range(count):
                n += 1
                items.append(_product(rng, n, cat, sub))
    # шероховатости
    items[6].broken_image = True
    items[12].flaky = True
    items[20].hide_sku = True
    items[29].price_on_request = True
    pb = next(p for p in items if p.cat == "powerbanks")
    pb.extra_categories.append(("chargers/wireless", "Бездротові"))  # тот же товар в двух категориях

    if scenario == "update":
        upd = random.Random(7)
        for p in upd.sample(items, 6):
            p.price = round(p.price * upd.choice([0.9, 1.08, 1.15]), 2 if p.currency == "USD" else 0)
        for p in upd.sample(items, 4):
            p.stock_text = "Немає в наявності" if "наявності (" in p.stock_text else "В наявності (25 шт.)"
        for p in items[40:42]:
            items.remove(p)
        for _ in range(2):
            n += 1
            items.append(_product(upd, n, CATEGORIES[1], CATEGORIES[1][2][0]))
    return items

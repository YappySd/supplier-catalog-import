# Импорт каталога поставщика в Prom.ua и OpenCart

![Импорт каталога поставщика](docs/cover.png)

Собирает весь каталог с сайта поставщика (название, артикул, цена, наличие, фото, характеристики, категории)
и готовит файлы, которые магазин загружает одним импортом: xlsx по шаблону Prom.ua и CSV для OpenCart / ocStore.
При повторном запуске показывает, что поменялось у поставщика: новые товары, пропавшие, цены и наличие.

**Для кого:** магазины на Prom, OpenCart и ocStore, которые торгуют товаром поставщиков и сейчас переносят карточки руками
или копируют прайсы в Excel.

![Запуск](docs/screenshots/01-terminal.png)

## Что умеет

- **Три способа забрать каталог.** Обычный HTML-сайт: по CSS-селекторам из конфига. Сайт на React/Vue: напрямую из его
  JSON-API, если он есть (быстрее и надёжнее). Сайт, где товары рисует JavaScript, а API найти не удалось: через браузер
  Chromium (Playwright).
- **Обход всего каталога:** категории со стартовой страницы, пагинация, карточки товаров параллельно. Товар, который
  лежит в двух категориях, попадает в файл один раз.
- **Разбор «грязных» данных:** цены вида `1 299 грн`, `$12.50`, `£51.77`, `1.299,50 €`; наличие `В наявності (24 шт.)`,
  `Закінчується, залишилось 3 шт.`, `Під замовлення, 5 днів`, `In stock (22 available)`; характеристики с единицами
  (`20 Вт` → значение `20`, единица `Вт`); описание без скриптов, стилей и ссылок поставщика.
- **Цены магазина:** перевод из валюты поставщика по курсу, наценка общая и по категориям, округление до `…9`, минимальная цена.
- **Фото:** скачиваются, проверяются, переводятся в JPEG, уменьшаются, называются по артикулу (`TO-10370-1.jpg`).
  Метаданные из файлов поставщика вычищаются.
- **Prom.ua:** xlsx с листами `Export Products Sheet` и `Export Groups Sheet`. Группы строятся из категорий поставщика,
  наличие в символах Prom (`+`, `-`, `&`, срок поставки в днях), фото через `, `, характеристики тройками
  `Название / Измерение / Значение`, заполнены и украинские колонки.
- **OpenCart / ocStore:** CSV (UTF-8, `;`), путь категорий, основное и дополнительные фото, атрибуты, акционная цена.
  У модулей импорта разные названия колонок, поэтому их можно переименовать и выбрать в конфиге.
- **Отчёт после каждого прогона** (`report.md`): сколько товаров, что не скачалось, какие карточки разобраны не полностью
  (нет цены, нет артикула, нет фото), что изменилось со вчерашнего прогона (`changes.csv`).
- **Аккуратно с сайтом:** соблюдает `robots.txt`, ограничивает число параллельных запросов, делает паузы,
  повторяет запрос при 429/5xx и обрывах связи, по желанию кэширует страницы на диск.

## Как это выглядит

Файл для Prom из демо-прогона (первые строки и первая характеристика):

![prom_import.xlsx](docs/screenshots/02-prom-xlsx.png)

Второй прогон через «день»: у поставщика поменялись цены и остатки, два товара пропали, два появились.

![changes.csv](docs/screenshots/03-changes.png)

Файлы из этого прогона целиком лежат в [`examples/output`](examples/output): [`prom_import.xlsx`](examples/output/prom_import.xlsx),
[`opencart_products.csv`](examples/output/opencart_products.csv), [`report.md`](examples/output/report.md),
[`changes.csv`](examples/output/changes.csv), [`products.json`](examples/output/products.json) и несколько скачанных фото.

## Быстрый старт

Нужен Python 3.11+.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows; на Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

python -m catalog_import demo      # поднимает демо-поставщика и собирает его каталог в output/demo
```

Демо-поставщик «ТехноОпт» (`demo_site/`) — выдуманный оптовик аксессуаров с бедами настоящих сайтов: страница отвечает
503 с первого раза, одно фото битое, у одного товара нет артикула, у другого «ціну уточнюйте», навушники в долларах,
павербанк лежит в двух категориях. Бренды выдуманные. Второй прогон с изменениями: `python -m catalog_import demo --scenario update`.

На публичном учебном сайте для парсинга [books.toscrape.com](https://books.toscrape.com) (1000 книг, цены в фунтах):

```bash
python -m catalog_import run -c configs/books_toscrape.toml --limit 40
```

## Свой поставщик

1. Скопируйте `configs/demo.toml` и поменяйте адрес и селекторы под сайт.
2. Проверьте одну карточку, прежде чем собирать всё:

   ```bash
   python -m catalog_import check -c configs/my_supplier.toml https://supplier.example/product/123
   ```

   Команда покажет, что получилось из карточки: цену, наличие, фото, характеристики и список проблем.
3. Пробный прогон на 20 товарах без фото: `python -m catalog_import run -c configs/my_supplier.toml --limit 20 --no-images`.
4. Полный прогон: `python -m catalog_import run -c configs/my_supplier.toml`. Для ежедневного обновления повесьте эту
   команду на планировщик (cron, «Планировщик заданий» Windows): каждый прогон сравнивается с прошлым.

### Конфиг

```toml
name = "ТехноОпт"

[source]
type = "html"                            # html | api | browser
start_urls = ["https://supplier.example/catalog/"]
category_links = "nav.categories a"      # категории со стартовой страницы (можно не указывать)
sku_prefix = "TO-"                       # чтобы артикулы разных поставщиков не пересеклись

[source.listing]
item_link = "a.product-card__link"       # ссылка на карточку в списке
next_page = "a.pagination__next"         # следующая страница

[source.product]
name = "h1.product__title"
sku = { css = ".product__sku", regex = 'Артикул:\s*(\S+)' }
price = ".price-current"
old_price = ".price-old"
stock = ".product__stock"
description = { css = ".product__description", html = true }
images = { css = ".gallery img", attr = "data-full", all = true }
category = { css = ".breadcrumbs a", all = true, skip = 2 }
brand = { spec = "Бренд" }               # взять из таблицы характеристик

[source.product.specs]
rows = "table.specs tr"
name = "th"
value = "td"
exclude = ["Бренд", "Гарантія"]

[pricing]
rates = { UAH = 1.0, USD = 41.5 }        # курс задаёте вы
markup_percent = 30
category_markup = { "Кабелі" = 45 }
rounding = "up_to_9"                     # none | integer | up_to_9 | up_to_10

[output]
formats = ["prom", "opencart"]

[output.prom]
image_base_url = ""                      # пусто: ссылки на фото поставщика; иначе адрес, где лежат скачанные

[output.opencart]
image_dir = "catalog/technoopt"          # куда залить папку images на сервере (image/catalog/technoopt)
rename = { sku = "SKU", name = "Name" }  # названия колонок под ваш модуль импорта
```

Описание поля: `css` — селектор, `attr` — атрибут вместо текста, `all` — все совпадения списком, `html` — внутренний HTML,
`regex` — регулярное выражение (берётся первая группа), `skip` — пропустить первые N совпадений, `spec` — значение из
таблицы характеристик, `default` — значение по умолчанию.

Готовые примеры: [`configs/demo.toml`](configs/demo.toml) (HTML), [`configs/demo_api.toml`](configs/demo_api.toml) (JSON-API),
[`configs/demo_browser.toml`](configs/demo_browser.toml) (браузер), [`configs/books_toscrape.toml`](configs/books_toscrape.toml).

### Режим браузера

```bash
pip install playwright
playwright install chromium
python -m catalog_import run -c configs/demo_browser.toml
```

Сначала стоит поискать JSON-API: в браузере DevTools → Network → XHR/Fetch, листаем каталог и смотрим, какой запрос
отдаёт товары. Если такой есть, `type = "api"` работает в разы быстрее браузера.

## Что получается на выходе

| Файл | Что внутри |
|---|---|
| `prom_import.xlsx` | Импорт для Prom.ua: товары и группы |
| `opencart_products.csv` | Импорт для OpenCart / ocStore |
| `images/` | Фото в JPEG, имена по артикулу |
| `products.json` | Все собранные данные, удобно для своей обработки |
| `report.md` | Итог прогона, ошибки, что проверить руками |
| `changes.csv` | Что изменилось с прошлого прогона (со второго запуска) |
| `state.json` | Снимок для сравнения со следующим прогоном |

## Устройство

```
catalog_import/
  sources/       html_source.py · api_source.py · browser_source.py
  http.py        загрузка: параллельность, паузы, повторы, robots.txt, кэш
  extract.py     поля по селекторам из конфига
  normalize.py   цены, валюта, наличие, характеристики, очистка описания
  build.py       сборка товара и список проблем по карточке
  pricing.py     курс, наценка, округление
  images.py      скачивание и обработка фото
  exporters/     prom.py · opencart.py
  diff.py        сравнение с прошлым прогоном
  report.py      report.md
demo_site/       демо-поставщик на стандартной библиотеке
tools/           картинки для README из реального прогона
```

## Тесты

```bash
pip install -r requirements-dev.txt
pytest
```

52 теста: разбор цен и наличия, наценка и округление, разметка books.toscrape.com, форматы Prom и OpenCart, полный
прогон по демо-сайту (повтор после 503, битое фото, дубль, `robots.txt`), совпадение результата HTML- и API-режима,
отчёт об изменениях при втором прогоне, ошибки конфига.

## Стек

Python 3.11+, asyncio, httpx, selectolax (lexbor), Playwright, openpyxl, Pillow, pytest.
